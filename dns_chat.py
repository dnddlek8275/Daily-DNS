"""TXT chat: standard library only. Credentials stay in the local process."""
import argparse
import base64
import getpass
import json
import os
from pathlib import Path
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PREFIX = 'dnschat1:'


def pack(messages):
    raw = json.dumps(messages, ensure_ascii=False, separators=(',', ':')).encode()
    value = PREFIX + base64.b64encode(raw).decode()
    if len(value) > 1800:
        raise ValueError('메시지 묶음이 너무 큽니다. 짧게 보내주세요.')
    return ' '.join('"' + value[i:i+200] + '"' for i in range(0, len(value), 200))


def unpack(value):
    if value.startswith('"'):
        value = ''.join(re.findall(r'"([^"\\]*)"', value))
    if not value.startswith(PREFIX):
        return []
    result = json.loads(base64.b64decode(value[len(PREFIX):], validate=True))
    if not isinstance(result, list) or any(
        not isinstance(m, dict) or not all(isinstance(m.get(k), str) for k in ('id', 'time', 'text'))
        for m in result
    ):
        raise ValueError('올바르지 않은 대화 데이터')
    return result


def request_json(url, method='GET', body=None, token=None):
    headers = {'Accept': 'application/json', 'User-Agent': 'DNS-Chat/0.1'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    try:
        with urlopen(Request(url, data=data, headers=headers, method=method), timeout=15) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f'HTTP {exc.code}: 권한·설정·요청 제한을 확인하세요.') from None
    except (URLError, TimeoutError) as exc:
        raise RuntimeError('네트워크 요청 실패. 연결 상태를 확인하세요.') from exc


def read_dns(name):
    result = request_json('https://dns.google/resolve?' + urlencode({'name': name, 'type': 'TXT'}))
    if result.get('Status') == 3:
        return []
    if result.get('Status') != 0 or result.get('TC'):
        raise RuntimeError('DNS 조회 실패 또는 응답 잘림')
    messages = []
    for answer in result.get('Answer', []):
        if answer.get('type') == 16:
            messages.extend(unpack(answer['data']))
    return messages


class Writer:
    def __init__(self, config, token):
        self.config, self.token = config, token
        self.base = 'https://api.cloudflare.com/client/v4/zones/' + config['zone_id'] + '/dns_records'
        self.last_send = 0

    def api(self, suffix='', method='GET', body=None):
        result = request_json(self.base + suffix, method, body, self.token)
        if not result.get('success'):
            raise RuntimeError('Cloudflare API 실패. 토큰 권한과 Zone ID를 확인하세요.')
        return result['result']

    def send(self, text):
        text = text.strip()
        if not text or len(text.encode()) > 600:
            raise ValueError('메시지는 1~600 UTF-8 바이트로 입력하세요.')
        if time.monotonic() - self.last_send < self.config['ttl']:
            raise ValueError('마지막 전송 후 TTL만큼 기다려주세요.')
        records = self.api('?' + urlencode({'type': 'TXT', 'name': self.config['own_record']}))
        if len(records) > 1:
            raise ValueError('내 이름에 TXT가 여러 개 있습니다. 전용 레코드 이름을 사용하세요.')
        history = unpack(records[0]['content']) if records else []
        if records and not history:
            # Never overwrite an unrelated verification/SPF TXT record.
            content = records[0]['content'].strip('"')
            if not content.startswith(PREFIX):
                raise ValueError('기존 TXT가 대화용이 아니어서 수정을 중단했습니다.')
        history.append({'id': uuid.uuid4().hex, 'time': datetime.now(timezone.utc).isoformat(), 'text': text})
        history = history[-5:]
        while True:
            try:
                content = pack(history)
                break
            except ValueError:
                if len(history) == 1:
                    raise
                history.pop(0)
        body = {'type': 'TXT', 'name': self.config['own_record'], 'ttl': self.config['ttl'], 'content': content}
        if records:
            self.api('/' + records[0]['id'], 'PATCH', body)
        else:
            self.api('', 'POST', body)
        self.last_send = time.monotonic()


