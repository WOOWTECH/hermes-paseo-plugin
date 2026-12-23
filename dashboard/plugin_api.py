"""Host mounts this router at /api/plugins/hermes-paseo behind its auth gate.

0.19 imports backend files as standalone modules, not Python packages. Load the
bridge by its own absolute file identity without adding plugin code to sys.path.
The host's authenticated user remains the authority; this router adds origin,
fetch metadata and request-size checks, not a second authentication mechanism.
"""
from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute


def _load(prefix, path):
    name = prefix + hashlib.sha256(str(path).encode()).hexdigest()[:16]
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(name, None)
            raise
    return sys.modules[name]


bridge = _load('_hermes_paseo_bridge_', Path(__file__).resolve().parent.parent / 'hermes_paseo.py')

# The HA Ingress proof check is the host adapter's own function, loaded from this plugin's
# copy of host/ by file identity like the bridge, so /stop and native Disable/Delete apply
# one rule. Loading it has no side effects (install() is never called here). If the file
# cannot be loaded, /stop keeps the rule without the proof: stricter, never looser.
try:
    host_control = _load('_hermes_paseo_host_control_',
                         Path(__file__).resolve().parent.parent / 'host' / 'dashboard_control.py')
except Exception:
    host_control = None

# Re-anchor the stored Origin to the operator environment at import, which runs before the
# host adapter's install() reads the same file. Wrapped so a failure can never stop the
# plugin API from mounting; the code is reported on /status for the operator to see.
try:
    ORIGIN_ADOPTION = bridge.get_bridge().adopt_environment_origin()
except BaseException:
    ORIGIN_ADOPTION = 'ORIGIN_ADOPTION_FAILED'
HEADERS = {'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
           'X-Content-Type-Options': 'nosniff'}


class RequestError(Exception):
    def __init__(self, code, status=400):
        self.code, self.status = code, status


def _origin(value):
    try:
        parsed = urlsplit(bridge.validate_dashboard_origin(value))
        return parsed.scheme, parsed.hostname.lower(), parsed.port or (443 if parsed.scheme == 'https' else 80)
    except bridge.BridgeError:
        return None


def browser_attests_same_origin(request):
    """A browser says, in headers a page cannot set, that this fetch/XHR comes from
    the Dashboard's own origin. Plain-http entries never send Fetch Metadata, so they
    never qualify. The Origin must be well-formed but need not be configured."""
    return (request.headers.get('sec-fetch-site') == 'same-origin'
            and request.headers.get('sec-fetch-mode') in ('cors', 'same-origin')
            and _origin(request.headers.get('origin')) is not None)


def ingress_proof_attests(request):
    """The HA add-on's Ingress proof, as host_control.ingress_proof_attests decides it.
    Only for the close direction; False on hosts without the proof file variable."""
    if host_control is None:
        return False
    try:
        return host_control.ingress_proof_attests(request)
    except HTTPException as error:
        raise RequestError(error.detail, error.status_code) from None


def check_origin(request, close_direction=False):
    # Duplicate security headers are ambiguous; do not silently use the first.
    for header in ('origin', 'sec-fetch-site', 'sec-fetch-mode', 'content-type',
                   'content-length', 'content-encoding', 'host'):
        if len(request.headers.getlist(header)) > 1:
            raise RequestError('INVALID_REQUEST', 400)
    if request.headers.get('sec-fetch-site') not in (None, 'same-origin', 'none'):
        raise RequestError('ORIGIN_DENIED', 403)
    if request.headers.get('sec-fetch-mode') in ('navigate', 'no-cors'):
        raise RequestError('ORIGIN_DENIED', 403)
    configured = bridge.get_bridge().dashboard_origins(str(request.base_url).rstrip('/'))
    # Only /stop passes close_direction. Stopping the daemon must not depend on the
    # operator having named this browser entry (an HA Ingress origin without
    # paseo_ingress_url), or a member who could install the plugin could not stop
    # it. Routes that pair, start, save or relay keep the exact match below. On the HA
    # add-on a plain-http sidebar sends no Fetch Metadata; the Ingress proof covers it.
    # The proof is checked first so a duplicated proof header is always refused.
    if close_direction and (ingress_proof_attests(request) or browser_attests_same_origin(request)):
        return configured
    expected = {_origin(value) for value in configured}
    origin = request.headers.get('origin')
    if origin is not None:
        actual = _origin(origin)
        if actual is None or actual not in expected:
            raise RequestError('ORIGIN_DENIED', 403)
    elif request.method not in ('GET', 'HEAD', 'OPTIONS'):
        if request.headers.get('sec-fetch-site') != 'same-origin':
            raise RequestError('ORIGIN_REQUIRED', 403)
    # Never trust client-supplied Forwarded/X-Forwarded-Host here (the close-direction
    # Ingress proof above reads X-Forwarded-* only next to a secret a client cannot know). Operators may
    # configure the primary Origin in a private profile file and one additional
    # exact Ingress Origin in the process environment. Neither is request-owned.
    # Fetch Metadata remains enforced above.
    return configured


