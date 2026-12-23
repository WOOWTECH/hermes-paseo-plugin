"""Exercise the same bounded origin policy at plugin, host and native routes."""
import asyncio
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
PRIMARY = 'http://192.0.2.40:8080'
INGRESS = 'https://ha.example:8123'
SETTING = 'HERMES_PASEO_INGRESS_ORIGIN'
PROOF_SETTING = 'HERMES_PASEO_INGRESS_PROOF_FILE'
PROOF_HEADER = 'x-forwarded-woow-ingress-proof'
# A plain-http HA sidebar: no Fetch Metadata, and its Origin is HA's own, which the
# operator has not named in paseo_ingress_url.
SIDEBAR = 'http://homeassistant.local:8123'
INVALID = (
    '', ' ', '*', 'null', 'ha.example:8123', '//ha.example', 'ftp://ha.example',
    'https://', 'https://*.example', 'https://ha.*', 'https://user@ha.example',
    'https://user:password@ha.example', 'https://@ha.example', 'https://:@ha.example',
    'https://ha.example/', 'https://ha.example/api/hassio_ingress/token',
    'https://ha.example?x=1', 'https://ha.example?', 'https://ha.example#fragment',
    'https://ha.example#', 'https://ha.example:0', 'https://ha.example:65536',
    'https://ha.example:', 'https://ha.example:abc', 'https://ha.example\\evil',
    ' https://ha.example', 'https://ha.example\n', 'https://ha.\texample',
    'https://ha.example\x00', 'https://ha.example\x7f', 'https://ha%2eexample',
    'https://ha.example,https://other.example', 'https://ha.example https://other.example',
    'https://[::1', 'https://[::1]evil', 'https://[fe80::1%25eth0]',
    'https://-bad.example', 'https://bad..example', 'https://' + 'a' * 2048,
)


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


api = load('ingress_plugin_api', 'dashboard/plugin_api.py')
host = load('ingress_dashboard_control', 'host/dashboard_control.py')
bridge = api.bridge


class OriginSyntaxTests(unittest.TestCase):
    def test_independent_host_and_plugin_parsers_accept_only_origins(self):
        for value in (*INVALID, None, 123, [], {}):
            with self.subTest(value=value):
                with self.assertRaises(bridge.BridgeError):
                    bridge.validate_dashboard_origin(value)
                self.assertIsNone(host.origin(value))
        for value, expected in (
            (PRIMARY, ('http', '192.0.2.40', 8080)),
            (INGRESS, ('https', 'ha.example', 8123)),
            ('https://HA.Example:443', ('https', 'ha.example', 443)),
            ('http://homeassistant.local', ('http', 'homeassistant.local', 80)),
            ('https://xn--bcher-kva.example', ('https', 'xn--bcher-kva.example', 443)),
            ('http://[::1]:8123', ('http', '::1', 8123)),
        ):
            with self.subTest(value=value):
                self.assertEqual(bridge.validate_dashboard_origin(value), value)
                self.assertEqual(api._origin(value), expected)
                self.assertEqual(host.origin(value), expected)