def watch(config, stop):
    seen = set()
    while not stop.is_set():
        try:
            for message in read_dns(config['peer_record']):
                if message['id'] not in seen:
                    print(f"\n[{message['time']}] 친구: {message['text']}", flush=True)
                    seen.add(message['id'])
        except (RuntimeError, ValueError) as exc:
            print(f'\n조회 오류: {exc}', flush=True)
        stop.wait(config['poll_seconds'])


HTML = '''<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DNS TXT 대화</title><style>body{background:#101722;color:#e4ebf5;font:16px system-ui;max-width:800px;margin:50px auto;padding:20px}article{padding:18px;background:#1d2939;border-radius:12px;margin:12px 0;white-space:pre-wrap}small{color:#a8bbd2}h1{color:#8bcaff}</style>
<h1>DNS TXT 대화</h1><p>공개 DNS로 읽는 대화 · 전송은 터미널에서</p><p id="status">조회 중…</p><main id="messages"></main>
<script>async function refresh(){try{let r=await fetch('/messages');let d=await r.json();if(!r.ok)throw Error(d.error);let root=document.getElementById('messages');root.replaceChildren();for(let m of d){let a=document.createElement('article');a.textContent=m.who+' · '+m.time+'\\n'+m.text;root.append(a)}document.getElementById('status').textContent='최근 조회: '+new Date().toLocaleTimeString()}catch(e){document.getElementById('status').textContent='조회 실패: '+e.message}}refresh();setInterval(refresh,15000)</script></html>'''


def serve(config, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status = 200
            if self.path == '/':
                data, kind = HTML.encode(), 'text/html; charset=utf-8'
            elif self.path == '/messages':
                try:
                    messages = []
                    for key, who in [('own_record', '나'), ('peer_record', '친구')]:
                        messages.extend(dict(m, who=who) for m in read_dns(config[key]))
                    data = json.dumps(sorted(messages, key=lambda m: m['time']), ensure_ascii=False).encode()
                except (RuntimeError, ValueError) as exc:
                    status, data = 502, json.dumps({'error': str(exc)}, ensure_ascii=False).encode()
                kind = 'application/json; charset=utf-8'
            else:
                status, data, kind = 404, b'Not found', 'text/plain'
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    print(f'읽기 전용 화면: http://127.0.0.1:{port} (종료: Ctrl+C)')
    ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()


def main():
    parser = argparse.ArgumentParser(description='Cloudflare TXT 대화')
    parser.add_argument('command', choices=['chat', 'read', 'web'])
    parser.add_argument('--config', default='config.json')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
    config.setdefault('ttl', 60)
    config.setdefault('poll_seconds', 15)
    if not 60 <= config['ttl'] <= 86400 or config['poll_seconds'] < 5:
        raise ValueError('TTL은 60~86400초, 조회 주기는 5초 이상이어야 합니다.')
    if config['own_record'].lower().rstrip('.') == config['peer_record'].lower().rstrip('.'):
        raise ValueError('내 레코드와 상대 레코드는 달라야 합니다.')
    if args.command == 'web':
        serve(config, args.port)
    elif args.command == 'read':
        print(json.dumps(read_dns(config['peer_record']), ensure_ascii=False, indent=2))
    else:
        token = os.environ.get('CLOUDFLARE_API_TOKEN') or getpass.getpass('Cloudflare API 토큰 (화면에 표시 안 됨): ')
        writer = Writer(config, token)
        stop = threading.Event()
        threading.Thread(target=watch, args=(config, stop), daemon=True).start()
        print('공개 TXT 대화입니다. 메시지를 입력하세요. /quit 종료')
        try:
            while True:
                text = input('> ')
                if text == '/quit':
                    break
                try:
                    writer.send(text)
                    print('저장 완료. 상대 DNS 캐시 갱신 후 보입니다.')
                except (RuntimeError, ValueError) as exc:
                    print(f'전송 실패: {exc}')
        finally:
            stop.set()


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, ValueError, OSError, KeyError) as exc:
        print(f'오류: {exc}')
        raise SystemExit(1)
    except (KeyboardInterrupt, EOFError):
        print('\n종료했습니다.')
