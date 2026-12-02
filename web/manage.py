#!/usr/bin/env python3
"""Manage the deployed session through the pod's loopback listener."""
import argparse
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['status', 'import-session', 'rotate-key'])
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if args.action == 'import-session' and sys.stdin.isatty():
        parser.error('Pass the private session file through stdin without a TTY')
    data = None if args.action == 'status' else b'{}'
    if args.action == 'import-session':
        data = sys.stdin.buffer.read(8193)
        if not 0 < len(data) <= 8192:
            parser.error('Invalid private session file size')
    base = f'http://127.0.0.1:{args.port}'
    request = Request(base + '/api/manage/' + args.action, data=data,
                      headers={'Origin': base, 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=60) as response:
            result = json.load(response)
    except HTTPError as error:
        print(json.load(error).get('error', 'operator_request_failed'), file=sys.stderr)
        return 1
    except URLError:
        print('operator_listener_unavailable', file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
