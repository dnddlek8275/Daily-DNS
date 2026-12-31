import unittest
from unittest.mock import patch
import dns_chat as app


class ChatTests(unittest.TestCase):
    def test_unicode_chunk_roundtrip(self):
        messages = [{'id': '1', 'time': '2026-12-31', 'text': '안녕 "친구" \\\n' * 15}]
        encoded = app.pack(messages)
        self.assertGreater(encoded.count('"'), 2)
        self.assertEqual(app.unpack(encoded), messages)

    def test_read_filters_other_record_types(self):
        message = {'id': '1', 'time': 'today', 'text': 'hello'}
        with patch.object(app, 'request_json', return_value={'Status': 0, 'Answer': [
            {'type': 5, 'data': 'alias.example.com'},
            {'type': 16, 'data': app.pack([message])}]}):
            self.assertEqual(app.read_dns('test.example.com'), [message])

    def test_writer_refuses_unrelated_txt(self):
        writer = app.Writer({'zone_id': 'zone', 'own_record': 'a.example.com', 'ttl': 60}, 'fake')
        with patch.object(writer, 'api', return_value=[{'id': 'r', 'content': 'v=spf1 -all'}]) as api:
            with self.assertRaises(ValueError):
                writer.send('hello')
            self.assertEqual(api.call_count, 1)

    def test_create_and_throttle(self):
        writer = app.Writer({'zone_id': 'zone', 'own_record': 'a.example.com', 'ttl': 60}, 'fake')
        with patch.object(writer, 'api', side_effect=[[], {}]) as api:
            writer.send('안녕')
            self.assertEqual(api.call_args.args[1], 'POST')
            self.assertEqual(app.unpack(api.call_args.args[2]['content'])[0]['text'], '안녕')
            with self.assertRaises(ValueError):
                writer.send('again')


if __name__ == '__main__':
    unittest.main()