async def read_json(request):
    if request.headers.get('content-encoding', 'identity').lower() != 'identity':
        raise RequestError('UNSUPPORTED_ENCODING', 415)
    content_type = request.headers.get('content-type', '').split(';')[0].strip().lower()
    if content_type != 'application/json':
        raise RequestError('JSON_REQUIRED', 415)
    length = request.headers.get('content-length')
    if length is not None:
        if not length.isdecimal():
            raise RequestError('INVALID_REQUEST')
        if int(length) > bridge.MAX_INPUT:
            raise RequestError('REQUEST_TOO_LARGE', 413)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > bridge.MAX_INPUT:
            raise RequestError('REQUEST_TOO_LARGE', 413)
        data.extend(chunk)
    try:
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError()
                result[key] = value
            return result
        value = json.loads(data, object_pairs_hook=unique,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError, RecursionError):
        raise RequestError('INVALID_JSON') from None
    if not isinstance(value, dict):
        raise RequestError('INVALID_REQUEST')
    return value


class ProtectedRoute(APIRoute):
    def get_route_handler(self):
        endpoint = super().get_route_handler()
        async def handle(request):
            try:
                check_origin(request, close_direction=getattr(self.endpoint, 'close_direction', False))
                # 0.22's SDK adds the launch-profile selector even for the
                # default profile. Support that one alias only; this router
                # never switches homes based on untrusted query parameters.
                if list(request.query_params.multi_items()) not in ([], [('profile', 'default')]):
                    raise RequestError('INVALID_REQUEST')
                if request.method == 'GET':
                    count = 0
                    async for chunk in request.stream():
                        count += len(chunk)
                        if count > bridge.MAX_INPUT:
                            raise RequestError('REQUEST_TOO_LARGE', 413)
                    if count:
                        raise RequestError('INVALID_REQUEST')
                response = await endpoint(request)
            except RequestError as error:
                response = JSONResponse({'ok': False, 'code': error.code}, status_code=error.status)
            except bridge.BridgeError as error:
                status = 413 if error.code == 'REQUEST_TOO_LARGE' else 400 if error.code.startswith('INVALID_') else 503
                response = JSONResponse({'ok': False, 'code': error.code}, status_code=status)
            except Exception:
                response = JSONResponse({'ok': False, 'code': 'OPERATION_FAILED'}, status_code=503)
            response.headers.update(HEADERS)
            return response
        return handle


router = APIRouter(route_class=ProtectedRoute)


@router.get('/status')
async def status(request: Request):
    result = await asyncio.to_thread(bridge.get_bridge().status)
    # Say what happened to the stored Origin at load. Without it, a bad or missing public URL
    # is silent: the adapter simply refuses every request and nothing names the cause.
    result['originAdoption'] = ORIGIN_ADOPTION
    # The exact origins that may pair, start or save, so the page can warn before a click
    # when the browser entry is not one of them. This authenticated same-origin read
    # already passed check_origin; the operator's origins are not secret. Authority stays
    # with check_origin: the page only compares the list for display.
    result['allowedOrigins'] = list(bridge.get_bridge().dashboard_origins(str(request.base_url).rstrip('/')))
    return result


@router.post('/start')
async def start(request: Request):
    body = await read_json(request)
    bridge.validate_input('start', body)
    result = await asyncio.to_thread(bridge.get_bridge().start)
    return JSONResponse(result, status_code=202 if result.get('phase') == 'installing' else 200)


def turns_service_off(endpoint):
    # Marks the one plugin route that turns the service off. Set before the route is
    # built, because APIRoute builds its handler in its constructor. See check_origin.
    endpoint.close_direction = True
    return endpoint


@router.post('/stop')
@turns_service_off
async def stop(request: Request):
    body = await read_json(request)
    return await asyncio.to_thread(bridge.get_bridge().call, 'stop', body)


@router.post('/pair')
async def pair(request: Request):
    body = await read_json(request)
    return await asyncio.to_thread(bridge.get_bridge().call, 'pair', body, allow_pair=True)


@router.post('/relay')
async def relay(request: Request):
    body = await read_json(request)
    return await asyncio.to_thread(bridge.get_bridge().call, 'relay', body)


@router.post('/config')
async def config(request: Request):
    # Saves the connection target and nothing else. It goes through the same Origin, Fetch Metadata, JSON
    # and size gates as every other route; the body is exactly {"target": "<id>"} for one of the fixed
    # targets. It is not a model tool, and the runtime does not ask the daemon anything to answer it.
    body = await read_json(request)
    bridge.validate_input('config', body)
    return await asyncio.to_thread(bridge.get_bridge().call, 'config', body)


@router.post('/acceptance')
async def acceptance(request: Request):
    body = await read_json(request)
    result = await asyncio.to_thread(bridge.get_bridge().start_acceptance, body)
    return JSONResponse(result, status_code=202 if result['pending'] else 200)


@router.get('/acceptance')
async def acceptance_status():
    return await asyncio.to_thread(bridge.get_bridge().acceptance_status)


@router.get('/models/{provider}')
async def models(provider: str):
    return await asyncio.to_thread(bridge.get_bridge().call, 'models', {'provider': provider})


# Include 404/405 responses within the plugin namespace in the privacy policy.
# Registered exact routes win; this fallback catches wrong methods and paths.
@router.api_route('/{remainder:path}', methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'])
async def unavailable(remainder: str):
    return JSONResponse({'ok': False, 'code': 'ROUTE_UNAVAILABLE'}, status_code=404)
