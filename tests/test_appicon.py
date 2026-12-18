import os
import unittest

from PIL import Image


class TestApplicationIcon(unittest.TestCase):
    def test_icon_has_every_windows_size(self):
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets",
            "AccessibleMangaReader.ico",
        )
        self.assertTrue(os.path.isfile(path))
        expected = {(size, size) for size in (16, 24, 32, 48, 64, 128, 256)}
        with Image.open(path) as icon:
            self.assertEqual(icon.format, "ICO")
            self.assertTrue(expected.issubset(icon.ico.sizes()))
