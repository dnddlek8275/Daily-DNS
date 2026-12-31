import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import publish_info as info


class InfoTests(unittest.TestCase):
    def test_kst_date_and_reference_date(self):
        with patch.object(info, 'request_json', side_effect=[
            {'current': {'temperature_2m': -2.3, 'weather_code': 71, 'time': '2027-01-01T09:00'}},
            {'rate': 1400.5, 'date': '2026-12-30'},
        ]):
            text = info.build_info(datetime(2026, 12, 31, 16, tzinfo=timezone.utc))
        self.assertIn('Date: 2027-01-01 KST', text)
        self.assertIn('Seoul: Snow, -2.3 C', text)
        self.assertIn('reference date: 2026-12-30', text)
        self.assertEqual(info.unquote_txt(info.txt_content(text)), text)

    def test_failed_sources_are_explicit(self):
        with patch.object(info, 'request_json', side_effect=RuntimeError('offline')):
            text = info.build_info()
        self.assertIn('Seoul weather: unavailable', text)
        self.assertIn('USD/KRW: unavailable', text)
        self.assertIn('Phrase:', text)

    def test_preserve_other_apex_txt(self):
        with patch.object(info.Writer, 'api', side_effect=[[
            {'id': 'spf', 'content': '"v=spf1 -all"'},
            {'id': 'info', 'content': info.txt_content(info.MARKER + 'old')},
        ], {}]) as api:
            info.publish(info.MARKER + 'new', 'zone', 'example.com', 'fake')
        self.assertEqual(api.call_args.args[0:2], ('/info', 'PATCH'))
        self.assertEqual(api.call_args.args[2]['ttl'], 60)

    def test_create_alongside_unrelated_txt(self):
        with patch.object(info.Writer, 'api', side_effect=[[
            {'id': 'spf', 'content': '"v=spf1 -all"'},
        ], {}]) as api:
            info.publish(info.MARKER + 'new', 'zone', 'example.com', 'fake')
        self.assertEqual(api.call_args.args[0:2], ('', 'POST'))


if __name__ == '__main__':
    unittest.main()
