"""Publish a human-readable TXT information board from GitHub Actions."""
import argparse
import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from dns_chat import Writer, request_json

MARKER = 'DNS-INFO v1 | '
KST = timezone(timedelta(hours=9))
PHRASES = [
    'Take one small step today.',
    'Make room for something new.',
    'A little progress still counts.',
    'Be kind in the ordinary moments.',
    'Stay curious about the world.',
    'Give your best idea a chance.',
    'Build something worth sharing.',
    'Slow down and notice the details.',
    'Learn one thing and pass it on.',
    'Start with what you have.',
    'Leave a little room for wonder.',
    'Good habits grow one day at a time.',
]


def condition(code):
    if code == 0:
        return 'Clear'
    if code in (1, 2, 3):
        return 'Partly cloudy' if code != 3 else 'Overcast'
    if code in (45, 48):
        return 'Fog'
    if code in (51, 53, 55, 56, 57):
        return 'Drizzle'
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return 'Rain'
    if code in (71, 73, 75, 77, 85, 86):
        return 'Snow'
    if code in (95, 96, 99):
        return 'Thunderstorm'
    return 'Unknown conditions'


def build_info(now=None):
    now = (now or datetime.now(KST)).astimezone(KST)
    fields = ['Date: ' + now.date().isoformat() + ' KST']
    try:
        weather = request_json('https://api.open-meteo.com/v1/forecast?' + urlencode({
            'latitude': 37.5665, 'longitude': 126.978,
            'current': 'temperature_2m,weather_code', 'timezone': 'Asia/Seoul',
        }))['current']
        temperature = float(weather['temperature_2m'])
        if not math.isfinite(temperature):
            raise ValueError('Invalid temperature')
        # Keep the observation time so delayed weather is never presented as live.
        fields.append(f"Seoul: {condition(weather['weather_code'])}, {temperature:.1f} C (as of {weather['time']} KST)")
    except (RuntimeError, ValueError, KeyError, TypeError):
        fields.append('Seoul weather: unavailable')
        print('Weather fetch failed; publishing unavailable.', file=sys.stderr)
    try:
        fx = request_json('https://api.frankfurter.dev/v2/rate/USD/KRW')
        rate = float(fx['rate'])
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError('Invalid exchange rate')
        fields.append(f"FX: 1 USD = {rate:.2f} KRW (reference date: {fx['date']})")
    except (RuntimeError, ValueError, KeyError, TypeError):
        fields.append('USD/KRW: unavailable')
        print('FX fetch failed; publishing unavailable.', file=sys.stderr)
    fields.append('Phrase: ' + PHRASES[now.date().toordinal() % len(PHRASES)])
    fields.append('Sources: Open-Meteo.com / Frankfurter.dev')
    return MARKER + ' | '.join(fields)


def txt_content(text):
    # ASCII-only content, quoted in <=200-byte DNS character strings.
    text.encode('ascii')
    return ' '.join(json.dumps(text[i:i+200]) for i in range(0, len(text), 200))


def unquote_txt(content):
    if not content.startswith('"'):
        return content
    decoder = json.JSONDecoder()
    pieces = []
    while content.strip():
        content = content.lstrip()
        piece, end = decoder.raw_decode(content)
        if not isinstance(piece, str):
            raise ValueError('Invalid TXT content')
        pieces.append(piece)
        content = content[end:]
    return ''.join(pieces)


def publish(text, zone_id, record_name, token):
    client = Writer({'zone_id': zone_id}, token)
    # Paginate: apex domains may have many unrelated verification records.
    page, managed = 1, []
    while True:
        records = client.api('?' + urlencode({'type': 'TXT', 'name': record_name, 'per_page': 100, 'page': page}))
        managed.extend(r for r in records if unquote_txt(r['content']).startswith(MARKER))
        if len(records) < 100:
            break
        page += 1
    if len(managed) > 1:
        raise ValueError('Multiple DNS-INFO records found; keep only one managed information record.')
    body = {'type': 'TXT', 'name': record_name, 'ttl': 60, 'content': txt_content(text)}
    if managed:
        client.api('/' + managed[0]['id'], 'PATCH', body)
    else:
        client.api('', 'POST', body)


def main():
    parser = argparse.ArgumentParser(description='Publish date, Seoul weather, FX and phrase to DNS TXT')
    parser.add_argument('--dry-run', action='store_true', help='Print only; do not modify DNS')
    args = parser.parse_args()
    credentials = {}
    if not args.dry_run:
        for key in ('CLOUDFLARE_API_TOKEN', 'CLOUDFLARE_ZONE_ID', 'INFO_RECORD_NAME'):
            value = os.environ.get(key, '').strip()
            if not value:
                raise ValueError(f'Missing environment variable: {key}')
            credentials[key] = value
    text = build_info()
    print(text)
    if not args.dry_run:
        publish(text, credentials['CLOUDFLARE_ZONE_ID'], credentials['INFO_RECORD_NAME'], credentials['CLOUDFLARE_API_TOKEN'])
        print('TXT information board updated.')


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, ValueError, OSError, KeyError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        raise SystemExit(1)
