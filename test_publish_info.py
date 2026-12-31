import unittest
from datetime import datetime, timezone
from unittest.mock import patch
import publish_info as info

def responses(date='2027-01-01'):
    return [
        {'current': {'temperature_2m': -2, 'weather_code': 0, 'time': '2027-01-01T09:00'}},
        {'current': {'temperature_2m': 4, 'weather_code': 0, 'time': '2027-01-01T09:00'}},
        {'current': {'temperature_2m': 5, 'weather_code': 3, 'time': '2027-01-01T09:00'}},
        {'rate': 1450, 'date': date},
    ]

class InfoTests(unittest.TestCase):
    def test_compact_format_and_kst_date(self):
        with patch.object(info, 'request_json', side_effect=responses()), patch.object(info.random, 'choice', return_value="Let's go TFT, today!!!") as choose:
            text = info.build_info(datetime(2026, 12, 31, 16, tzinfo=timezone.utc))
        self.assertEqual(text, "2027-01-01 | Seoul Clear -2C / Yeosu Clear 4C / Jindo Cloudy 5C | 1USD=1450KRW | TODO: Let's go TFT, today!!!")
        choose.assert_called_once_with(info.TODOS)
        self.assertEqual(info.unquote_txt(info.txt_content(text)), text)

    def test_older_fx_keeps_reference_date(self):
        with patch.object(info, 'request_json', side_effect=responses('2026-12-30')):
            text = info.build_info(datetime(2026, 12, 31, 16, tzinfo=timezone.utc))
        self.assertIn('1USD=1450KRW (as of 2026-12-30)', text)

    def test_failed_sources_are_explicit(self):
        with patch.object(info, 'request_json', side_effect=RuntimeError('offline')):
            text = info.build_info()
        self.assertIn('Seoul N/A / Yeosu N/A / Jindo N/A', text)
        self.assertIn('1USD=N/A', text)
        self.assertIn('TODO:', text)

    def test_city_failure_is_isolated(self):
        data = responses()
        data[1] = RuntimeError('offline')
        with patch.object(info, 'request_json', side_effect=data):
            text = info.build_info()
        self.assertIn('Seoul Clear -2C / Yeosu N/A / Jindo Cloudy 5C', text)

    def test_legacy_record_migration(self):
        with patch.object(info.Writer, 'api', side_effect=[[
            {'id': 'spf', 'content': '"v=spf1 -all"'},
            {'id': 'info', 'content': info.txt_content(info.MARKER + 'old')},
        ], {}]) as api:
            info.publish('new compact board', 'zone', 'example.com', 'fake')
        self.assertEqual(api.call_args.args[:2], ('/info', 'PATCH'))
        self.assertEqual(api.call_args.args[2]['comment'], info.RECORD_COMMENT)
        self.assertEqual(api.call_args.args[2]['ttl'], 60)

    def test_update_compact_record_by_comment(self):
        with patch.object(info.Writer, 'api', side_effect=[[
            {'id': 'info', 'content': '"compact board"', 'comment': info.RECORD_COMMENT},
        ], {}]) as api:
            info.publish('new compact board', 'zone', 'example.com', 'fake')
        self.assertEqual(api.call_args.args[:2], ('/info', 'PATCH'))

    def test_create_alongside_unrelated_txt(self):
        with patch.object(info.Writer, 'api', side_effect=[[{'id': 'spf', 'content': '"v=spf1 -all"'}], {}]) as api:
            info.publish('new board', 'zone', 'example.com', 'fake')
        self.assertEqual(api.call_args.args[:2], ('', 'POST'))

    def test_duplicate_managed_records_stop_writes(self):
        with patch.object(info.Writer, 'api', return_value=[
            {'id': 'old', 'content': info.txt_content(info.MARKER + 'old')},
            {'id': 'new', 'content': '"compact"', 'comment': info.RECORD_COMMENT},
        ]) as api:
            with self.assertRaises(ValueError):
                info.publish('new', 'zone', 'example.com', 'fake')
        self.assertEqual(api.call_count, 1)

if __name__ == '__main__':
    unittest.main()