class IngressHarness:
    """Real plugin router and host adapter behind a stand-in native auth gate."""
    plugin_prefix = '/api/plugins/hermes-paseo'
    disable = '/api/dashboard/agent-plugins/hermes-paseo/disable'
    remove = '/api/dashboard/agent-plugins/hermes-paseo'
    routes = (
        ('GET', plugin_prefix + '/status', None),
        ('GET', plugin_prefix + '/models/hermes', None),
        ('POST', plugin_prefix + '/pair', {}),
        ('POST', plugin_prefix + '/start', {}),
        ('POST', plugin_prefix + '/stop', {}),
        ('POST', plugin_prefix + '/config', {'target': 'paseo'}),
        ('GET', plugin_prefix + '/acceptance', None),
        ('POST', plugin_prefix + '/acceptance', {}),
        ('GET', host.PREFIX + '/capabilities', None),
        ('POST', host.PREFIX + '/reload', {'confirm': True}),
        ('POST', disable, None),
        ('DELETE', remove, None),
    )

    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.dict(os.environ).start()
        os.environ.pop(SETTING, None)
        os.environ.pop(PROOF_SETTING, None)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.runtime = bridge.Bridge(home=Path(temp.name))
        self.runtime.set_dashboard_origin(PRIMARY)
        patch.object(bridge, 'get_bridge', return_value=self.runtime).start()
        self.operations = []
        for name in ('status', 'call', 'start', 'start_acceptance', 'acceptance_status'):
            mock = patch.object(self.runtime, name, return_value={'ok': True, 'pending': False}).start()
            self.operations.append(mock)
        self.order = []
        async def run():
            await asyncio.Event().wait()
        self.life = SimpleNamespace(
            run=run, error=None,
            stop_for_disable=Mock(side_effect=lambda _: self.order.append('stopped')),
            mark_disabled=Mock(side_effect=lambda: self.order.append('recorded')),
        )
        self.signaler = Mock()
        self.control = host.Control(lambda: os.getpid(), self.signaler, delay=0)
        self.operations += [self.life.stop_for_disable, self.life.mark_disabled, self.signaler]
        app = FastAPI()
        @app.middleware('http')
        async def native_auth(request, call_next):
            if request.headers.get('x-test-session') != 'valid':
                return JSONResponse({'detail': 'UNAUTHORIZED'}, status_code=401)
            request.state.authenticated = True
            return await call_next(request)
        def require_auth(request):
            if not getattr(request.state, 'authenticated', False):
                raise HTTPException(401)
        @app.post(self.disable)
        def disable():
            self.order.append('disabled')
            return {'ok': True}
        @app.delete(self.remove)
        def remove():
            self.order.append('removed')
            return {'ok': True}
        app.include_router(api.router, prefix=self.plugin_prefix)
        host.install(SimpleNamespace(app=app, _require_token=require_auth),
                     enabled=lambda: True, public_origin=lambda: PRIMARY,
                     control=self.control, lifecycle=self.life)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.headers = {'x-test-session': 'valid', 'origin': PRIMARY, 'sec-fetch-site': 'same-origin'}

    def request(self, route, headers, suffix=''):
        method, path, body = route
        kwargs = {'json': body} if body is not None else {}
        return self.client.request(method, path + suffix, headers=headers, **kwargs)

    def assert_no_actions(self):
        for operation in self.operations:
            operation.assert_not_called()
        self.assertEqual(self.order, [])

    close_routes = ('/stop', '/api/dashboard/agent-plugins/hermes-paseo/disable',
                    '/api/dashboard/agent-plugins/hermes-paseo')

    def is_close(self, route):
        return route[0] != 'GET' and any(route[1].endswith(path) for path in self.close_routes)


