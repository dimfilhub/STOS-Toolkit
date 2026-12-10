"""Tests for the shared theme: readable contrast, the font loads, light and dark both apply."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from stos_toolkit import theme

try:
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

# (text colour, background) pairs that real widgets use; WCAG AA needs 4.5 for normal text
PAIRS = (("ink", "paper"), ("ink", "panel"), ("muted", "paper"), ("select_text", "select"), ("accent", "paper"))


class ContrastTests(unittest.TestCase):
    def test_text_is_readable_in_both_themes(self):
        for name, t in theme.THEMES.items():
            for fg, bg in PAIRS:
                self.assertGreaterEqual(theme.contrast(t[fg], t[bg]), 4.5, "%s: %s on %s" % (name, fg, bg))

    def test_colours_are_atari_st_colours(self):
        levels = {0, 36, 73, 109, 146, 182, 219, 255}
        for name, t in theme.THEMES.items():
            for key, value in t.items():
                channels = {int(value[i:i + 2], 16) for i in (1, 3, 5)}
                self.assertLessEqual(channels, levels, "%s %s %s" % (name, key, value))


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ApplyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_apply_light_and_dark(self):
        self.assertEqual(theme.apply(self.app, "light"), "light")
        self.assertEqual(self.app.palette().window().color().name().upper(), theme.LIGHT["paper"])
        self.assertEqual(theme.apply(self.app, "dark"), "dark")
        self.assertEqual(self.app.palette().window().color().name().upper(), theme.DARK["paper"])

    def test_font_is_bundled_and_loaded(self):
        self.assertEqual(theme.load_font(), theme.FONT_FAMILY)
        self.assertIn(theme.FONT_FAMILY, QFontDatabase.families())
        theme.apply(self.app, "light")
        self.assertEqual(self.app.font().family(), theme.FONT_FAMILY)

    def test_unknown_mode_is_refused(self):
        with self.assertRaises(ValueError):
            theme.set_mode(self.app, "purple")


if __name__ == "__main__":
    unittest.main()
