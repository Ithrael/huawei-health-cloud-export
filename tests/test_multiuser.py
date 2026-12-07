from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch


with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'web'), *sys.path]):
    import accounts
    import public
    from service import WebError
    from store import production_store


PHONES = ('13800000001', '13800000002')


class DatabaseTransportTests(unittest.TestCase):
    def test_tls_defaults_to_required_and_can_be_disabled_explicitly(self):
        driver = Mock()
        with TemporaryDirectory() as temporary:
            password = Path(temporary) / 'password'
            session_key = Path(temporary) / 'key'
            password.write_text('fixture-only')
            session_key.write_text('00' * 32)
            env = {'HH_DB_HOST': 'db.example.test', 'HH_DB_NAME': 'huawei', 'HH_DB_USER': 'fixture',
                   'HH_DB_PASSWORD_FILE': str(password), 'HH_SESSION_KEY_FILE': str(session_key)}
            with patch.dict(os.environ, env, clear=True), patch.dict(sys.modules, pymysql=driver), \
                    patch('store.MySQLStore') as store, patch('store.ssl.create_default_context') as tls:
                production_store()
                store.call_args.args[0]()
                self.assertIs(driver.connect.call_args.kwargs['ssl'], tls.return_value)
                self.assertNotIn('ssl_disabled', driver.connect.call_args.kwargs)

                os.environ['HH_DB_TLS'] = 'disabled'
                production_store()
                store.call_args.args[0]()
                self.assertTrue(driver.connect.call_args.kwargs['ssl_disabled'])
                self.assertNotIn('ssl', driver.connect.call_args.kwargs)
                tls.assert_called_once()


