import importlib.util
import os
import signal
import asyncio
import unittest
from pathlib import Path
from unittest.mock import Mock
from types import SimpleNamespace

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

path = Path(__file__).resolve().parents[1] / 'host/dashboard_control.py'
spec = importlib.util.spec_from_file_location('test_dashboard_control', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DashboardControlTests(unittest.TestCase):
    def setUp(self):
        self.signaler = Mock()
        self.pid_reader = Mock(return_value=os.getpid())
        self.control = module.Control(self.pid_reader, self.signaler, delay=0)
        self.enabled = True
        def require_auth(request):
            if request.headers.get('x-test-session') != 'valid':
                raise HTTPException(401)
        app = FastAPI()
        app.include_router(module.make_router(require_auth, lambda: 'https://hermes.test',
                                             lambda: self.enabled, self.control))
        self.client = TestClient(app)
        self.headers = {'x-test-session': 'valid', 'origin': 'https://hermes.test',
                        'sec-fetch-site': 'same-origin'}

    def post(self, **kwargs):
        return self.client.post(module.PREFIX + '/reload', headers=self.headers, **kwargs)

    def test_host_capability_and_reload_work_without_plugin_backend(self):
        r = self.client.get(module.PREFIX + '/capabilities', headers=self.headers)
        self.assertTrue(r.json()['supported'])
        self.assertEqual(self.client.get('/api/plugins/hermes-paseo/status').status_code, 404)
        r = self.post(json={'confirm': True})
        self.assertEqual(r.status_code, 202)
        self.assertEqual(r.json()['generation'], self.control.generation)
        self.signaler.assert_called_once_with(os.getpid(), signal.SIGTERM)
        self.assertEqual(r.headers['cache-control'], 'no-store')

    def test_unauthenticated_and_disabled_never_signal(self):
        self.assertEqual(self.client.post(module.PREFIX + '/reload', json={'confirm': True}).status_code, 401)
        self.enabled = False
        self.assertEqual(self.post(json={'confirm': True}).status_code, 403)
        self.signaler.assert_not_called()

    def test_cross_site_missing_origin_and_forwarded_headers_never_signal(self):
        for headers in ({**self.headers, 'origin': 'https://evil.test'},
                        {**self.headers, 'sec-fetch-site': 'cross-site'},
                        {'x-test-session': 'valid', 'x-forwarded-host': 'hermes.test',
                         'x-forwarded-proto': 'https'}):
            r = self.client.post(module.PREFIX + '/reload', headers=headers, json={'confirm': True})
            self.assertEqual(r.status_code, 403)
        self.signaler.assert_not_called()

    def test_scope_confirmation_and_size_are_closed(self):
        for body in ({}, {'confirm': False}, {'confirm': 1}, {'confirm': True, 'pid': 1}, []):
            self.assertEqual(self.post(json=body).status_code, 400)
        headers = {**self.headers, 'content-type': 'application/json'}
        for body, status in (('{"confirm":true,"confirm":true}', 400), ('x' * 129, 413)):
            r = self.client.post(module.PREFIX + '/reload', headers=headers, content=body)
            self.assertEqual(r.status_code, status)
        self.assertEqual(self.client.post(module.PREFIX + '/reload?profile=other',
                                         headers=self.headers, json={'confirm': True}).status_code, 400)
        self.signaler.assert_not_called()

    def test_duplicate_request_and_wrong_supervisor_never_restart_again(self):
        self.assertEqual(self.post(json={'confirm': True}).status_code, 202)
        self.assertEqual(self.post(json={'confirm': True}).status_code, 409)
        self.assertEqual(self.signaler.call_count, 1)
        self.control.pending = False
        self.pid_reader.return_value = os.getpid() + 1
        self.assertEqual(self.post(json={'confirm': True}).status_code, 503)
        self.assertEqual(self.signaler.call_count, 1)

    def test_supervisor_is_rechecked_and_signal_failure_allows_retry(self):
        self.pid_reader.side_effect = [os.getpid(), os.getpid() + 1]
        self.assertEqual(self.post(json={'confirm': True}).status_code, 202)
        self.signaler.assert_not_called()
        self.assertFalse(self.control.pending)
        self.pid_reader.side_effect = None
        self.signaler.side_effect = PermissionError()
        self.assertEqual(self.post(json={'confirm': True}).status_code, 202)
        self.assertFalse(self.control.pending)

    def test_native_install_places_control_before_spa_and_is_idempotent(self):
        app = FastAPI()
        @app.get('/{full_path:path}')
        def spa(full_path):
            return {'spa': True}
        server = SimpleNamespace(app=app, _require_token=lambda request: None)
        module.install(server, lambda: True, lambda: 'https://hermes.test', self.control)
        routes_after_first_install = tuple(app.router.routes)
        module.install(server, lambda: True, lambda: 'https://hermes.test', self.control)
        self.assertEqual(tuple(app.router.routes), routes_after_first_install)
        client = TestClient(app)
        r = client.get(module.PREFIX + '/capabilities', headers=self.headers)
        self.assertTrue(r.json()['supported'])
        self.assertNotIn('spa', r.json())
        self.assertEqual(client.get('/sessions').json(), {'spa': True})
        self.assertEqual(client.post(module.PREFIX + '/reload', headers=self.headers,
                                     json={'confirm': False}).status_code, 400)
        self.signaler.assert_not_called()


class LifecycleMiddlewareTests(unittest.TestCase):
    def setUp(self):
        self.order = []
        self.life = SimpleNamespace(error=None)
        async def run():
            await asyncio.Event().wait()
        self.life.run = run
        self.life.stop_for_disable = lambda record: self.order.append('stopped')
        self.life.mark_disabled = lambda: self.order.append('recorded')
        app = FastAPI()
        @app.middleware('http')
        async def native_auth_gate(request, call_next):
            if request.headers.get('x-test-session') == 'valid':
                request.state.session = 'verified-by-native-gate'
            return await call_next(request)
        @app.post('/api/dashboard/agent-plugins/hermes-paseo/disable')
        def disable():
            self.order.append('disabled')
            return {'ok': True}
        @app.delete('/api/dashboard/agent-plugins/hermes-paseo')
        def remove():
            self.order.append('removed')
            return {'ok': True}
        def auth(request):
            if getattr(request.state, 'session', None) != 'verified-by-native-gate':
                raise HTTPException(401)
        server = SimpleNamespace(app=app, _require_token=auth)
        module.install(server, enabled=lambda: True, public_origin=lambda: 'https://hermes.test',
                       control=module.Control(lambda: os.getpid(), Mock(), 0), lifecycle=self.life)
        self.client = TestClient(app)
        self.headers = {'x-test-session': 'valid', 'origin': 'https://hermes.test',
                        'sec-fetch-site': 'same-origin'}

    def test_gui_disable_and_remove_stop_before_source_is_removed(self):
        with self.client:
            self.assertEqual(self.client.post('/api/dashboard/agent-plugins/hermes-paseo/disable', headers=self.headers).status_code, 200)
            self.assertEqual(self.order, ['stopped', 'disabled', 'recorded'])
            self.order.clear()
            self.assertEqual(self.client.delete('/api/dashboard/agent-plugins/hermes-paseo', headers=self.headers).status_code, 200)
            self.assertEqual(self.order, ['stopped', 'removed', 'recorded'])

    def test_denied_requests_cannot_stop_or_remove(self):
        with self.client:
            r = self.client.delete('/api/dashboard/agent-plugins/hermes-paseo')
            self.assertEqual(r.status_code, 401)
            r = self.client.delete('/api/dashboard/agent-plugins/hermes-paseo',
                                   headers={**self.headers, 'origin': 'https://evil.test'})
            self.assertEqual(r.status_code, 403)
            self.assertEqual(self.order, [])


class LifecycleApp:
    """The native disable/delete routes behind the adapter middleware, for one public URL."""

    def build(self, public_url):
        self.order = []
        self.life = SimpleNamespace(error=None)
        async def run():
            await asyncio.Event().wait()
        self.life.run = run
        self.life.stop_for_disable = lambda record: self.order.append('stopped')
        self.life.mark_disabled = lambda: self.order.append('recorded')
        app = FastAPI()
        @app.middleware('http')
        async def native_auth_gate(request, call_next):
            if request.headers.get('x-test-session') == 'valid':
                request.state.session = 'verified-by-native-gate'
            return await call_next(request)
        @app.post('/api/dashboard/agent-plugins/hermes-paseo/disable')
        def disable():
            self.order.append('disabled')
            return {'ok': True}
        @app.delete('/api/dashboard/agent-plugins/hermes-paseo')
        def remove():
            self.order.append('removed')
            return {'ok': True}
        def auth(request):
            if getattr(request.state, 'session', None) != 'verified-by-native-gate':
                raise HTTPException(401)
        server = SimpleNamespace(app=app, _require_token=auth)
        module.install(server, enabled=lambda: True, public_origin=lambda: public_url,
                       control=module.Control(lambda: os.getpid(), Mock(), 0), lifecycle=self.life)
        return TestClient(app)

class UnusablePublicUrlTests(LifecycleApp, unittest.TestCase):
    """Turning the plugin off must not need the public URL the plugin itself needs.

    This middleware is installed by the adapter and survives the plugin, so an unset
    or malformed HERMES_DASHBOARD_PUBLIC_URL used to leave the host unable to disable
    or remove the plugin at all: allowed_origins() returned an empty set, every Origin
    header then failed the comparison, and both routes answered 403 without ever
    calling stop_for_disable.
    """

    # What a browser sends for the page's own fetch() from an https origin: both Fetch
    # Metadata headers together. rc.5 needs both before it trusts the metadata alone.
    HEADERS = {'x-test-session': 'valid', 'origin': 'https://hermes.test',
               'sec-fetch-site': 'same-origin', 'sec-fetch-mode': 'cors'}

    def test_disable_and_remove_survive_an_unusable_public_url(self):
        for public_url in ('', 'not an origin', 'https://hermes.test/dashboard'):
            with self.subTest(public_url=public_url):
                client = self.build(public_url)
                with client:
                    self.assertEqual(client.post('/api/dashboard/agent-plugins/hermes-paseo/disable',
                                                 headers=self.HEADERS).status_code, 200)
                    self.assertEqual(self.order, ['stopped', 'disabled', 'recorded'])
                    self.order.clear()
                    self.assertEqual(client.delete('/api/dashboard/agent-plugins/hermes-paseo',
                                                   headers=self.HEADERS).status_code, 200)
                    self.assertEqual(self.order, ['stopped', 'removed', 'recorded'])

    def test_an_unusable_public_url_does_not_open_the_route_to_anyone_else(self):
        client = self.build('')
        with client:
            for headers in ({'origin': 'https://hermes.test', 'sec-fetch-site': 'same-origin'},
                            {**self.HEADERS, 'sec-fetch-site': 'cross-site'},
                            {**self.HEADERS, 'sec-fetch-mode': 'no-cors'},
                            {'x-test-session': 'valid'}):
                with self.subTest(headers=sorted(headers)):
                    r = client.delete('/api/dashboard/agent-plugins/hermes-paseo', headers=headers)
                    self.assertIn(r.status_code, (401, 403))
            self.assertEqual(self.order, [])

    def test_an_unusable_public_url_without_fetch_metadata_is_denied(self):
        # rc.9 skipped the comparison when the allowed set was empty. With metadata
        # now optional on this route, that would have opened it to any page without
        # metadata, so an empty set plus no metadata is a refusal.
        client = self.build('')
        with client:
            for headers, detail in (
                    ({'x-test-session': 'valid', 'origin': 'https://hermes.test'}, 'ORIGIN_DENIED'),
                    ({'x-test-session': 'valid', 'origin': 'http://hermes-lan.test:9119'}, 'ORIGIN_DENIED'),
                    ({'x-test-session': 'valid'}, 'ORIGIN_REQUIRED'),
                    # Site without mode is not something a browser sends; not trusted alone.
                    ({**self.HEADERS, 'sec-fetch-mode': None}, 'ORIGIN_DENIED'),
                    ({**self.HEADERS, 'sec-fetch-site': 'none'}, 'ORIGIN_DENIED')):
                headers = {key: value for key, value in headers.items() if value is not None}
                for method, path in (('POST', '/api/dashboard/agent-plugins/hermes-paseo/disable'),
                                     ('DELETE', '/api/dashboard/agent-plugins/hermes-paseo')):
                    with self.subTest(headers=sorted(headers), route=method):
                        r = client.request(method, path, headers=headers)
                        self.assertEqual((r.status_code, r.json()['detail']), (403, detail))
            self.assertEqual(self.order, [])

    def test_a_malformed_ingress_origin_still_closes_both_routes(self):
        # Unlike an absent public URL, this value is set deliberately: a broken one is
        # a signal, so require_origin_config=False must not relax it.
        os.environ['HERMES_PASEO_INGRESS_ORIGIN'] = 'ftp://ha.example'
        self.addCleanup(os.environ.pop, 'HERMES_PASEO_INGRESS_ORIGIN', None)
        client = self.build('https://hermes.test')
        with client:
            for method, path in (('POST', '/api/dashboard/agent-plugins/hermes-paseo/disable'),
                                 ('DELETE', '/api/dashboard/agent-plugins/hermes-paseo')):
                with self.subTest(route=(method, path)):
                    r = client.request(method, path, headers=self.HEADERS)
                    self.assertEqual((r.status_code, r.json()['detail']),
                                     (503, 'INVALID_DASHBOARD_ORIGIN'))
            self.assertEqual(self.order, [])


class CloseDirectionOriginTests(LifecycleApp, unittest.TestCase):
    """rc.5: native Disable/Delete accept a browser-attested same-origin request from
    an entry the operator has not configured (HA Ingress without paseo_ingress_url),
    and a plain-http request without Fetch Metadata only by exact match."""

    # Reserved names stand in for the add-on's derived http://<LAN IP>:9119 and for an HA
    # entry nobody configured; localhost is a potentially trustworthy origin, like H1's.
    LAN = 'http://hermes-lan.test:9119'
    INGRESS = 'http://localhost:28323'
    ROUTES = (('POST', '/api/dashboard/agent-plugins/hermes-paseo/disable', 'disabled'),
              ('DELETE', '/api/dashboard/agent-plugins/hermes-paseo', 'removed'))

    def send(self, client, headers):
        headers = {key: value for key, value in headers.items() if value is not None}
        return [client.request(method, path, headers=headers) for method, path, _ in self.ROUTES]

    def test_attested_same_origin_from_an_unconfigured_entry_turns_the_plugin_off(self):
        for mode in ('cors', 'same-origin'):
            with self.subTest(mode=mode):
                client = self.build(self.LAN)
                with client:
                    responses = self.send(client, {'x-test-session': 'valid', 'origin': self.INGRESS,
                                                   'sec-fetch-site': 'same-origin', 'sec-fetch-mode': mode})
                    self.assertEqual([r.status_code for r in responses], [200, 200])
                    self.assertEqual(self.order, ['stopped', 'disabled', 'recorded',
                                                  'stopped', 'removed', 'recorded'])

    def test_plain_http_without_fetch_metadata_works_on_an_exact_match(self):
        # Browsers send no Sec-Fetch-* to a plain-http origin. rc.4 required them here,
        # so the HA LAN Dashboard (http://<ip>:9119) could never disable or delete.
        client = self.build(self.LAN)
        with client:
            responses = self.send(client, {'x-test-session': 'valid', 'origin': self.LAN})
            self.assertEqual([r.status_code for r in responses], [200, 200])
            self.assertEqual(self.order, ['stopped', 'disabled', 'recorded',
                                          'stopped', 'removed', 'recorded'])

    def test_plain_http_mismatch_and_same_site_sibling_port_without_metadata_are_denied(self):
        # Another port on the same host is same-site: the Lax session cookie goes with a
        # body-less POST, which needs no preflight. Only the exact match stops it.
        client = self.build(self.LAN)
        with client:
            for entry in ('http://hermes-lan.test:8123', 'http://hermes-lan.test:8080', 'http://hermes-lan.test',
                          'https://hermes-lan.test:9119', self.INGRESS, 'http://homeassistant.local:9119'):
                with self.subTest(origin=entry):
                    responses = self.send(client, {'x-test-session': 'valid', 'origin': entry})
                    self.assertEqual([(r.status_code, r.json()['detail']) for r in responses],
                                     [(403, 'ORIGIN_DENIED')] * 2)
            self.assertEqual(self.order, [])

    def test_metadata_that_is_not_an_attested_same_origin_fetch_is_denied(self):
        client = self.build(self.LAN)
        base = {'x-test-session': 'valid', 'origin': self.INGRESS,
                'sec-fetch-site': 'same-origin', 'sec-fetch-mode': 'cors'}
        with client:
            for overrides in ({'sec-fetch-site': 'cross-site'}, {'sec-fetch-site': 'same-site'},
                              {'sec-fetch-site': 'none'}, {'sec-fetch-mode': None},
                              {'sec-fetch-mode': 'no-cors'}, {'sec-fetch-mode': 'navigate'},
                              {'origin': 'null'}, {'origin': ''}, {'origin': self.INGRESS + '/'},
                              {'origin': 'https://user@ha.example'}, {'origin': None, 'sec-fetch-site': None}):
                with self.subTest(overrides=overrides):
                    responses = self.send(client, {**base, **overrides})
                    self.assertEqual([r.status_code for r in responses], [403, 403])
            self.assertEqual(self.order, [])

    def test_attested_metadata_does_not_replace_the_native_session(self):
        client = self.build(self.LAN)
        with client:
            responses = self.send(client, {'origin': self.INGRESS, 'sec-fetch-site': 'same-origin',
                                           'sec-fetch-mode': 'cors'})
            self.assertEqual([r.status_code for r in responses], [401, 401])
            self.assertEqual(self.order, [])

    def test_routes_that_open_access_keep_the_exact_origin(self):
        # Reload and capabilities are not close-direction: an attested same-origin
        # request from an unconfigured entry is still refused.
        def require_auth(request):
            if request.headers.get('x-test-session') != 'valid':
                raise HTTPException(401)
        signaler = Mock()
        app = FastAPI()
        app.include_router(module.make_router(require_auth, lambda: self.LAN, lambda: True,
                                              module.Control(lambda: os.getpid(), signaler, 0)))
        client = TestClient(app)
        headers = {'x-test-session': 'valid', 'origin': self.INGRESS,
                   'sec-fetch-site': 'same-origin', 'sec-fetch-mode': 'cors'}
        self.assertEqual(client.get(module.PREFIX + '/capabilities', headers=headers).status_code, 403)
        self.assertEqual(client.post(module.PREFIX + '/reload', headers=headers,
                                     json={'confirm': True}).status_code, 403)
        self.assertEqual(client.post(module.PREFIX + '/reload', headers={**headers, 'origin': self.LAN},
                                     json={'confirm': True}).status_code, 202)
        self.assertEqual(signaler.call_count, 1)


class UnusablePublicUrlRouterTests(unittest.TestCase):
    """The control routes name the host's own misconfiguration instead of blaming the
    caller's origin, and no longer let a request without an Origin header through
    unchecked just because nothing could be compared."""

    def build(self, public_url):
        def require_auth(request):
            if request.headers.get('x-test-session') != 'valid':
                raise HTTPException(401)
        app = FastAPI()
        app.include_router(module.make_router(
            require_auth, lambda: public_url, lambda: True,
            module.Control(lambda: os.getpid(), Mock(), 0)))
        return TestClient(app)

    def test_unusable_public_url_is_reported_not_blamed_on_the_caller(self):
        for public_url in ('', 'not an origin', 'https://hermes.test/dashboard'):
            client = self.build(public_url)
            for headers in ({'x-test-session': 'valid', 'origin': 'https://hermes.test',
                             'sec-fetch-site': 'same-origin'},
                            {'x-test-session': 'valid'}):       # no Origin: used to pass
                with self.subTest(public_url=public_url, headers=sorted(headers)):
                    r = client.get(module.PREFIX + '/capabilities', headers=headers)
                    self.assertEqual((r.status_code, r.json()['detail']),
                                     (503, 'INVALID_DASHBOARD_ORIGIN'))
                    r = client.post(module.PREFIX + '/reload', headers=headers,
                                    json={'confirm': True})
                    self.assertEqual((r.status_code, r.json()['detail']),
                                     (503, 'INVALID_DASHBOARD_ORIGIN'))

    def test_a_usable_public_url_is_unaffected(self):
        client = self.build('https://hermes.test')
        headers = {'x-test-session': 'valid', 'origin': 'https://hermes.test',
                   'sec-fetch-site': 'same-origin'}
        r = client.get(module.PREFIX + '/capabilities', headers=headers)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['supported'])


if __name__ == '__main__':
    unittest.main()
