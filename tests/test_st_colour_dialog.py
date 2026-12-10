"""Tests for the ST colour picker (src/stos_toolkit/st_colour_dialog.py) and for editing a palette colour with it."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
    from stos_toolkit import sprite_editor
    from stos_toolkit.st_colour_dialog import STColourDialog
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ColourDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_sliders_show_the_colour_and_make_a_word(self):
        dialog = STColourDialog(None, 0x742)
        self.assertEqual([s.value() for s in dialog.sliders], [7, 4, 2])
        self.assertEqual(dialog.code.text(), "$742")
        dialog.sliders[2].setValue(7)
        self.assertEqual(dialog.word(), 0x747)
        self.assertEqual(dialog.code.text(), "$747")

    def test_every_slider_has_only_st_levels(self):
        dialog = STColourDialog(None, 0)
        self.assertTrue(all((s.minimum(), s.maximum()) == (0, 7) for s in dialog.sliders))

    def test_editing_a_palette_colour_sets_the_word_and_can_be_undone(self):
        w = sprite_editor.MainWindow()
        before = w.model.palette[3]
        with mock.patch.object(sprite_editor, "ask_st_colour", return_value=0x456):
            w.edit_colour(3)
        self.assertEqual(w.model.palette[3], 0x456)
        w.model.undo()
        self.assertEqual(w.model.palette[3], before)
        with mock.patch.object(sprite_editor, "ask_st_colour", return_value=None):      # cancelled: nothing changes
            w.edit_colour(3)
        self.assertEqual(w.model.palette[3], before)


if __name__ == "__main__":
    unittest.main()
