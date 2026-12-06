#!/usr/bin/env python3
"""Run the local Huawei Health web application."""
import argparse
from contextlib import ExitStack
import fcntl
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import signal
import threading
from urllib.parse import urlsplit

from service import Browser, Service, WebError, health, key_hash

STATIC = Path(__file__).with_name('static')
ASSETS = {
    '/': ('index.html', 'text/html'),
    '/app.css': ('app.css', 'text/css'),
    '/app.js': ('app.js', 'text/javascript'),
}
DOC_ASSETS = {
    '/apidoc': ('apidoc.html', 'text/html'),
    '/apidoc.css': ('apidoc.css', 'text/css'),
    '/apidoc.js': ('apidoc.js', 'text/javascript'),
}
LOGIN_ACTIONS = {'start', 'status', 'send', 'verify', 'cancel'}
MANAGEMENT_ACTIONS = LOGIN_ACTIONS | {'refresh', 'rotate-key'}


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *_):
        pass

    def respond(self, status, data, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, result):
        self.respond(status, json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode(),
                     'application/json; charset=utf-8')

    def body(self):
        if self.headers.get_content_type() != 'application/json':
            raise WebError(415, 'json_required')
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            raise WebError(400, 'invalid_length') from None
        if not 0 < size <= 8192:
            raise WebError(400, 'invalid_length')
        self.connection.settimeout(10)
        try:
            value = json.loads(self.rfile.read(size))
        except (ValueError, TimeoutError):
            raise WebError(400, 'invalid_json') from None
        if not isinstance(value, dict):
            raise WebError(400, 'invalid_json')
        return value

    def route(self, method):
        path = urlsplit(self.path).path
        if not self.server.api_only:
            host = f'127.0.0.1:{self.server.server_port}'
            if self.headers.get('Host') != host:
                raise WebError(403, 'invalid_host')
        if method == 'GET' and not self.server.operator_only:
            asset = DOC_ASSETS.get(path)
            if not self.server.api_only and not asset:
                asset = ASSETS.get(path)
            if asset:
                name, content_type = asset
                self.respond(200, (STATIC / name).read_bytes(), content_type + '; charset=utf-8')
                return
        if self.server.api_only:
            if method == 'GET' and path == '/healthz':
                self.send_json(200, {'status': 'ok'})
                return
            if method == 'POST' and path == '/api/v1/health':
                self.query()
                return
            action = path.removeprefix('/api/manage/')
            if (self.server.management_digest and path.startswith('/api/manage/')
                    and ((method == 'GET' and action == 'status')
                         or (method == 'POST' and action in MANAGEMENT_ACTIONS))):
                key = self.bearer('invalid_management_key')
                if not hmac.compare_digest(self.server.management_digest, key_hash(key)):
                    raise WebError(401, 'invalid_management_key')
                if method == 'GET':
                    self.send_json(200, self.server.service.status())
                else:
                    self.manage(action, self.body())
                return
            raise WebError(404, 'not_found')
        service = self.server.service
        if method == 'GET' and path == '/api/manage/status':
            self.send_json(200, service.status())
            return
        if method == 'POST' and path == '/api/v1/health' and not self.server.operator_only:
            self.query()
            return
        if method == 'POST' and path.startswith('/api/manage/'):
            if self.headers.get('Origin') != f'http://{host}':
                raise WebError(403, 'invalid_origin')
            action = path.removeprefix('/api/manage/')
            if action in LOGIN_ACTIONS | {'refresh'} and not self.server.operator_only:
                self.manage(action, self.body())
                return
            if action == 'import-session' and self.server.operator_only:
                self.send_json(200, service.import_web_session(self.body()))
                return
            if action == 'rotate-key':
                self.manage(action, self.body())
                return
        raise WebError(404, 'not_found')

    def bearer(self, error):
        scheme, _, key = self.headers.get('Authorization', '').partition(' ')
        if scheme.lower() != 'bearer' or not key or len(key) > 128:
            raise WebError(401, error)
        return key

    def query(self):
        key = self.bearer('invalid_api_key')
        self.send_json(200, self.server.service.query(key, self.body()))

    def manage(self, action, body):
        service = self.server.service
        if action == 'refresh':
            result = service.refresh_now()
        elif action == 'rotate-key':
            result = service.rotate_key()
        else:
            result = service.login(action, body)
        self.send_json(200, result)

    def dispatch(self, method):
        try:
            self.route(method)
        except WebError as error:
            self.send_json(error.status, {'error': error.code})
        except health.HealthError:
            self.send_json(502, {'error': 'session_validation_failed'})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            raise
        except (OSError, ValueError, KeyError, TypeError):
            self.send_json(500, {'error': 'local_service_error'})

    def do_GET(self):
        self.handle_disconnect('GET')

    def do_POST(self):
        self.handle_disconnect('POST')

    def handle_disconnect(self, method):
        try:
            self.dispatch(method)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass


class Server(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, port, service, *, api_only=False, operator_only=False, management_digest=None):
        super().__init__(('0.0.0.0' if api_only else '127.0.0.1', port), Handler)
        self.service = service
        self.api_only = api_only
        self.operator_only = operator_only
        self.management_digest = management_digest


def stop_on_signal(*_):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--api-port', type=int, help='Serve the API on this port and restrict the loopback listener to operator commands')
    parser.add_argument('--management-key-file', type=Path, help='Enable remote login and renewal using a separate bearer key')
    parser.add_argument('--state-dir', type=Path, default=Path.home() / '.huawei-health-web')
    parser.add_argument('--playwright-module', default='playwright')
    parser.add_argument('--browser-channel', default='')
    parser.add_argument('--check-browser', action='store_true')
    args = parser.parse_args()
    if args.check_browser:
        Browser(args.playwright_module, args.browser_channel, 'check').close()
        print('Playwright 浏览器和登录 helper 已加载。')
        return
    management_digest = None
    if args.management_key_file:
        key = args.management_key_file.read_text().strip()
        if args.api_port is None or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', key):
            parser.error('Management key must be 32–128 URL-safe characters and requires --api-port')
        management_digest = key_hash(key)
        del key
    directory = args.state_dir.expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    directory.chmod(0o700)
    lock_path = directory / 'server.lock'
    with lock_path.open('a') as lock:
        lock_path.chmod(0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('该状态目录已有 Web 服务运行。') from None
        mode = 'headless' if management_digest else 'login'
        service = Service(directory, lambda: Browser(args.playwright_module, args.browser_channel, mode))
        with ExitStack() as stack:
            server = stack.enter_context(Server(args.port, service, operator_only=args.api_port is not None))
            if args.api_port is not None:
                public = stack.enter_context(Server(args.api_port, service, api_only=True,
                                                    management_digest=management_digest))
                threading.Thread(target=public.serve_forever, daemon=True).start()
                stack.callback(public.shutdown)
            stop = threading.Event()
            renewal = threading.Thread(target=service.maintain, args=(stop,), daemon=True)
            renewal.start()
            signal.signal(signal.SIGTERM, stop_on_signal)
            if args.api_port is not None:
                print(f'华为运动健康 API  0.0.0.0:{public.server_port}', flush=True)
            else:
                print(f'华为运动健康 Web  http://127.0.0.1:{server.server_port}', flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                stop.set()
                renewal.join()
                with service.login_lock:
                    service.close_login()


if __name__ == '__main__':
    try:
        main()
    except (WebError, OSError):
        raise SystemExit('服务未能启动，请检查端口、状态目录及 Node.js / Playwright。') from None
