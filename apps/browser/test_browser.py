# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
import tempfile
import unittest
from pathlib import Path

from browser import GAMES, SEARCH, START, Settings, address, allowed, ask_keyboard, in_game, start_page


class Browser(unittest.TestCase):
    def test_addresses(self):
        self.assertEqual(address("example.com/a"), "https://example.com/a")
        self.assertEqual(address("http://example.com"), "http://example.com")
        for text in ("board games", "file:///etc/passwd", "javascript:alert(1)", "word"):
            self.assertTrue(address(text).startswith(SEARCH), text)
        self.assertEqual(address("  "), "")
        self.assertFalse(allowed("file:///etc/passwd") or allowed("ftp://x"))
        self.assertFalse(allowed(GAMES))
        self.assertTrue(in_game(GAMES + "#go"))
        for page in ("", "#map", "#boards"):
            self.assertFalse(in_game(GAMES + page))
        self.assertFalse(in_game("https://example.com/#go"))

    def test_settings_and_escaping(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(folder)
            self.assertEqual(settings.bookmarks, START)
            settings.bookmarks = [["<b>", "https://x/?a=\"1"], ["bad", "file:///x"]]
            settings.zoom = 9
            self.assertTrue(settings.save())
            again = Settings(folder)
            self.assertEqual((len(again.bookmarks), again.zoom), (1, 2.0))
            page = start_page(again)
            self.assertIn("&lt;b&gt;", page)
            self.assertIn("a=&quot;1", page)
            request = Path(folder) / "ime"
            ask_keyboard("T", request)
            self.assertEqual(request.read_text(), "T")


if __name__ == "__main__":
    unittest.main()