class IngressRouteTests(IngressHarness, unittest.TestCase):
    def test_lan_and_ingress_work_without_replacing_private_primary(self):
        os.environ[SETTING] = INGRESS
        origin_file = self.runtime.state_dir / 'dashboard-origin.json'
        before = origin_file.read_bytes(), origin_file.stat()
        for origin in (PRIMARY, INGRESS):
            self.control.pending = False
            self.order.clear()
            for route in self.routes:
                with self.subTest(origin=origin, route=route[:2]):
                    response = self.request(route, {**self.headers, 'origin': origin})
                    self.assertIn(response.status_code, (200, 202), response.text)
            self.assertEqual(self.order, ['stopped', 'disabled', 'recorded', 'stopped', 'removed', 'recorded'])
        self.assertEqual(self.signaler.call_count, 2)
        self.assertEqual(self.runtime.dashboard_origin(), PRIMARY)
        self.assertEqual((origin_file.read_bytes(), origin_file.stat()), before)

    def test_ingress_is_optional_and_cannot_be_supplied_by_forwarded_headers(self):
        forwarded = {'origin': INGRESS,
                     'forwarded': 'proto=https;host=ha.example:8123',
                     'x-forwarded-host': 'ha.example:8123', 'x-forwarded-proto': 'https',
                     'x-ingress-path': '/api/hassio_ingress/test'}
        # Without browser-attested metadata (plain http sends none; a lone
        # Sec-Fetch-Site is not what a browser sends) every route, including the
        # close direction, still needs the exact configured origin.
        for metadata in ({}, {'sec-fetch-site': 'same-origin'}):
            headers = {'x-test-session': 'valid', **forwarded, **metadata}
            for route in self.routes:
                with self.subTest(metadata=metadata, route=route[:2]):
                    self.assertEqual(self.request(route, headers).status_code, 403)
        self.assert_no_actions()

    def test_unconfigured_ingress_entry_can_turn_the_plugin_off_but_not_on(self):
        # rc.4 refused stop, disable and delete here too, so a member could install the
        # plugin from HA Ingress (core install only needs a login) but never stop or
        # remove it. A browser-attested same-origin fetch now turns it off; pairing,
        # start, config, relay, acceptance and reload keep the exact origin.
        headers = {**self.headers, 'origin': INGRESS, 'sec-fetch-mode': 'cors',
                   'x-forwarded-host': 'ha.example:8123', 'x-forwarded-proto': 'https'}
        for route in self.routes:
            with self.subTest(route=route[:2]):
                response = self.request(route, headers)
                if self.is_close(route):
                    self.assertEqual(response.status_code, 200, response.text)
                else:
                    self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(self.order, ['stopped', 'disabled', 'recorded', 'stopped', 'removed', 'recorded'])
        self.assertEqual([call.args[0] for call in self.runtime.call.call_args_list], ['stop'])
        for operation in (self.runtime.status, self.runtime.start, self.runtime.start_acceptance,
                          self.runtime.acceptance_status, self.signaler):
            operation.assert_not_called()

    def test_pairing_stays_exact_origin_even_with_attested_metadata(self):
        pair = ('POST', self.plugin_prefix + '/pair', {})
        attested = {**self.headers, 'sec-fetch-mode': 'cors'}
        for origin in (INGRESS, 'http://localhost:28323', 'https://foreign.example'):
            with self.subTest(origin=origin):
                self.assertEqual(self.request(pair, {**attested, 'origin': origin}).status_code, 403)
        self.runtime.call.assert_not_called()
        self.assertEqual(self.request(pair, attested).status_code, 200)
        os.environ[SETTING] = INGRESS
        self.assertEqual(self.request(pair, {**attested, 'origin': INGRESS}).status_code, 200)

    def test_close_direction_without_fetch_metadata_needs_the_exact_origin(self):
        # Plain-http entries send no Fetch Metadata. A same-site page on another port of
        # the same host can send a body-less POST with the Lax session cookie and no
        # preflight, so the exact comparison is the only thing that refuses it (the
        # same-host sibling ports are in test_dashboard_control.CloseDirectionOriginTests).
        close = [route for route in self.routes if self.is_close(route)]
        for origin in ('http://homeassistant.local:8123', 'http://homeassistant.local:9119',
                       'http://homeassistant.local', INGRESS, 'https://foreign.example:8080'):
            for route in close:
                with self.subTest(origin=origin, route=route[:2]):
                    self.assertEqual(self.request(route, {'x-test-session': 'valid', 'origin': origin}).status_code, 403)
        self.assert_no_actions()
        for route in close:
            with self.subTest(route=route[:2]):
                self.assertEqual(self.request(route, {'x-test-session': 'valid', 'origin': PRIMARY}).status_code, 200)
        self.assertEqual(self.order, ['stopped', 'disabled', 'recorded', 'stopped', 'removed', 'recorded'])

    def test_cross_site_and_same_site_metadata_stay_denied_on_the_close_direction(self):
        close = [route for route in self.routes if self.is_close(route)]
        for origin in (PRIMARY, INGRESS):
            for site in ('cross-site', 'same-site'):
                for route in close:
                    with self.subTest(origin=origin, site=site, route=route[:2]):
                        headers = {**self.headers, 'origin': origin, 'sec-fetch-site': site, 'sec-fetch-mode': 'cors'}
                        self.assertEqual(self.request(route, headers).status_code, 403)
        self.assert_no_actions()

    def test_foreign_and_malformed_request_origins_never_dispatch(self):
        os.environ[SETTING] = INGRESS
        for origin in ('https://foreign.example', 'http://ha.example:8123',
                       'https://ha.example', 'https://ha.example:8124',
                       'https://ha.example.evil:8123', 'https://ha.example:8123/',
                       'https://@ha.example:8123', 'https://ha.example:8123?', '', 'null'):
            for route in self.routes:
                with self.subTest(origin=origin, route=route[:2]):
                    response = self.request(route, {**self.headers, 'origin': origin,
                        'x-forwarded-host': 'ha.example:8123', 'x-forwarded-proto': 'https'})
                    self.assertEqual(response.status_code, 403)
        self.assert_no_actions()

    def test_fetch_metadata_and_auth_still_apply_to_both_origins(self):
        os.environ[SETTING] = INGRESS
        for origin in (PRIMARY, INGRESS):
            headers = {**self.headers, 'origin': origin}
            for overrides, status in (({'sec-fetch-site': 'cross-site'}, 403),
                                      ({'sec-fetch-site': 'same-site'}, 403),
                                      ({'sec-fetch-mode': 'no-cors'}, 403),
                                      ({'sec-fetch-mode': 'navigate'}, 403),
                                      ({'x-test-session': None}, 401)):
                for route in self.routes:
                    with self.subTest(origin=origin, overrides=overrides, route=route[:2]):
                        request_headers = {key: value for key, value in {**headers, **overrides}.items()
                                           if value is not None}
                        self.assertEqual(self.request(route, request_headers).status_code, status)
        self.assert_no_actions()

    def test_attested_metadata_never_accepts_a_malformed_origin_on_the_close_direction(self):
        close = [route for route in self.routes if self.is_close(route)]
        for origin in ('', 'null', INGRESS + '/', 'https://@ha.example:8123', 'https://ha.example:8123?',
                       'https://ha.example:8123#x', 'ftp://ha.example', 'https://ha.example:0'):
            for route in close:
                with self.subTest(origin=origin, route=route[:2]):
                    headers = {**self.headers, 'origin': origin, 'sec-fetch-mode': 'cors'}
                    self.assertEqual(self.request(route, headers).status_code, 403)
        self.assert_no_actions()

    def test_status_lists_the_exact_origins_so_the_page_can_warn_before_pairing(self):
        route = ('GET', self.plugin_prefix + '/status', None)
        headers = {'x-test-session': 'valid', 'sec-fetch-site': 'same-origin', 'sec-fetch-mode': 'cors'}
        self.assertEqual(self.request(route, headers).json()['allowedOrigins'], [PRIMARY])
        os.environ[SETTING] = INGRESS
        self.assertEqual(self.request(route, headers).json()['allowedOrigins'], [PRIMARY, INGRESS])
        # The list is for display only: being told it never makes an origin acceptable.
        del os.environ[SETTING]
        self.assertEqual(self.request(('POST', self.plugin_prefix + '/pair', {}),
                                      {**headers, 'origin': INGRESS}).status_code, 403)

    def test_malformed_env_fails_closed_even_without_origin(self):
        for value in INVALID:
            if '\x00' in value:  # The OS rejects NUL; parser coverage is above.
                continue
            os.environ[SETTING] = value
            for origin in (PRIMARY, INGRESS, None):
                headers = {**self.headers, 'origin': origin}
                if origin is None:
                    headers.pop('origin')
                for route in self.routes:
                    with self.subTest(value=value, origin=origin, route=route[:2]):
                        response = self.request(route, headers)
                        expected = 400 if route[1].startswith(self.plugin_prefix) else 503
                        self.assertEqual(response.status_code, expected, response.text)
                        self.assertIn('INVALID_DASHBOARD_ORIGIN', response.text)
        self.assert_no_actions()

    def test_unset_setting_restores_primary_only_and_legacy_base_url_fallback(self):
        route = ('POST', self.plugin_prefix + '/pair', {})
        os.environ[SETTING] = INGRESS
        self.assertEqual(self.request(route, {**self.headers, 'origin': INGRESS}).status_code, 200)
        del os.environ[SETTING]
        self.assertEqual(self.request(route, {**self.headers, 'origin': INGRESS}).status_code, 403)
        self.assertEqual(self.request(route, self.headers).status_code, 200)
        (self.runtime.state_dir / 'dashboard-origin.json').unlink()
        self.assertEqual(self.request(route, {**self.headers, 'origin': 'http://testserver'}).status_code, 200)
        os.environ[SETTING] = INGRESS
        self.assertEqual(self.request(route, {**self.headers, 'origin': INGRESS}).status_code, 200)
        self.assertIsNone(self.runtime.dashboard_origin())

    def test_sdk_without_origin_keeps_metadata_requirement(self):
        os.environ[SETTING] = INGRESS
        headers = {key: value for key, value in self.headers.items() if key != 'origin'}
        for route in self.routes:
            if route[0] != 'GET':
                with self.subTest(route=route[:2]):
                    self.assertEqual(self.request(route, {'x-test-session': 'valid'}).status_code, 403)
        self.assert_no_actions()
        for route in self.routes:
            self.assertIn(self.request(route, headers).status_code, (200, 202))

    def test_query_and_duplicate_security_headers_cannot_bypass_ingress_guard(self):
        os.environ[SETTING] = INGRESS
        headers = {**self.headers, 'origin': INGRESS}
        for route in self.routes:
            for query in ('?profile=other', '?profile=default&profile=other', '?unexpected=1'):
                with self.subTest(route=route[:2], query=query):
                    self.assertEqual(self.request(route, headers, query).status_code, 400)
            for key in ('origin', 'sec-fetch-site', 'sec-fetch-mode', 'host', 'content-encoding'):
                duplicates = list(headers.items()) + [(key, 'same-origin' if key != 'origin' else PRIMARY)]
                if key not in headers:
                    duplicates += [(key, 'duplicate')]
                with self.subTest(route=route[:2], header=key):
                    self.assertEqual(self.request(route, duplicates).status_code, 400)
        self.assert_no_actions()

    def test_ingress_does_not_relax_body_validation_or_profile_alias(self):
        os.environ[SETTING] = INGRESS
        headers = {**self.headers, 'origin': INGRESS, 'content-type': 'application/json'}
        for path in (self.plugin_prefix + '/start', host.PREFIX + '/reload'):
            for content, status in (('{"unexpected":true}', 400), ('[]', 400),
                                     ('{"confirm":true,"confirm":true}', 400), ('x' * 16385, 413)):
                with self.subTest(path=path, content=content[:40]):
                    response = self.client.post(path, headers=headers, content=content)
                    self.assertEqual(response.status_code, status)
        self.assert_no_actions()
        self.assertEqual(self.client.post(self.plugin_prefix + '/pair?profile=default',
                                         headers=headers, json={}).status_code, 200)
        for route in (row for row in self.routes if not row[1].startswith(self.plugin_prefix)):
            self.assertEqual(self.request(route, headers, '?profile=default').status_code, 400)

    def test_ingress_cannot_hide_a_bad_private_primary_or_missing_host_primary(self):
        os.environ[SETTING] = INGRESS
        origin_file = self.runtime.state_dir / 'dashboard-origin.json'
        origin_file.chmod(0o666)
        for headers in ({**self.headers, 'origin': INGRESS}, {'sec-fetch-site': 'same-origin', 'x-test-session': 'valid'}):
            self.assertEqual(self.client.post(self.plugin_prefix + '/pair', headers=headers, json={}).status_code, 503)
        # An unusable public URL now says so instead of returning an empty set that
        # read as ORIGIN_DENIED to a browser and as "nothing to compare" to anything
        # without an Origin header. The invariant this test exists for is unchanged:
        # the ingress origin never substitutes for the primary.
        for primary in ('', 'not an origin', PRIMARY + '/dashboard'):
            with self.subTest(primary=primary):
                with self.assertRaises(HTTPException) as caught:
                    host.allowed_origins(primary)
                self.assertEqual((caught.exception.status_code, caught.exception.detail),
                                 (503, 'INVALID_DASHBOARD_ORIGIN'))
                self.assertEqual(host.allowed_origins(primary, required=False), set())
        self.assertEqual(host.allowed_origins(PRIMARY + '/'), {host.origin(PRIMARY), host.origin(INGRESS)})
        self.assert_no_actions()


