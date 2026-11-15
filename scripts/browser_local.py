#!/usr/bin/env python3
"""Persistent local Playwright fallback; all commands use hidden terminal input."""
import argparse
import getpass
import json
from pathlib import Path
import subprocess
import sys
import warnings

from health import HealthError, import_session

DRIVER = r"""
const fs = require('node:fs');
const readline = require('node:readline');
(async () => {
  const {chromium} = require(process.argv[2]);
  const browser = await chromium.launch({headless: process.argv[3] !== 'headed',channel:process.argv[5] || undefined});
  try {
    const context = await browser.newContext();
    const page = await context.newPage();
    const helper = new Function('return (' + fs.readFileSync(process.argv[1], 'utf8') + ')')();
    await page.evaluate(() => { window.__healthCheck = true; });
    if (!await page.evaluate(() => window.__healthCheck)) throw Error();
    process.stdout.write(JSON.stringify({browserReady:true,helperReady:true}) + '\n');
    if (process.argv[4] === 'check') return;
    for await (const line of readline.createInterface({input:process.stdin,terminal:false})) {
      try {
        const input = JSON.parse(line);
        if (input.action === 'close') break;
        let result;
        if (input.action === 'click') {
          if (new URL(page.url()).origin !== 'https://id1.cloud.huawei.com') throw Error();
          await page.getByText(input.text, {exact:true}).click();
          result = {clicked:true};
        } else {
          page.__huaweiHealthInput = input;
          result = await helper(page);
        }
        process.stdout.write(JSON.stringify(result) + '\n');
      } catch { process.stdout.write(JSON.stringify({browserStepFailed:true}) + '\n'); }
    }
  } finally { await browser.close(); }
})().catch(() => { process.exitCode = 1; });
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--playwright-module', default='playwright', help='Module name or absolute module directory')
    parser.add_argument('--node', default='node', help='Node.js executable')
    parser.add_argument('--channel', default='', help='Optional installed browser channel, e.g. chrome')
    parser.add_argument('--session', type=Path, help='New private cache path; required unless --check')
    parser.add_argument('--headed', action='store_true', help='Show the isolated browser for manual verification')
    parser.add_argument('--check', action='store_true', help='Check browser and helper offline, then exit')
    args = parser.parse_args()
    if not args.check and (not args.session or not sys.stdin.isatty()):
        parser.error('Login needs --session and a terminal with hidden stdin')
    warnings.simplefilter('error', getpass.GetPassWarning)
    command = [args.node, '-e', DRIVER, str(Path(__file__).with_name('browser_step.js')),
               args.playwright_module, 'headed' if args.headed else 'headless', 'check' if args.check else 'login', args.channel]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True) as process:
        def receive():
            line = process.stdout.readline()
            if not line:
                raise HealthError('Local browser unavailable; check Node, Playwright and Chromium')
            return json.loads(line)

        def send(value):
            process.stdin.write(json.dumps(value) + '\n')
            process.stdin.flush()
            return receive()

        try:
            print(json.dumps(receive()), flush=True)
            if args.check:
                return process.wait(timeout=10)
            while True:
                value = json.loads(getpass.getpass('BROWSER_JSON> '))
                if not isinstance(value, dict):
                    raise ValueError('Expected a command object')
                action = value.get('action')
                if action == 'close':
                    return 0
                if action == 'import-session':
                    session = send({'action':'session'})
                    import_session(args.session, session)
                    session.clear()
                    print(json.dumps({'sessionSaved':True}), flush=True)
                    return 0
                if action not in {'start','credentials','verify','status','exchange','click'}:
                    print(json.dumps({'unsupportedAction':True}), flush=True)
                    continue
                result = send(value)
                value.clear()
                print(json.dumps(result, ensure_ascii=False), flush=True)
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (HealthError, OSError, ValueError, TypeError, EOFError, KeyboardInterrupt,
            getpass.GetPassWarning, subprocess.TimeoutExpired):
        print('本地浏览器步骤未完成，请检查依赖、页面状态与输入；未输出私密内容。', file=sys.stderr)
        raise SystemExit(1)
