"""Self-service Huawei account binding with per-attempt and per-account isolation."""
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import json
import logging
import re
import secrets
import threading
import time

from service import WebError, health, phone_number, private_copy, query_parameters, read_health
from store import digest

LOG = logging.getLogger('huawei-health')
LOGIN_TTL = 600
QUERY_TIMEOUT = 210
RESPONSE_BUDGET = 16 * 1024 * 1024


@contextmanager
def capacity(slots):
    if not slots.acquire(blocking=False):
        raise WebError(503, 'server_busy')
    try:
        yield
    finally:
        slots.release()


class SessionClient(health.Client):
    def __init__(self, session, save=None, allow=None):
        self.session = session
        self.persist = save
        self.allow = allow
        self.response_budget = RESPONSE_BUDGET

    def save(self):
        if self.persist:
            self.persist(self.session)

    def post(self, host, path, body):
        if self.allow:
            self.allow()
        return super().post(host, path, body)

    def read_response(self, response):
        value = response.read(self.response_budget + 1)
        self.response_budget -= len(value)
        if self.response_budget < 0:
            raise WebError(422, 'response_too_large')
        return json.loads(value.decode('utf-8'))


@dataclass
class Login:
    phone: str
    expires: float = field(default_factory=lambda: time.monotonic() + LOGIN_TTL)
    lock: object = field(default_factory=threading.Lock)
    browser: object = None
    completed: dict = None
    verified: dict = None
    sent: bool = False
    verifies: int = 0
    step: str = 'waiting'
    can_send: bool = False


