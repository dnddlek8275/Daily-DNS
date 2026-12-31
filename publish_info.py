"""Publish a human-readable TXT information board from GitHub Actions."""
import argparse
import json
import math
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from dns_chat import Writer, request_json

MARKER = 'DNS-INFO v1 | '
RECORD_COMMENT = 'Daily-DNS information board v2'
KST = timezone(timedelta(hours=9))
LOCATIONS = [('Seoul', 37.5665, 126.9780), ('Yeosu', 34.7604, 127.6622), ('Jindo', 34.4869, 126.2635)]
TODOS = [
    "Let's go TFT, today!!!",
    'Play one game, then touch some grass.',
    'Try a new TFT comp today.',
    'Save your gold and trust the reroll.',
    'Go for top four and enjoy the game.',
    'Drink water before your next queue.',
    'Take a short walk without your phone.',
    'Stretch your shoulders and rest your eyes.',
    'Make yourself a proper meal.',
    'Get to bed a little earlier tonight.',
    'Send a friend a random hello.',
    'Tell someone you appreciate them.',
    'Call someone you have been missing.',
    'Share a good joke with a friend.',
    'Listen to an album from start to finish.',
    'Watch a movie you keep putting off.',
    'Find a new song for your playlist.',
    'Read ten pages of something interesting.',
    'Write down one idea before it disappears.',
    'Learn one new terminal command.',
    'Ship one tiny improvement to your project.',
    'Fix that small bug you keep ignoring.',
    'Back up something you care about.',
    'Clean up your desktop for five minutes.',
    'Finish one task before opening another tab.',
    'Take a photo of something ordinary.',
    'Step outside and look at the sky.',
    'Try a different route on your next walk.',
    'Make a little time to do absolutely nothing.',
    'Celebrate one small win today.',
    'Be patient with yourself today.',
    'Leave tomorrow one less thing to worry about.',
]


def condition(code):
    if code == 0:
        return 'Clear'
    if code in (1, 2, 3):
        return 'Cloudy'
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
    return 'Unknown'


def build_info(now=None):
    now = (now or datetime.now(KST)).astimezone(KST)
    fields = [now.date().isoformat()]
    cities = []
    for city, latitude, longitude in LOCATIONS:
        try:
            weather = request_json('https://api.open-meteo.com/v1/forecast?' + urlencode({
                'latitude': latitude, 'longitude': longitude,
                'current': 'temperature_2m,weather_code', 'timezone': 'Asia/Seoul',
            }))['current']
            temperature = float(weather['temperature_2m'])
            if not math.isfinite(temperature):
                raise ValueError('Invalid temperature')
            cities.append(f"{city} {condition(weather['weather_code'])} {round(temperature)}C")
            print(f"{city} weather as of {weather['time']} KST (Open-Meteo)", file=sys.stderr)
        except (RuntimeError, ValueError, KeyError, TypeError):
            cities.append(f'{city} N/A')
            print(f'{city} weather fetch failed.', file=sys.stderr)
    fields.append(' / '.join(cities))
    try:
        fx = request_json('https://api.frankfurter.dev/v2/rate/USD/KRW')
        rate = float(fx['rate'])
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError('Invalid exchange rate')
        reference_date = str(fx['date'])
        suffix = f' (as of {reference_date})' if reference_date != now.date().isoformat() else ''
        fields.append(f'1USD={rate:.0f}KRW' + suffix)
        print(f'USD/KRW reference date: {reference_date} (Frankfurter)', file=sys.stderr)
    except (RuntimeError, ValueError, KeyError, TypeError):
        fields.append('1USD=N/A')
        print('FX fetch failed; publishing unavailable.', file=sys.stderr)
    fields.append('TODO: ' + random.choice(TODOS))
    return ' | '.join(fields)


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
        managed.extend(r for r in records if r.get('comment') == RECORD_COMMENT
                       or unquote_txt(r['content']).startswith(MARKER))
        if len(records) < 100:
            break
        page += 1
    if len(managed) > 1:
        raise ValueError('Multiple DNS-INFO records found; keep only one managed information record.')
    body = {'type': 'TXT', 'name': record_name, 'ttl': 60, 'content': txt_content(text),
            'comment': RECORD_COMMENT}
    if managed:
        client.api('/' + managed[0]['id'], 'PATCH', body)
    else:
        client.api('', 'POST', body)


def main():
    parser = argparse.ArgumentParser(description='Publish date, three-city weather, FX and random TODO to DNS TXT')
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
