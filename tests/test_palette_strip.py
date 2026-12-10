"""Tests for the palette strip and its place in the workbench."""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    from stos_toolkit import workbench
    from stos_toolkit.palette_strip import PaletteStrip, colour_word
    from stos_toolkit.sprite_model import EditorModel
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class StripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_colour_word(self):
        self.assertEqual(colour_word(0x742), "$742")
        self.assertEqual(colour_word(0x007), "$007")

    def test_swatch_positions(self):
        strip = PaletteStrip()
        strip.resize(160, 30)
        self.assertEqual([strip.swatch_at(x) for x in (0, 9, 10, 159, 500)], [0, 0, 1, 15, 15])

    def test_click_copies_the_colour(self):
        strip = PaletteStrip()
        strip.resize(160, 30)
        palette = list(range(16))
        palette[3] = 0x742
        strip.set_palette(palette)
        click = QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(35, 5), QPointF(35, 5), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        strip.mousePressEvent(click)
        self.assertEqual(QApplication.clipboard().text(), "$742")

    def test_workbench_shows_the_palette_of_the_active_tab(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "A.MBK")
            model = EditorModel()
            model.save(path)
            w = workbench.WorkbenchWindow()
            self.assertTrue(w.strip.isHidden())                       # nothing open: no strip
            w.open_file(path)
            self.assertFalse(w.strip.isHidden())
            self.assertEqual(w.strip.palette, list(model.palette))
            w.tabs.clear()


if __name__ == "__main__":
    unittest.main()
