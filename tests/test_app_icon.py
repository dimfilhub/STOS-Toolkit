"""Tests for the application icon (src/stos_toolkit/app_icon.py)."""
import io
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image

from stos_toolkit import app_icon


class AppIconTests(unittest.TestCase):
    def test_png_has_the_asked_size_and_a_transparent_corner(self):
        picture = Image.open(io.BytesIO(app_icon.png_bytes(128)))
        self.assertEqual(picture.size, (128, 128))
        self.assertEqual(picture.convert("RGBA").getpixel((0, 0))[3], 0)          # rounded corner: see-through
        self.assertEqual(picture.convert("RGBA").getpixel((64, 96))[0] > 200, True)   # the red bar is drawn

    def test_theme_sets_it_as_the_application_icon(self):
        from PySide6.QtWidgets import QApplication
        from stos_toolkit import theme
        app = QApplication.instance() or QApplication([])
        theme.apply(app, "light")
        self.assertFalse(app.windowIcon().isNull())


if __name__ == "__main__":
    unittest.main()
