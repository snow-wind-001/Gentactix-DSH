"""Verify visible body detection for public documentary results."""

import unittest

from backend.documentary_text import has_body


class DocumentaryTextTests(unittest.TestCase):
    def test_formatting_alone_is_not_documentary_text(self):
        for body in (None, '', ' \t\n', '\ufeff', '\u200b\u200d', '\ufeff \u2060\n', '\x00'):
            with self.subTest(body=body):
                self.assertFalse(has_body(body))

    def test_documents_may_contain_format_characters_with_readable_text(self):
        for body in ('公开文书。', '\ufeff 日期：一九四五年。', 'A\u200dB', '١٩٤٥'):
            with self.subTest(body=body):
                self.assertTrue(has_body(body))


if __name__ == '__main__':
    unittest.main()