if __name__ == '__main__':
    unittest.main()


class IngressProofTests(IngressHarness, unittest.TestCase):
    """HA add-on 0.1.19: nginx's Ingress server sets X-Forwarded-Woow-Ingress-Proof to a
    per-boot secret kept in HERMES_PASEO_INGRESS_PROOF_FILE. Close direction only."""

    def setUp(self):
        super().setUp()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.proof_file = Path(temp.name) / 'proof'
        self.proof = self.write_proof(os.urandom(32).hex())
        os.environ[PROOF_SETTING] = str(self.proof_file)

    def write_proof(self, value):
        self.proof_file.write_bytes(value.encode() if isinstance(value, str) else value)
        self.proof_file.chmod(0o600)
        return value

    def sidebar(self, **overrides):
        headers = {'x-test-session': 'valid', 'origin': SIDEBAR,
                   'x-forwarded-host': 'homeassistant.local:8123', 'x-forwarded-proto': 'http',
                   PROOF_HEADER: self.proof}
        return {key: value for key, value in {**headers, **overrides}.items() if value is not None}

    def close(self):
        return [route for route in self.routes if self.is_close(route)]

    def test_plugin_uses_the_host_adapter_check_itself(self):
        self.assertIsNotNone(api.host_control)
        self.assertEqual(Path(api.host_control.__file__).resolve(), ROOT / 'host' / 'dashboard_control.py')
        self.assertEqual((host.INGRESS_PROOF_HEADER, host.INGRESS_PROOF_FILE), (PROOF_HEADER, PROOF_SETTING))

    def test_proof_lets_a_plain_http_sidebar_turn_the_plugin_off_but_not_on(self):
        # The same request without the proof is refused everywhere (rc.5 alone).
        for route in self.routes:
            with self.subTest(proof=False, route=route[:2]):
                self.assertEqual(self.request(route, self.sidebar(**{PROOF_HEADER: None})).status_code, 403)
        self.assert_no_actions()
        for route in self.routes:
            with self.subTest(proof=True, route=route[:2]):
                response = self.request(route, self.sidebar())
                if self.is_close(route):
                    self.assertEqual(response.status_code, 200, response.text)
                else:
                    self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(self.order, ['stopped', 'disabled', 'recorded', 'stopped', 'removed', 'recorded'])
        self.assertEqual([call.args[0] for call in self.runtime.call.call_args_list], ['stop'])
        for operation in (self.runtime.status, self.runtime.start, self.runtime.start_acceptance,
                          self.runtime.acceptance_status, self.signaler):
            operation.assert_not_called()
        # The page's SDK adds the default profile selector; other queries stay refused.
        stop = ('POST', self.plugin_prefix + '/stop', {})
        self.assertEqual(self.request(stop, self.sidebar(), '?profile=default').status_code, 200)
        for route in self.close():
            with self.subTest(route=route[:2]):
                self.assertEqual(self.request(route, self.sidebar(), '?profile=other').status_code, 400)

    def test_proof_must_equal_the_current_secret(self):
        for supplied in ('', ' ', self.proof.upper(), self.proof[:-1], self.proof + '0',
                         self.proof + ' ', os.urandom(32).hex(), self.proof[:32]):
            for route in self.close():
                with self.subTest(supplied=supplied, route=route[:2]):
                    self.assertEqual(self.request(route, self.sidebar(**{PROOF_HEADER: supplied})).status_code, 403)
        self.assert_no_actions()

    def test_a_missing_or_malformed_proof_file_never_proves_anything(self):
        for content in (self.proof + '\n', self.proof.upper(), self.proof[:63], '', 'z' * 64, self.proof * 2):
            self.write_proof(content)
            for route in self.close():
                with self.subTest(content=content[:8] + '...' + str(len(content)), route=route[:2]):
                    self.assertEqual(self.request(route, self.sidebar(**{PROOF_HEADER: content.strip()})).status_code, 403)
        self.proof_file.unlink()
        for route in self.close():
            with self.subTest(missing=True, route=route[:2]):
                self.assertEqual(self.request(route, self.sidebar()).status_code, 403)
        self.assert_no_actions()

    def test_duplicate_proof_header_is_refused_where_the_proof_file_is_configured(self):
        for second in (self.proof, os.urandom(32).hex()):
            headers = list(self.sidebar().items()) + [(PROOF_HEADER, second)]
            for route in self.close():
                with self.subTest(second=second == self.proof, route=route[:2]):
                    response = self.request(route, headers)
                    self.assertEqual(response.status_code, 400, response.text)
                    self.assertIn('INVALID_REQUEST', response.text)
        # Even when the browser also attests same-origin, which alone would be accepted.
        attested = {**self.headers, 'origin': INGRESS, 'sec-fetch-mode': 'cors'}
        for route in self.close():
            with self.subTest(attested=True, route=route[:2]):
                self.assertEqual(self.request(route, list(attested.items()) + [(PROOF_HEADER, 'a'), (PROOF_HEADER, 'b')]).status_code, 400)
        # Next to a valid proof, the forwarded origin must be unambiguous too.
        for name, value in (('x-forwarded-host', 'other.example'), ('x-forwarded-proto', 'https')):
            for route in self.close():
                with self.subTest(duplicate=name, route=route[:2]):
                    self.assertEqual(self.request(route, list(self.sidebar().items()) + [(name, value)]).status_code, 400)
        self.assert_no_actions()

    def test_without_the_proof_file_variable_nothing_changes(self):
        del os.environ[PROOF_SETTING]
        for route in self.close():
            with self.subTest(route=route[:2]):
                self.assertEqual(self.request(route, self.sidebar()).status_code, 403)
                duplicated = list(self.sidebar().items()) + [(PROOF_HEADER, self.proof)]
                self.assertEqual(self.request(route, duplicated).status_code, 403)
        self.assert_no_actions()
        # rc.5 behaviour, duplicated proof header included: an exact origin still works.
        exact = list({'x-test-session': 'valid', 'origin': PRIMARY}.items()) + [(PROOF_HEADER, 'a'), (PROOF_HEADER, 'b')]
        for route in self.close():
            with self.subTest(exact=True, route=route[:2]):
                self.assertEqual(self.request(route, exact).status_code, 200)
        self.assertEqual(self.order, ['stopped', 'disabled', 'recorded', 'stopped', 'removed', 'recorded'])
        os.environ[PROOF_SETTING] = ''
        for route in self.close():
            with self.subTest(empty_setting=True, route=route[:2]):
                self.assertEqual(self.request(route, self.sidebar()).status_code, 403)

    def test_plugin_without_the_host_file_keeps_the_rule_without_the_proof(self):
        stop = ('POST', self.plugin_prefix + '/stop', {})
        with patch.object(api, 'host_control', None):
            self.assertEqual(self.request(stop, self.sidebar()).status_code, 403)
        self.runtime.call.assert_not_called()
        self.assertEqual(self.request(stop, self.sidebar()).status_code, 200)

    def test_origin_must_equal_the_forwarded_proto_and_host(self):
        for overrides in ({'x-forwarded-host': 'homeassistant.local:9119'},
                          {'x-forwarded-host': 'homeassistant.local'},
                          {'x-forwarded-proto': 'https'}, {'x-forwarded-proto': 'HTTP'},
                          {'x-forwarded-proto': 'ws'}, {'x-forwarded-host': None},
                          {'x-forwarded-proto': None}, {'x-forwarded-host': ''},
                          {'x-forwarded-host': 'user@homeassistant.local:8123'},
                          {'x-forwarded-host': 'homeassistant.local:8123/path'},
                          {'x-forwarded-host': 'homeassistant.local:8123, other.example'},
                          {'origin': 'http://homeassistant.local:8080'},
                          {'origin': 'http://homeassistant.local'},
                          {'origin': 'https://homeassistant.local:8123'},
                          {'origin': 'null'}, {'origin': SIDEBAR + '/'}, {'origin': None},
                          # Two unusable values never compare equal.
                          {'origin': None, 'x-forwarded-host': 'user@homeassistant.local:8123'},
                          {'origin': 'null', 'x-forwarded-host': 'bad host'}):
            for route in self.close():
                with self.subTest(overrides=overrides, route=route[:2]):
                    self.assertEqual(self.request(route, self.sidebar(**overrides)).status_code, 403)
        self.assert_no_actions()
        # Default ports compare as origins do.
        stop = ('POST', self.plugin_prefix + '/stop', {})
        headers = self.sidebar(origin='http://homeassistant.local', **{'x-forwarded-host': 'homeassistant.local:80'})
        self.assertEqual(self.request(stop, headers).status_code, 200)

    def test_proof_does_not_override_fetch_metadata_or_the_session(self):
        for overrides, status in (({'sec-fetch-site': 'cross-site'}, 403), ({'sec-fetch-site': 'same-site'}, 403),
                                  ({'sec-fetch-site': 'none'}, 403),
                                  ({'sec-fetch-site': 'none', 'sec-fetch-mode': 'cors'}, 403),
                                  ({'sec-fetch-mode': 'navigate'}, 403), ({'sec-fetch-mode': 'no-cors'}, 403),
                                  ({'x-test-session': None}, 401)):
            for route in self.close():
                with self.subTest(overrides=overrides, route=route[:2]):
                    self.assertEqual(self.request(route, self.sidebar(**overrides)).status_code, status)
        self.assert_no_actions()
        # A trustworthy sidebar sends same-origin metadata with the proof: still accepted.
        stop = ('POST', self.plugin_prefix + '/stop', {})
        headers = self.sidebar(**{'sec-fetch-site': 'same-origin', 'sec-fetch-mode': 'cors'})
        self.assertEqual(self.request(stop, headers).status_code, 200)

    def test_shared_check_on_its_own(self):
        # Callers refuse navigate/no-cors before asking; the shared check refuses them too,
        # so a future caller cannot inherit a weaker rule.
        from starlette.requests import Request
        def ask(**overrides):
            headers = [(key.encode(), value.encode()) for key, value in self.sidebar(**overrides).items()]
            return host.ingress_proof_attests(Request({'type': 'http', 'method': 'POST', 'path': '/',
                                                       'query_string': b'', 'headers': headers}))
        self.assertIs(ask(), True)
        for overrides in ({'sec-fetch-mode': 'navigate'}, {'sec-fetch-mode': 'no-cors'},
                          {'sec-fetch-site': 'none'}, {'sec-fetch-site': 'cross-site'}, {PROOF_HEADER: None}):
            with self.subTest(overrides=overrides):
                self.assertIs(ask(**overrides), False)
        self.assertIs(ask(**{'sec-fetch-mode': 'cors', 'sec-fetch-site': 'same-origin'}), True)

    def test_proof_cannot_hide_a_malformed_ingress_origin(self):
        for value in ('', 'https://ha.example/', 'not a url'):
            os.environ[SETTING] = value
            for route in self.close():
                with self.subTest(value=value, route=route[:2]):
                    response = self.request(route, self.sidebar())
                    expected = 400 if route[1].startswith(self.plugin_prefix) else 503
                    self.assertEqual(response.status_code, expected, response.text)
                    self.assertIn('INVALID_DASHBOARD_ORIGIN', response.text)
        self.assert_no_actions()


