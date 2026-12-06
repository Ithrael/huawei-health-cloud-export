"""Local account binding, renewal and read-only export for the web app."""
import hashlib
import hmac
import json
from functools import lru_cache
from pathlib import Path
import re
import secrets
import select
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skill' / 'scripts'))
import health
from dashboard_catalog import private_copy
from export import CORE, export

MARGIN = 120


class WebError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def phone_number(value):
    match = re.fullmatch(r'(?:\+?86)?(1[3-9][0-9]{9})', value.strip()) if isinstance(value, str) else None
    if not match:
        raise WebError(400, 'invalid_phone')
    return match[1]


def key_hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


@lru_cache(maxsize=1)
def query_types():
    definitions = json.loads((health.ROOT / 'references/type-mapping.json').read_text())['types']
    return {item['typeId'] for item in definitions} | CORE.keys()


def query_parameters(body):
    phone = phone_number(body.get('phone'))
    days = body.get('days', 30)
    if type(days) is not int or not 1 <= days <= 90:
        raise WebError(400, 'invalid_days')
    selected = body.get('types')
    if selected is not None and (not isinstance(selected, list) or not selected
                                 or any(type(i) is not int or i not in query_types() for i in selected)):
        raise WebError(400, 'invalid_types')
    return phone, days, set(selected) if selected else None


def read_health(client, *, days, selected):
    with tempfile.TemporaryDirectory(prefix='hh-query-') as temporary:
        output = Path(temporary)
        result = {'manifest': export(client, output, days=days, selected=selected)}
        for folder in ('datasets', 'activity', 'interfaces'):
            result[folder] = {p.name: json.loads(p.read_text()) for p in sorted((output / folder).glob('*.json'))}
        return result


class Browser:
    def __init__(self, module, channel, mode='login'):
        self.process = subprocess.Popen(
            ['node', str(Path(__file__).with_name('browser.cjs')), module, channel, mode],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding='utf-8',
        )
        try:
            if self.receive() != {'ready': True}:
                raise WebError(503, 'browser_unavailable')
        except Exception:
            self.close()
            raise

    def receive(self):
        if not select.select([self.process.stdout], [], [], 50)[0]:
            raise WebError(503, 'browser_timeout')
        line = self.process.stdout.readline()
        if not line:
            raise WebError(503, 'browser_unavailable')
        return json.loads(line)

    def step(self, action, **fields):
        try:
            self.process.stdin.write(json.dumps(dict(action=action, **fields)) + '\n')
            self.process.stdin.flush()
            return self.receive()
        except (OSError, ValueError):
            raise WebError(503, 'browser_unavailable') from None

    def close(self):
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        finally:
            self.process.stdout.close()


