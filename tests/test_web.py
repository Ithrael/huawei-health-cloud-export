import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from web import service as web


PHONE = '13800000000'
OTHER_PHONE = '13900000000'


class WebServiceTests(unittest.TestCase):
    def setUp(self):
        network = patch('socket.socket', side_effect=AssertionError('Offline only'))
        network.start()
        self.addCleanup(network.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.browser = Mock()
        self.service = web.Service(self.directory, lambda: self.browser)
        self.session = dict(uid='fixture-owner', accessToken='fake-access',
                            refreshToken='fake-refresh', accessTokenExpireTime=int(time.time() * 1000) + 600000)
        self.context = dict(uid='fixture-owner', siteId=1, nationalCode='CN')

    def login(self, session=None):
        self.browser.step.side_effect = [{'step': 'sms', 'canSend': True}, {'session': session or self.session}]
        self.assertEqual(self.service.login('start', {'phone': '+86' + PHONE, 'password': 'fake'})['step'], 'sms')
        with patch.object(web.health.Client, 'post', return_value=self.context):
            return self.service.login('verify', {'code': '000001'})

    def test_bind_phone_and_issue_key_once(self):
        first = self.login()
        saved = self.service.saved()
        self.assertEqual(saved['phone'], PHONE)
        self.assertEqual(saved['apiKeyHash'], web.key_hash(first['apiKey']))
        self.assertEqual(self.service.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(first['account']['phone'], '138****0000')
        self.assertFalse(first['account']['loginInProgress'])
        self.browser.close.assert_called_once()
        self.assertNotIn(first['apiKey'], self.service.path.read_text())
        self.assertNotIn('apiKey', self.login())
        with self.assertRaisesRegex(web.WebError, 'account_mismatch'):
            self.login(dict(self.session, uid='other-owner'))
        self.assertEqual(self.service.saved(), saved)

    def test_wrong_phone_and_old_key_do_not_start_export(self):
        key = self.login()['apiKey']
        with patch.object(web, 'export') as export:
            with self.assertRaisesRegex(web.WebError, 'account_not_found'):
                self.service.query(key, {'phone': OTHER_PHONE})
            self.service.rotate_key()
            with self.assertRaisesRegex(web.WebError, 'invalid_api_key'):
                self.service.query(key, {'phone': PHONE})
            export.assert_not_called()

    def test_query_preserves_coverage_and_cleans_temporary_output(self):
        key = self.login()['apiKey']
        manifest = dict(status='partial', stoppedOnAuthOrRateLimit=False, issues=[])
        directories = []

        def fake_export(client, output, *, days, selected):
            directories.append(output)
            self.assertEqual(client.session['uid'], self.session['uid'])
            self.assertEqual((days, selected), (8, {7, 9}))
            (output / 'datasets').mkdir()
            (output / 'datasets/fake.json').write_text(json.dumps(
                {'accessToken': 'not-for-api', 'unknown': 'preserved', 'complete': False}))
            return manifest

        with patch.object(web, 'export', side_effect=fake_export):
            result = self.service.query(key, {'phone': PHONE, 'days': 8, 'types': [7, 9]})
        self.assertEqual(result['manifest'], manifest)
        self.assertEqual(result['datasets']['fake.json']['unknown'], 'preserved')
        self.assertNotIn('not-for-api', json.dumps(result))
        self.assertFalse(directories[0].exists())

    def test_import_keeps_initial_key_and_reauth_preserves_rotated_key(self):
        first_key = 'fixture-api-key'
        transferred = dict(self.session, phone=PHONE, apiKeyHash=web.key_hash(first_key))
        with patch.object(web.health.Client, 'post', return_value=self.context) as upstream:
            self.assertTrue(self.service.import_web_session(transferred)['connected'])
            self.assertEqual(self.service.saved()['apiKeyHash'], web.key_hash(first_key))
            rotated = self.service.rotate_key()['apiKey']
            self.service.import_web_session(transferred)
            self.assertEqual(self.service.saved()['apiKeyHash'], web.key_hash(rotated))
            with self.assertRaisesRegex(web.WebError, 'account_mismatch'):
                self.service.import_web_session(dict(transferred, phone=OTHER_PHONE))
            self.assertEqual(upstream.call_count, 2)

    def test_refresh_rotates_tokens_and_keeps_binding(self):
        key = self.login()['apiKey']
        session = self.service.saved()
        session['accessTokenExpireTime'] = int(time.time() * 1000) + 60000
        web.health.private_json(self.service.path, session)
        update = dict(self.session, accessToken='new-access', refreshToken='new-refresh')
        with patch.object(web.health.Client, 'post', side_effect=[update, self.context]) as upstream:
            self.service.refresh_due()
            self.service.refresh_due()
        self.assertEqual(upstream.call_count, 2)
        saved = self.service.saved()
        self.assertEqual((saved['phone'], saved['apiKeyHash']), (PHONE, web.key_hash(key)))
        self.assertEqual(saved['refreshToken'], 'new-refresh')

    def test_refresh_pauses_if_huawei_rejects_session(self):
        self.login()
        session = self.service.saved()
        session['accessTokenExpireTime'] = 1
        web.health.private_json(self.service.path, session)
        failure = web.health.HealthError('HTTP 401 at refresh')
        with patch.object(web.health.Client, 'post', side_effect=failure) as upstream:
            self.service.refresh_due()
            self.service.refresh_due()
        self.assertEqual(self.service.status()['renewal'], 'reauth_required')
        upstream.assert_called_once()

    def test_manual_refresh_runs_before_expiry_and_preserves_query_key(self):
        key = self.login()['apiKey']
        update = dict(self.session, accessToken='new-access', refreshToken='new-refresh')
        with patch.object(web.health.Client, 'post', side_effect=[update, self.context]) as upstream:
            result = self.service.refresh_now()
        self.assertEqual(result['renewal'], 'ready')
        self.assertNotIn('new-access', str(result))
        self.assertEqual(self.service.saved()['apiKeyHash'], web.key_hash(key))
        self.assertEqual([call.args[1].split('/')[-1] for call in upstream.call_args_list], ['refresh', 'query'])

    def test_online_management_requires_its_own_key_and_excludes_session_import(self):
        with patch.dict('sys.modules', {'service': web}):
            from web.server import Handler

        handler = object.__new__(Handler)
        handler.path = '/api/manage/start'
        handler.headers = {'Authorization': 'Bearer fixture-query-key'}
        handler.server = SimpleNamespace(api_only=True, management_digest=web.key_hash('fixture-management-key'),
                                         service=self.service)
        handler.body = Mock(return_value={'phone': PHONE, 'password': 'fixture'})
        handler.send_json = Mock()
        with self.assertRaisesRegex(web.WebError, 'invalid_management_key'):
            handler.route('POST')
        handler.body.assert_not_called()
        self.browser.step.return_value = {'step': 'sms', 'canSend': True}
        handler.headers['Authorization'] = 'Bearer fixture-management-key'
        handler.route('POST')
        handler.send_json.assert_called_once_with(200, {'step': 'sms', 'canSend': True})
        handler.path = '/api/manage/import-session'
        with self.assertRaisesRegex(web.WebError, 'not_found'):
            handler.route('POST')

    def test_api_docs_are_available_on_web_and_api_ports(self):
        with patch.dict('sys.modules', {'service': web}):
            from web.server import Handler

        handler = object.__new__(Handler)
        handler.headers = {'Host': '127.0.0.1:8765'}
        handler.respond = Mock()
        for api_only in (False, True):
            handler.server = SimpleNamespace(api_only=api_only, operator_only=False,
                                             server_port=8765, management_digest=None)
            for path, content_type in (('/apidoc', 'text/html'), ('/apidoc.css', 'text/css'),
                                       ('/apidoc.js', 'text/javascript')):
                with self.subTest(api_only=api_only, path=path):
                    handler.path = path
                    handler.route('GET')
                    status, body, mime = handler.respond.call_args.args
                    self.assertEqual((status, mime), (200, content_type + '; charset=utf-8'))
                    self.assertTrue(body)
        handler.path = '/'
        with self.assertRaisesRegex(web.WebError, 'not_found'):
            handler.route('GET')