class FakeStore:
    def __init__(self):
        self.rows = {}
        self.renewals = {}

    def limit(self, *_):
        pass

    def bind(self, phone, session, key):
        self.rows[phone] = (dict(session), key)
        self.renewals[phone] = ('ready', int(session['accessTokenExpireTime']) // 1000 - 120)

    @contextmanager
    def lease(self, phone=None, *, key=None):
        if key is not None:
            owned = next((number for number, (_, token) in self.rows.items() if token == key), None)
            if owned is None:
                raise WebError(401, 'invalid_api_key')
            if owned != phone:
                raise WebError(404, 'account_not_found')
        if phone not in self.rows:
            raise WebError(404, 'account_not_found')
        renewal, due = self.renewals[phone]
        yield {'phone': phone, 'renewal': renewal, 'renew_at': due, 'now': int(time.time()),
               'session_ciphertext': self.rows[phone][0]}, b'fixture-lease'

    def decrypt(self, _, session):
        return dict(session)

    def save(self, phone, _, session):
        self.bind(phone, session, self.rows[phone][1])

    def defer(self, phone, _, delay):
        self.renewals[phone] = ('retrying', int(time.time()) + delay) if delay else ('reauth_required', None)

    def due(self):
        now = int(time.time())
        return [phone for phone, (_, due) in self.renewals.items() if due is not None and due <= now]

    def prune_limits(self):
        pass


class MultiUserTests(unittest.TestCase):
    def setUp(self):
        network = patch('socket.socket', side_effect=AssertionError('Offline only'))
        network.start()
        self.addCleanup(network.stop)
        self.store = FakeStore()
        self.browsers = []
        for index in range(3):
            browser = Mock()
            session = dict(uid=f'fixture-{index}', accessToken=f'fake-access-{index}', refreshToken=f'fake-refresh-{index}',
                           accessTokenExpireTime=int(time.time() * 1000) + 600000)
            browser.step.side_effect = [{'step': 'sms', 'canSend': True}, {'step': 'sms', 'canSend': False},
                                        {'session': session}]
            self.browsers.append(browser)
        self.service = accounts.Accounts(self.store, Mock(side_effect=self.browsers), browsers=2)
        self.app = public.Application(self.service)

    def request(self, path, data, token=None, *, scheme='https'):
        raw = json.dumps(data).encode()
        response = Mock()
        env = {'PATH_INFO': path, 'REQUEST_METHOD': 'POST', 'wsgi.url_scheme': scheme, 'REMOTE_ADDR': '192.0.2.7',
               'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)), 'wsgi.input': BytesIO(raw)}
        if token:
            env['HTTP_AUTHORIZATION'] = 'Bearer ' + token
        out, = self.app(env, response)
        return int(response.call_args.args[0].split()[0]), json.loads(out)

    def start(self, phone):
        status, result = self.request('/api/auth/start', {'phone': phone, 'password': 'fixture'})
        self.assertEqual(status, 200)
        self.assertFalse(result['smsRequested'])
        return result['attemptToken']

    def connect(self, challenge, index):
        status, result = self.request('/api/auth/send', {}, challenge)
        self.assertEqual(status, 200)
        self.assertFalse(result['canSend'])
        self.assertTrue(result['smsRequested'])
        self.assertEqual(self.request('/api/auth/send', {}, challenge)[0], 409)
        context = dict(uid=f'fixture-{index}', siteId=1, nationalCode='CN')
        with patch.object(accounts.health.Client, 'post', return_value=context):
            status, result = self.request('/api/auth/verify', {'code': '000001'}, challenge)
        self.assertEqual(status, 200)
        self.assertEqual(result['step'], 'connected')
        self.assertEqual(self.request('/api/auth/status', {}, challenge), (200, result))
        return result['apiKey']

    def test_separate_challenges_sessions_and_query_keys(self):
        first, second = [self.start(phone) for phone in PHONES]
        self.assertNotEqual(first, second)
        self.assertEqual(self.request('/api/auth/send', {})[0], 401)
        self.assertEqual(self.request('/api/auth/verify', {'code': '000001'}, second)[0], 409)
        first_key = self.connect(first, 0)
        self.assertEqual(self.browsers[1].step.call_count, 1)
        second_key = self.connect(second, 1)
        self.assertNotEqual(first_key, second_key)
        self.assertEqual(self.request('/api/auth/status', {}, first_key)[0], 401)
        self.assertEqual(self.request('/api/v1/health', {'phone': PHONES[0]}, first)[0], 401)
        self.assertEqual(self.request('/api/v1/health', {'phone': PHONES[1]}, first_key)[0], 404)
        first_phone = {'phone': PHONES[0], 'days': 7, 'types': [7]}
        result = {'manifest': {'stoppedOnAuthOrRateLimit': False}, 'datasets': {'sample': {'refreshToken': 'fake'}}}
        with patch.object(accounts, 'read_health', return_value=result) as export:
            status, output = self.request('/api/v1/health', first_phone, first_key)
            self.assertEqual(status, 200)
            self.assertEqual(output['datasets']['sample']['refreshToken'], '[已隐藏凭据]')
            self.assertEqual(export.call_args.args[0].session['uid'], 'fixture-0')

    def test_background_renewal_keeps_query_key_and_isolates_revoked_account(self):
        first_key, second_key = [self.connect(self.start(phone), index) for index, phone in enumerate(PHONES)]
        now = int(time.time())
        for phone in PHONES:
            self.store.renewals[phone] = ('ready', now)

        refresh_path = '/commonAbility/userAccessToken/refresh'
        context_path = '/commonAbility/userAccessToken/query'

        def huawei_reply(client, host, path, body):
            self.assertEqual(host, accounts.health.AUTH)
            uid = client.session['uid']
            if path == refresh_path:
                self.assertEqual(body['refreshToken'], 'fake-refresh-' + uid[-1])
                if uid == 'fixture-0':
                    raise accounts.health.HealthError(f'HTTP 401 at {path}')
                return dict(uid=uid, accessToken='rotated-access', refreshToken='rotated-refresh',
                            accessTokenExpireTime=(now + 3600) * 1000)
            self.assertEqual(path, context_path)
            self.assertEqual(body['accessToken'], 'rotated-access')
            return dict(uid=uid, siteId=1, nationalCode='CN')

        stop = Mock()
        stop.is_set.side_effect = lambda: stop.wait.called
        with patch.object(accounts.health.Client, 'post', autospec=True, side_effect=huawei_reply) as upstream:
            self.service.renew_due(stop)
        self.assertEqual(upstream.call_count, 3)
        self.assertEqual(self.store.renewals[PHONES[0]], ('reauth_required', None))
        self.assertEqual(self.store.rows[PHONES[0]][0]['refreshToken'], 'fake-refresh-0')
        self.assertEqual(self.store.rows[PHONES[1]][0]['refreshToken'], 'rotated-refresh')
        self.assertFalse(self.store.due())
        self.assertEqual(self.request('/api/v1/health', {'phone': PHONES[0]}, first_key),
                         (503, {'error': 'reauth_required'}))
        result = {'manifest': {'stoppedOnAuthOrRateLimit': False}}
        with patch.object(accounts, 'read_health', return_value=result) as export:
            self.assertEqual(self.request('/api/v1/health', {'phone': PHONES[1]}, second_key), (200, result))
        self.assertEqual(export.call_args.args[0].session['accessToken'], 'rotated-access')
        self.assertEqual(self.service.browser_factory.call_count, 2)

    def test_limits_replay_and_expired_attempt(self):
        first = self.start(PHONES[0])
        data = {'phone': PHONES[0], 'password': 'fixture'}
        self.assertEqual(self.request('/api/auth/start', data)[0], 409)
        self.start(PHONES[1])
        data['phone'] = '13800000003'
        self.assertEqual(self.request('/api/auth/start', data)[0], 503)
        self.assertEqual(self.request('/api/auth/start', data, scheme='http')[0], 403)
        self.service.attempts[accounts.digest(first)].expires = time.monotonic() - 1
        self.assertEqual(self.request('/api/auth/status', {}, first)[0], 410)
        self.browsers[0].close.assert_called_once()
        self.assertEqual(self.request('/api/auth/status', {}, first)[0], 404)
        self.assertEqual(self.request('/api/auth/start', data)[0], 200)
