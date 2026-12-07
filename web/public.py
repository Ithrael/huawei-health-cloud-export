#!/usr/bin/env python3
"""Serve the multi-user Huawei Health site with MySQL and bounded HTTP workers."""
import argparse
from http import HTTPStatus
import json
import logging
import os
from pathlib import Path
import re
import signal
import threading

from accounts import Accounts
from service import Browser, WebError
from store import production_store

LOG = logging.getLogger('huawei-health')
STATIC = Path(__file__).with_name('static')
ASSETS = {'/': ('public.html', 'text/html'), '/public.js': ('public.js', 'text/javascript'),
          '/public.css': ('public.css', 'text/css'),
          '/app.css': ('app.css', 'text/css')}
AUTH_ACTIONS = {'start', 'status', 'send', 'verify', 'cancel'}
MAX_BODY = 8192
MAX_RESPONSE = 24 * 1024 * 1024


def bearer(env, *, login=False):
    prefix = '' if login else 'hh_'
    value = env.get('HTTP_AUTHORIZATION', '')
    match = re.fullmatch(rf'(?i:bearer) ({prefix}[A-Za-z0-9_-]{{43}})', value)
    if not match:
        raise WebError(401, 'invalid_attempt_token' if login else 'invalid_api_key')
    return match[1]


def body(env):
    if env.get('CONTENT_TYPE', '').split(';', 1)[0].strip().lower() != 'application/json':
        raise WebError(415, 'json_required')
    try:
        size = int(env.get('CONTENT_LENGTH', ''))
        if not 0 < size <= MAX_BODY:
            raise ValueError
        value = json.loads(env['wsgi.input'].read(size).decode('utf-8'))
    except (ValueError, RecursionError):
        raise WebError(400, 'invalid_json') from None
    if not isinstance(value, dict):
        raise WebError(400, 'invalid_json')
    return value


class Application:
    def __init__(self, accounts, profile='all'):
        self.accounts = accounts
        self.profile = profile

    def route(self, env):
        path, method = env['PATH_INFO'], env['REQUEST_METHOD']
        if method == 'GET' and path == '/healthz':
            return {'status': 'ok'}
        if method == 'GET' and path == '/readyz':
            self.accounts.store.check()
            return {'status': 'ready'}
        if env['wsgi.url_scheme'] != 'https' and env.get('REMOTE_ADDR') not in {'127.0.0.1', '::1'}:
            raise WebError(403, 'https_required')
        if method == 'GET' and path in ASSETS and self.profile != 'query':
            filename, mime = ASSETS[path]
            return (STATIC / filename).read_bytes(), mime
        if method == 'POST' and path == '/api/v1/health' and self.profile != 'login':
            return self.accounts.query(bearer(env), body(env), env.get('waitress.client_disconnected'))
        if method == 'POST' and path.startswith('/api/auth/') and self.profile != 'query':
            action = path.removeprefix('/api/auth/')
            if action == 'start':
                return self.accounts.start(body(env), env.get('REMOTE_ADDR') or 'unknown')
            if action in AUTH_ACTIONS:
                return self.accounts.action(bearer(env, login=True), action, body(env))
        raise WebError(404, 'not_found')

    def __call__(self, env, start_response):
        status, content_type = 200, 'application/json'
        try:
            result = self.route(env)
            if isinstance(result, tuple):
                payload, content_type = result
            else:
                payload = json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()
                if len(payload) > MAX_RESPONSE:
                    raise WebError(422, 'response_too_large')
        except WebError as error:
            status = error.status
            payload = json.dumps({'error': error.code}).encode()
        except Exception:
            LOG.error('Request failed unexpectedly')
            status = 500
            payload = b'{"error":"internal_error"}'
        headers = [('Content-Type', content_type + '; charset=utf-8'), ('Content-Length', str(len(payload))),
                   ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'),
                   ('Referrer-Policy', 'no-referrer'),
                   ('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")]
        if status in (429, 503):
            headers.append(('Retry-After', '60' if status == 429 else '5'))
        start_response(f'{status} {HTTPStatus(status).phrase}', headers)
        return [payload]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bind', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--profile', choices=('all', 'login', 'query'), default='all')
    parser.add_argument('--browsers', type=int, default=6)
    parser.add_argument('--queries', type=int, default=12)
    parser.add_argument('--browser-channel', default='')
    parser.add_argument('--trusted-proxy', default=os.environ.get('HH_TRUSTED_PROXY'))
    parser.add_argument('--trusted-proxy-count', type=int, default=os.environ.get('HH_TRUSTED_PROXY_COUNT', '1'))
    parser.add_argument('--no-renewal', action='store_true')
    parser.add_argument('--migrate', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.browsers <= 32 or not 1 <= args.queries <= 64:
        parser.error('browsers must be 1–32 and queries must be 1–64')
    if args.trusted_proxy_count < 1:
        parser.error('trusted-proxy-count must be at least 1')
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(name)s %(message)s')
    try:
        store = production_store()
        if args.migrate:
            store.migrate()
        store.check()
    except (KeyError, ValueError, OSError, WebError):
        raise SystemExit('MySQL setup failed. Check HH_DB settings, TLS, access grants and migration.') from None
    if args.migrate:
        return

    from waitress import create_server

    accounts = Accounts(store, lambda: Browser('playwright', args.browser_channel, 'headless'),
                        browsers=args.browsers, queries=args.queries)
    proxy = {}
    if args.trusted_proxy:
        proxy.update(trusted_proxy=args.trusted_proxy, trusted_proxy_count=args.trusted_proxy_count,
                     trusted_proxy_headers={'x-forwarded-for', 'x-forwarded-proto'})
    server = create_server(Application(accounts, args.profile), host=args.bind, port=args.port,
                           threads=args.queries + args.browsers + 8, connection_limit=256, backlog=128,
                           channel_timeout=265, max_request_body_size=MAX_BODY, max_request_header_size=8192,
                           channel_request_lookahead=1, expose_tracebacks=False, **proxy)
    stop = threading.Event()

    def reap():
        while not stop.wait(3):
            accounts.reap()

    workers = []
    if args.profile != 'query':
        workers.append(threading.Thread(target=reap, daemon=True))
    if not args.no_renewal and args.profile != 'login':
        workers.append(threading.Thread(target=accounts.renew_due, args=(stop,), daemon=True))
    for worker in workers:
        worker.start()

    def terminate(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, terminate)
    LOG.info('Multi-user service listening on port %s (%s)', args.port, args.profile)
    try:
        server.run()
    finally:
        stop.set()
        server.close()
        if args.profile != 'query':
            accounts.reap(closing=True)


if __name__ == '__main__':
    main()