class Service:
    def __init__(self, directory, browser_factory):
        self.path = directory / 'session.json'
        self.browser_factory = browser_factory
        self.session_lock = threading.Lock()
        self.login_lock = threading.Lock()
        self.attempt = None
        self.renewal = 'ready'
        self.refresh_retry_at = 0

    def saved(self):
        return json.loads(self.path.read_text()) if self.path.exists() else None

    def status(self):
        value = self.saved()
        pending = self.attempt is not None
        if not value:
            return {'connected': False, 'loginInProgress': pending}
        expires = int(value['accessTokenExpireTime']) // 1000
        return {'connected': True, 'phone': value['phone'][:3] + '****' + value['phone'][-4:],
                'renewal': self.renewal, 'expiresAt': expires, 'refreshAt': expires - MARGIN,
                'loginInProgress': pending}

    def close_login(self):
        if self.attempt:
            _, browser, _ = self.attempt
            self.attempt = None
            browser.close()

    def login(self, action, body):
        with self.login_lock:
            if action == 'cancel':
                self.close_login()
                return {'step': 'idle'}
            if action == 'start':
                phone = phone_number(body.get('phone'))
                password = body.get('password')
                if not isinstance(password, str) or not 1 <= len(password) <= 1024:
                    raise WebError(400, 'invalid_password')
                saved = self.saved()
                if saved and saved['phone'] != phone:
                    raise WebError(409, 'account_mismatch')
                if self.attempt:
                    raise WebError(409, 'login_in_progress')
                browser = self.browser_factory()
                self.attempt = (phone, browser, time.monotonic() + 600)
                fields = {'phone': phone, 'password': password}
            elif self.attempt:
                phone, browser, deadline = self.attempt
                if time.monotonic() >= deadline:
                    self.close_login()
                    raise WebError(410, 'login_expired')
                fields = {}
                if action == 'verify':
                    code = body.get('code')
                    if not isinstance(code, str) or not re.fullmatch(r'[0-9]{6}', code):
                        raise WebError(400, 'invalid_code')
                    fields['code'] = code
            else:
                raise WebError(409, 'no_login')

            try:
                result = browser.step(action, **fields)
            except WebError:
                self.close_login()
                raise
            if result.get('error'):
                error = result['error']
                if error in {'authorization_failed', 'browser_closed'} or action == 'start':
                    self.close_login()
                raise WebError(409, error)
            if 'session' not in result:
                return result
            if not self.session_lock.acquire(blocking=False):
                return {'step': 'waiting'}
            try:
                key = self.finish_login(phone, result['session'])
            finally:
                self.session_lock.release()
                self.close_login()
            result = {'step': 'connected', 'account': self.status()}
            if key:
                result['apiKey'] = key
            return result

    def finish_login(self, phone, session, imported_digest=None):
        saved = self.saved()
        if saved and (saved['phone'] != phone or str(saved['uid']) != str(session.get('uid'))):
            raise WebError(409, 'account_mismatch')
        key = None if saved or imported_digest else secrets.token_urlsafe(32)
        digest = saved['apiKeyHash'] if saved else imported_digest or key_hash(key)
        with tempfile.TemporaryDirectory(dir=self.path.parent, prefix='.login-') as temporary:
            candidate = Path(temporary) / self.path.name
            health.import_session(candidate, session)
            client = health.Client(candidate)
            client.session.update(phone=phone, apiKeyHash=digest)
            client.ready()
            candidate.replace(self.path)
        self.renewal = 'ready'
        self.refresh_retry_at = 0
        return key

    def import_web_session(self, session):
        phone = phone_number(session.get('phone'))
        digest = session.get('apiKeyHash')
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise WebError(400, 'invalid_session')
        if not self.session_lock.acquire(blocking=False):
            raise WebError(503, 'query_in_progress')
        try:
            self.finish_login(phone, session, imported_digest=digest)
            return self.status()
        finally:
            self.session_lock.release()

    def rotate_key(self):
        if not self.session_lock.acquire(blocking=False):
            raise WebError(503, 'query_in_progress')
        try:
            saved = self.saved()
            if not saved:
                raise WebError(409, 'no_account')
            key = secrets.token_urlsafe(32)
            saved['apiKeyHash'] = key_hash(key)
            health.private_json(self.path, saved)
            return {'apiKey': key}
        finally:
            self.session_lock.release()

    def maintain(self, stop):
        while not stop.is_set():
            if self.login_lock.acquire(blocking=False):
                try:
                    if self.attempt and time.monotonic() >= self.attempt[2]:
                        self.close_login()
                finally:
                    self.login_lock.release()
            if self.session_lock.acquire(blocking=False):
                try:
                    self.refresh_due()
                finally:
                    self.session_lock.release()
            stop.wait(10)

    def refresh_due(self):
        if self.renewal == 'reauth_required' or time.time() < self.refresh_retry_at:
            return
        try:
            value = self.saved()
            if not value:
                return
            expires = int(value['accessTokenExpireTime'])
            if self.renewal == 'retrying' or expires <= (time.time() + MARGIN) * 1000:
                client = health.Client(self.path)
                if expires <= (time.time() + MARGIN) * 1000:
                    self.refresh_access(client, previous_expiry=expires)
                client.ready()
                self.renewal = 'ready'
        except health.HealthError as error:
            self.upstream_error(error)
        except (OSError, ValueError, KeyError, TypeError):
            self.renewal = 'reauth_required'

    def refresh_access(self, client, previous_expiry=0):
        client.refresh()
        updated = int(client.session['accessTokenExpireTime'])
        if updated <= max(previous_expiry, (time.time() + MARGIN) * 1000):
            raise health.HealthError('Refresh returned an unusable expiry')

    def refresh_now(self):
        if not self.session_lock.acquire(blocking=False):
            raise WebError(503, 'query_in_progress')
        try:
            if not self.path.exists():
                raise WebError(409, 'no_account')
            if self.renewal == 'reauth_required':
                raise WebError(503, 'reauth_required')
            if time.time() < self.refresh_retry_at:
                raise WebError(503, 'upstream_unavailable')
            try:
                client = health.Client(self.path)
                self.refresh_access(client)
                client.ready()
            except health.HealthError as error:
                self.upstream_error(error)
                code = 'reauth_required' if self.renewal == 'reauth_required' else 'upstream_unavailable'
                raise WebError(503, code) from None
            self.renewal = 'ready'
            self.refresh_retry_at = 0
            return self.status()
        finally:
            self.session_lock.release()

    def upstream_error(self, error):
        message = str(error)
        if message.startswith(('Network or JSON failure', 'HTTP 5', 'HTTP 429')):
            self.renewal = 'retrying'
            self.refresh_retry_at = time.time() + (300 if message.startswith('HTTP 429') else 60)
        else:
            self.renewal = 'reauth_required'

    def query(self, key, body):
        saved = self.saved()
        if not saved or not hmac.compare_digest(saved['apiKeyHash'], key_hash(key)):
            raise WebError(401, 'invalid_api_key')
        phone, days, selected = query_parameters(body)
        if not self.session_lock.acquire(blocking=False):
            raise WebError(503, 'query_in_progress')
        try:
            # Recheck after taking the lock so a just-rotated key cannot start a query.
            saved = self.saved()
            if not hmac.compare_digest(saved['apiKeyHash'], key_hash(key)):
                raise WebError(401, 'invalid_api_key')
            if saved['phone'] != phone:
                raise WebError(404, 'account_not_found')
            if self.renewal == 'reauth_required':
                raise WebError(503, 'reauth_required')
            if self.renewal == 'retrying' and time.time() < self.refresh_retry_at:
                raise WebError(503, 'upstream_unavailable')
            try:
                result = read_health(health.Client(self.path), days=days, selected=selected)
            except health.HealthError as error:
                self.upstream_error(error)
                raise WebError(503, 'upstream_unavailable') from None
            manifest = result['manifest']
            if manifest['stoppedOnAuthOrRateLimit']:
                for issue in manifest['issues']:
                    if issue['error'].startswith(('HTTP 401', 'HTTP 403', 'HTTP 429')):
                        self.upstream_error(issue['error'])
                        break
            elif self.renewal == 'retrying':
                self.renewal = 'ready'
            return private_copy(result)
        finally:
            self.session_lock.release()
