import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skill' / 'scripts'))
import browser_local as b


class LocalBrowserTests(unittest.TestCase):
    def setUp(self):
        network = patch('socket.socket', side_effect=AssertionError('Offline only'))
        network.start()
        self.addCleanup(network.stop)

    def run_driver(self, arguments, commands, responses):
        process = MagicMock()
        process.__enter__.return_value = process
        process.stdout = io.StringIO('\n'.join(json.dumps(r) for r in responses) + '\n')
        process.wait.return_value = 0
        with patch.object(sys, 'argv', ['browser_local.py', *arguments]), \
             patch.object(sys.stdin, 'isatty', return_value=True), \
             patch.object(b.subprocess, 'Popen', return_value=process), \
             patch.object(b.getpass, 'getpass', side_effect=commands) as prompt, \
             patch.object(sys, 'stdout', new_callable=io.StringIO) as output:
            self.assertEqual(b.main(), 0)
            return output.getvalue(), process, prompt

    def test_dependency_check_does_not_start_login_or_prompt(self):
        output, process, prompt = self.run_driver(['--check'], [], [{'browserReady':True,'helperReady':True}])
        prompt.assert_not_called()
        process.stdin.write.assert_not_called()
        self.assertTrue(json.loads(output)['browserReady'])

    def test_session_is_imported_privately_and_browser_is_closed(self):
        session = dict(uid='test-owner', accessToken='FAKE_PRIVATE_ACCESS',
                       refreshToken='FAKE_PRIVATE_REFRESH', accessTokenExpireTime=9999999999999)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'private/session.json'
            output, process, _ = self.run_driver(['--session', str(path)],
                ['{"action":"import-session"}'], [{'browserReady':True}, session])
            self.assertEqual(json.loads(path.read_text())['uid'], 'test-owner')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            self.assertNotIn('FAKE_PRIVATE', output)
            self.assertNotIn('test-owner', output)
            self.assertTrue(json.loads(output.splitlines()[-1])['sessionSaved'])
            process.stdin.close.assert_called_once()

    def test_raw_session_cannot_be_printed_as_an_action(self):
        output, process, _ = self.run_driver(['--session', '/unused/session.json'],
            ['{"action":"session"}', '{"action":"close"}'], [{'browserReady':True}])
        self.assertTrue(json.loads(output.splitlines()[-1])['unsupportedAction'])
        process.stdin.write.assert_not_called()


if __name__ == '__main__':
    unittest.main()