class CloseDirectionPluginGapTests(IngressHarness, unittest.TestCase):
    """Plugin-side twins of host-only checks (mutants M3 and M7 in the rc.5 review)."""

    def test_sec_fetch_site_none_is_not_browser_attestation(self):
        # A navigation-like "none" with a cors mode is not what a same-origin fetch sends.
        for route in self.routes:
            if self.is_close(route):
                with self.subTest(route=route[:2]):
                    headers = {**self.headers, 'origin': INGRESS, 'sec-fetch-site': 'none', 'sec-fetch-mode': 'cors'}
                    self.assertEqual(self.request(route, headers).status_code, 403)
        self.assert_no_actions()

    def test_malformed_ingress_origin_rejects_attested_close_requests(self):
        for value in ('', ' ', 'https://ha.example/', 'https://ha.example?x=1', 'ftp://ha.example'):
            os.environ[SETTING] = value
            for route in self.routes:
                if self.is_close(route):
                    with self.subTest(value=value, route=route[:2]):
                        headers = {**self.headers, 'origin': INGRESS, 'sec-fetch-mode': 'cors'}
                        response = self.request(route, headers)
                        expected = 400 if route[1].startswith(self.plugin_prefix) else 503
                        self.assertEqual(response.status_code, expected, response.text)
                        self.assertIn('INVALID_DASHBOARD_ORIGIN', response.text)
        self.assert_no_actions()