class Accounts:
    def __init__(self, store, browser_factory, *, browsers=6, queries=12):
        self.store = store
        self.browser_factory = browser_factory
        self.max_browsers = browsers
        self.queries = threading.BoundedSemaphore(queries)
        self.attempts = {}
        self.attempt_lock = threading.Lock()

    def discard(self, challenge, attempt):
        if attempt.browser:
            attempt.browser.close()
            attempt.browser = None
        with self.attempt_lock:
            self.attempts.pop(challenge, None)

    def start(self, body, source):
        phone = phone_number(body.get('phone'))
        password = body.get('password')
        if not isinstance(password, str) or not 1 <= len(password) <= 1024:
            raise WebError(400, 'invalid_password')
        self.store.limit('login-source:' + source, 600, 60)
        challenge = secrets.token_urlsafe(32)
        challenge_hash = digest(challenge)
        attempt = Login(phone)
        with self.attempt_lock:
            pending = [entry.phone for entry in self.attempts.values() if entry.completed is None]
            if phone in pending:
                raise WebError(409, 'login_in_progress')
            if len(pending) >= self.max_browsers or len(self.attempts) >= self.max_browsers * 20:
                raise WebError(503, 'server_busy')
            self.attempts[challenge_hash] = attempt
        with attempt.lock:
            try:
                self.store.limit('login-phone:' + phone, 600, 3)
                attempt.browser = self.browser_factory()
                result = self.advance(attempt, 'start', phone=phone, password=password)
            except BaseException:
                self.discard(challenge_hash, attempt)
                raise
        return {**result, 'attemptToken': challenge}

    def action(self, key, action, body):
        challenge = digest(key)
        with self.attempt_lock:
            attempt = self.attempts.get(challenge)
        if attempt is None:
            raise WebError(404, 'no_login')
        if not attempt.lock.acquire(blocking=False):
            raise WebError(409, 'login_in_progress')
        try:
            with self.attempt_lock:
                if self.attempts.get(challenge) is not attempt:
                    raise WebError(404, 'no_login')
            if attempt.expires <= time.monotonic():
                self.discard(challenge, attempt)
                raise WebError(410, 'login_expired')
            if action == 'cancel':
                self.discard(challenge, attempt)
                return {'step': 'idle'}
            if attempt.completed is not None:
                return attempt.completed
            if attempt.verified is not None:
                return self.finish(attempt)
            fields = {}
            if action == 'send':
                if attempt.step != 'sms' or not attempt.can_send or attempt.sent:
                    raise WebError(409, 'sms_unavailable')
                attempt.sent = True
            if action == 'verify':
                if not attempt.sent or attempt.step != 'sms':
                    raise WebError(409, 'sms_unavailable')
                code = body.get('code')
                if not isinstance(code, str) or not re.fullmatch(r'[0-9]{6}', code):
                    raise WebError(400, 'invalid_code')
                if attempt.verifies >= 3:
                    self.discard(challenge, attempt)
                    raise WebError(429, 'verification_limit')
                attempt.verifies += 1
                fields['code'] = code
            try:
                return self.advance(attempt, action, **fields)
            except WebError as error:
                if error.code in {'browser_unavailable', 'browser_timeout', 'browser_closed', 'authorization_failed'}:
                    self.discard(challenge, attempt)
                raise
        finally:
            attempt.lock.release()

    def advance(self, attempt, action, **fields):
        value = attempt.browser.step(action, **fields)
        if value.get('error'):
            code = value['error']
            known = {'authorization_failed', 'browser_closed', 'browser_step_failed', 'sms_unavailable'}
            raise WebError(409, code if code in known else 'browser_step_failed')
        if 'session' in value:
            try:
                client = SessionClient(health.validated_session(value['session']))
                client.ready()
            except (health.HealthError, ValueError, TypeError):
                raise WebError(502, 'session_validation_failed') from None
            attempt.verified = client.session
            attempt.browser.close()
            attempt.browser = None
            return self.finish(attempt)
        step = value.get('step')
        if step not in {'waiting', 'sms', 'verification_required'}:
            raise WebError(502, 'browser_step_failed')
        attempt.step = step
        attempt.can_send = step == 'sms' and value.get('canSend') is True and not attempt.sent
        if step == 'sms':
            return {'step': step, 'canSend': attempt.can_send, 'smsRequested': attempt.sent,
                    'phone': attempt.phone[:3] + '******' + attempt.phone[-2:]}
        return {'step': step}

    def finish(self, attempt):
        key = 'hh_' + secrets.token_urlsafe(32)
        self.store.bind(attempt.phone, attempt.verified, key)
        attempt.verified = None
        attempt.expires = time.monotonic() + 60
        attempt.completed = {'step': 'connected', 'apiKey': key,
                             'account': {'phone': attempt.phone[:3] + '****' + attempt.phone[-4:]}}
        return attempt.completed

    def reap(self, *, closing=False):
        with self.attempt_lock:
            snapshot = list(self.attempts.items())
        for challenge, attempt in snapshot:
            if (closing or attempt.expires <= time.monotonic()) and attempt.lock.acquire(blocking=closing):
                try:
                    if closing or attempt.expires <= time.monotonic():
                        self.discard(challenge, attempt)
                finally:
                    attempt.lock.release()

    def client(self, row, lease, allow=None):
        phone = row['phone']
        session = self.store.decrypt(phone, row['session_ciphertext'])
        return SessionClient(session, lambda updated: self.store.save(phone, lease, updated), allow)

    def upstream_failure(self, phone, lease, error):
        temporary = str(error).startswith(('Network or JSON failure', 'HTTP 5', 'HTTP 429'))
        delay = (300 if str(error).startswith('HTTP 429') else 60) if temporary else None
        self.store.defer(phone, lease, delay)
        return 'upstream_unavailable' if temporary else 'reauth_required'

    def query(self, key, body, disconnected=None):
        phone, days, selected = query_parameters(body)
        with capacity(self.queries), self.store.lease(phone, key=key) as (row, token):
            if row['renewal'] == 'reauth_required':
                raise WebError(503, 'reauth_required')
            if row['renewal'] == 'retrying' and row['renew_at'] > row['now']:
                raise WebError(503, 'upstream_unavailable')
            self.store.limit('export:' + phone, 60, 4)
            deadline = time.monotonic() + QUERY_TIMEOUT

            def allow():
                if time.monotonic() >= deadline:
                    raise WebError(504, 'query_timeout')
                if disconnected and disconnected():
                    raise WebError(408, 'client_disconnected')

            try:
                result = read_health(self.client(row, token, allow), days=days, selected=selected)
            except health.HealthError as error:
                reason = self.upstream_failure(phone, token, error)
                raise WebError(503, reason) from None
            if result['manifest']['stoppedOnAuthOrRateLimit']:
                for issue in result['manifest']['issues']:
                    if issue['error'].startswith(('HTTP 401', 'HTTP 403', 'HTTP 429')):
                        self.upstream_failure(phone, token, issue['error'])
                        break
            return private_copy(result)

    def renew(self, phone):
        with self.store.lease(phone) as (row, token):
            if row['renew_at'] is None or row['renew_at'] > row['now']:
                return
            client = self.client(row, token)
            try:
                previous_expiry = int(client.session['accessTokenExpireTime'])
                if row['renewal'] == 'ready' or previous_expiry <= (row['now'] + 120) * 1000:
                    client.refresh()
                    if int(client.session['accessTokenExpireTime']) <= max(previous_expiry, (row['now'] + 120) * 1000):
                        raise health.HealthError('Refresh returned an unusable expiry')
                client.ready()
            except health.HealthError as error:
                self.upstream_failure(phone, token, error)
            except (ValueError, KeyError, TypeError):
                self.store.defer(phone, token, None)

    def renew_due(self, stop):
        def renew_one(phone):
            if stop.is_set():
                return
            try:
                self.renew(phone)
            except WebError as error:
                if error.code != 'account_busy':
                    LOG.warning('Account renewal: %s', error.code)

        prune_at = 0
        with ThreadPoolExecutor(max_workers=4, thread_name_prefix='renew') as workers:
            while not stop.is_set():
                try:
                    list(workers.map(renew_one, self.store.due()))
                    if time.monotonic() >= prune_at:
                        self.store.prune_limits()
                        prune_at = time.monotonic() + 60
                except WebError as error:
                    LOG.warning('Renewal storage: %s', error.code)
                stop.wait(2)
