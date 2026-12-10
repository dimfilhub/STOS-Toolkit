"""Smoke tests of the converter window (run without a screen, offscreen platform)."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PIL import Image
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox
    from stos_toolkit.converter_window import ConverterWindow
    from stos_toolkit.mbk import read_bank
    from stos_toolkit.screen import read_screen
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

MAGENTA = (255, 0, 255)


def sheet():
    img = Image.new("RGB", (35, 18), MAGENTA)           # two 16x16 cells, margin 1, spacing 1
    for x in list(range(2, 17)) + list(range(19, 34)):       # first row/column of each cell stays magenta
        for y in range(2, 17):
            img.putpixel((x, y), (200, 40, 40) if x < 17 else (40, 200, 40))
    return img


def irregular_sheet():
    """Sprites not on a grid: A 10x20, B 16x8, C 12x10, and a 1-pixel speck (all on a transparent sheet)."""
    img = Image.new("RGBA", (60, 50), (0, 0, 0, 0))
    for (x0, y0, x1, y1), colour in (((2, 2, 12, 22), (200, 40, 40)), ((30, 6, 46, 14), (40, 200, 40)),
                                     ((5, 32, 17, 42), (40, 40, 200))):
        for y in range(y0, y1):
            for x in range(x0, x1):
                img.putpixel((x, y), colour + (255,))
    img.putpixel((55, 3), (255, 255, 255, 255))
    return img


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_screen_mode_converts_and_saves(self):
        import tempfile
        w = ConverterWindow()
        self.assertFalse(w.save_button.isEnabled())            # nothing to save yet
        w.load_image(sheet())
        self.assertEqual((len(w.result.pixels), len(w.result.pixels[0])), (200, 320))
        self.assertTrue(w.save_button.isEnabled())
        self.assertIn("320x200", w.info.text())
        with tempfile.TemporaryDirectory() as d:
            for name in ("x.PI1", "x.NEO", "x.PAC", "x.MBK"):
                self.assertTrue(w.save_to(os.path.join(d, name)))
                self.assertEqual(read_screen(os.path.join(d, name)).pixels, w.result.pixels)

    def test_options_change_the_result(self):
        w = ConverterWindow()
        w.load_image(sheet())
        w.s_colours.setValue(2)
        w.refresh()
        self.assertEqual(len({i for row in w.result.pixels for i in row}), 2)
        w.s_include.setText("#ffffff")
        w.refresh()
        self.assertIn(0x777, w.result.palette)

    def test_sprite_mode_grid(self):
        import tempfile
        w = ConverterWindow()
        w.load_image(sheet())
        w.tabs.setCurrentIndex(1)
        self.assertEqual(w.zoom_box.value(), 3)                # sprites start at zoom 3
        w.p_grid.setChecked(True)
        w.p_cw.setValue(16)
        w.p_ch.setValue(16)
        w.p_margin.setValue(1)
        w.p_spacing.setValue(1)
        w.p_transparent_on.setChecked(True)
        w.p_hotspot.set_value("bottom")
        w.refresh()
        self.assertEqual(len(w.result.sprites), 2)
        self.assertEqual(w.result.sprites[0].hot_y, 15)
        self.assertTrue(w.result.sprites[0].transparent[0][0])
        self.assertIn("2 sprite", w.info.text())
        self.assertTrue(w.palette_line_text().startswith("PALETTE $000,"))
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(w.save_to(os.path.join(d, "s.MBK")))
            self.assertEqual(len(read_bank(os.path.join(d, "s.MBK")).sprites), 2)
        w.tabs.setCurrentIndex(0)
        self.assertEqual(w.zoom_box.value(), 0)                # screens: fit

    def test_sprite_mode_finds_the_sprites_by_the_empty_space(self):
        w = ConverterWindow()
        w.load_image(irregular_sheet())
        w.tabs.setCurrentIndex(1)
        w.p_auto.setChecked(True)
        w.refresh()
        self.assertEqual(len(w.result.sprites), 4)                       # the speck counts ...
        w.p_minpx.setValue(2)
        w.refresh()
        self.assertEqual(len(w.result.sprites), 3)                       # ... until specks are ignored
        self.assertEqual(w.original.overlay_boxes, [(2, 2, 12, 22), (30, 6, 46, 14), (5, 32, 17, 42)])   # shown on the sheet
        w.p_gap.setValue(11)                                             # A and C are 10 pixels apart: now one sprite
        w.refresh()
        self.assertEqual(len(w.result.sprites), 2)
        self.assertIn("2 sprite", w.info.text())

    def test_colour_buttons_use_the_st_picker_except_transparent(self):
        w = ConverterWindow()
        self.assertTrue(w.s_bars.st_colours and w.p_colour0.st_colours)
        self.assertFalse(w.p_transparent.st_colours)                     # must match the picture exactly
        with mock.patch("stos_toolkit.converter_window.ask_st_colour", return_value=0x700):
            w.s_bars.choose()
        self.assertEqual(w.s_bars.colour, (255, 0, 0))
        with mock.patch("stos_toolkit.converter_window.ask_st_colour", return_value=None) as ask:
            w.s_bars.choose()
        self.assertIs(ask.call_args[0][0], w)                            # not the button: its style would colour the dialog
        with mock.patch("stos_toolkit.converter_window.ask_st_colour", return_value=None):
            w.s_bars.choose()
        self.assertEqual(w.s_bars.colour, (255, 0, 0))

    def test_equal_cells_option(self):
        w = ConverterWindow()
        w.load_image(irregular_sheet())
        w.tabs.setCurrentIndex(1)
        w.p_auto.setChecked(True)
        w.p_minpx.setValue(2)
        w.p_align.set_value("bottom")
        w.p_hotspot.set_value("bottom")
        w.refresh()
        self.assertEqual({(s.width, s.height, s.hot_x, s.hot_y) for s in w.result.sprites}, {(16, 20, 8, 19)})
        w.p_align.set_value("none")
        w.refresh()
        self.assertEqual(len({(s.width, s.height) for s in w.result.sprites}), 3)

    def test_grid_and_automatic_search_exclude_each_other(self):
        w = ConverterWindow()
        w.load_image(sheet())
        w.tabs.setCurrentIndex(1)
        self.assertFalse(w.p_cw.isEnabled())                             # the cell options belong to the grid
        self.assertFalse(w.p_gap.isEnabled())
        w.p_grid.setChecked(True)
        self.assertTrue(w.p_cw.isEnabled())
        w.p_auto.setChecked(True)
        self.assertFalse(w.p_grid.isChecked())
        self.assertTrue(w.p_gap.isEnabled() and not w.p_cw.isEnabled())
        w.p_grid.setChecked(True)
        self.assertFalse(w.p_auto.isChecked())
        self.assertFalse(w.p_gap.isEnabled())

    def test_automatic_search_settings_round_trip_through_the_window(self):
        import stos_toolkit.project as pj
        w = ConverterWindow()
        wanted = {"auto": True, "gap": 6, "min_pixels": 20, "align": "bottom-left", "hotspot": "bottom"}
        w.apply_sprite_settings(pj.settings_from_dict("sprites", wanted))
        self.assertTrue(w.p_auto.isChecked() and not w.p_grid.isChecked())
        self.assertEqual(pj.settings_to_dict(w.sprite_settings()), wanted)     # nothing is lost when a recipe is updated

    def test_bad_option_shows_a_message_and_disables_saving(self):
        w = ConverterWindow()
        w.load_image(sheet())
        w.s_include.setText("not a colour")
        w.refresh()
        self.assertIn("Always include", w.info.text())
        self.assertFalse(w.save_button.isEnabled())
        w.s_include.setText("")
        w.refresh()
        self.assertTrue(w.save_button.isEnabled())

    def test_changes_are_converted_after_a_short_pause(self):
        w = ConverterWindow()
        w.load_image(sheet())
        before = w.result
        w.s_dither.set_value("none")                      # schedules a refresh
        self.assertIs(w.result, before)                        # not yet
        QTest.qWait(400)
        self.assertIsNot(w.result, before)

    def test_unreadable_file_is_reported(self):
        w = ConverterWindow()
        with mock.patch.object(QMessageBox, "critical") as critical:
            w.load("/nonexistent/picture.png")
        critical.assert_called_once()
        self.assertIsNone(w.source)

    def test_copy_palette_line(self):
        w = ConverterWindow()
        w.load_image(sheet())
        w.copy_palette_line()
        self.assertEqual(QApplication.clipboard().text(), w.palette_line_text())


if __name__ == "__main__":
    unittest.main()
