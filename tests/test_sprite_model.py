"""Tests for the editor logic (no GUI needed)."""
import os
import tempfile
import unittest

from PIL import Image

from stos_toolkit.mbk import parse_bank
from stos_toolkit.sprite_model import (DEFAULT_PALETTE, EditorModel, new_sprite,
                                       sprite_from_pil, sprite_to_pil, sprites_to_sheet, sheet_cells)


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.m = EditorModel()

    def test_new_bank_is_blank(self):
        self.assertEqual(len(self.m.sprites), 1)
        self.assertIsNone(self.m.pick(0, 0))

    def test_draw_and_erase(self):
        self.m.begin_edit()
        self.m.set_pixel(3, 4, 5)
        self.assertEqual(self.m.pick(3, 4), 5)
        self.m.erase_pixel(3, 4)
        self.assertIsNone(self.m.pick(3, 4))
        self.m.set_pixel(99, 99, 1)               # outside: ignored, no crash

    def test_line_has_no_gaps(self):
        self.m.begin_edit()
        self.m.draw_line(0, 0, 10, 3, 2)
        xs = [x for x in range(11) if self.m.pick(x, 0) is not None or
              any(self.m.pick(x, y) is not None for y in range(4))]
        self.assertEqual(xs, list(range(11)))

    def test_flood_fill_stays_inside_region(self):
        self.m.begin_edit()
        for y in range(16):                       # a wall at x = 8
            self.m.set_pixel(8, y, 1)
        self.m.flood_fill(0, 0, 3)
        self.assertEqual(self.m.pick(7, 5), 3)
        self.assertIsNone(self.m.pick(9, 5))      # other side not filled
        self.assertEqual(self.m.pick(8, 5), 1)    # the wall is untouched

    def test_undo_and_redo_know_the_name_of_the_step(self):
        self.assertIsNone(self.m.undo_name())
        self.m.begin_edit("flip")
        self.assertEqual(self.m.undo_name(), "flip")
        self.m.undo()
        self.assertEqual((self.m.undo_name(), self.m.redo_name()), (None, "flip"))
        self.m.redo()
        self.assertEqual((self.m.undo_name(), self.m.redo_name()), ("flip", None))

    def test_undo_redo(self):
        self.m.begin_edit()
        self.m.set_pixel(1, 1, 7)
        self.m.undo()
        self.assertIsNone(self.m.pick(1, 1))
        self.m.redo()
        self.assertEqual(self.m.pick(1, 1), 7)

    def test_sprite_list_operations(self):
        self.m.add_sprite(2, 8)
        self.assertEqual(len(self.m.sprites), 2)
        self.assertEqual((self.m.sprite.width, self.m.sprite.height), (32, 8))
        self.m.duplicate_sprite()
        self.assertEqual(len(self.m.sprites), 3)
        self.m.move_sprite(-1)
        self.assertEqual(self.m.current, 1)
        self.m.delete_sprite()
        self.assertEqual(len(self.m.sprites), 2)
        self.m.undo()
        self.assertEqual(len(self.m.sprites), 3)

    def test_rect_outline_and_filled(self):
        self.m.begin_edit()
        self.m.draw_rect(2, 2, 5, 4, 3)
        self.assertEqual(self.m.pick(2, 2), 3)
        self.assertIsNone(self.m.pick(3, 3))          # hollow inside
        self.m.draw_rect(5, 4, 2, 2, 4, filled=True)  # corners in any order
        self.assertEqual(self.m.pick(3, 3), 4)

    def test_ellipse(self):
        self.m.begin_edit()
        self.m.draw_ellipse(0, 0, 10, 6, 2, filled=True)
        self.assertEqual(self.m.pick(5, 3), 2)        # centre filled
        self.assertIsNone(self.m.pick(0, 0))          # corner of the box empty
        self.m.clear_sprite()
        self.m.draw_ellipse(0, 0, 10, 6, 2)
        self.assertIsNone(self.m.pick(5, 3))          # outline only

    def test_flip(self):
        self.m.begin_edit()
        self.m.set_pixel(0, 0, 7)
        self.m.set_hotspot(1, 2)
        self.m.flip_horizontal()
        self.assertEqual(self.m.pick(15, 0), 7)
        self.assertEqual(self.m.sprite.hot_x, 14)
        self.m.flip_vertical()
        self.assertEqual(self.m.pick(15, 15), 7)
        self.assertEqual(self.m.sprite.hot_y, 13)

    def test_shift_wraps(self):
        self.m.begin_edit()
        self.m.set_pixel(15, 15, 6)
        self.m.shift(1, 1)
        self.assertEqual(self.m.pick(0, 0), 6)
        self.assertIsNone(self.m.pick(15, 15))

    def test_resize_keeps_top_left(self):
        self.m.begin_edit()
        self.m.set_pixel(2, 2, 5)
        self.m.set_hotspot(15, 15)
        self.m.resize_sprite(2, 8)
        s = self.m.sprite
        self.assertEqual((s.width, s.height), (32, 8))
        self.assertEqual(self.m.pick(2, 2), 5)
        self.assertEqual(s.hot_y, 7)                  # hotspot clamped into the sprite
        self.assertEqual(len(s.pixels), 8)
        self.assertEqual(len(s.pixels[0]), 32)

    def test_preview_restore(self):
        self.m.begin_edit()
        saved = self.m.sprite_copy()
        self.m.draw_rect(0, 0, 5, 5, 1, filled=True)
        self.m.restore_sprite(saved)
        self.assertIsNone(self.m.pick(2, 2))

    def test_copy_clear_paste(self):
        self.m.begin_edit()
        self.m.draw_rect(2, 2, 4, 4, 6, filled=True)
        patch = self.m.get_patch(4, 4, 2, 2)           # corners in any order
        self.assertEqual((patch.width, patch.height), (3, 3))
        self.m.clear_region(2, 2, 4, 4)
        self.assertIsNone(self.m.pick(3, 3))
        self.m.paste_patch(patch, 10, 10)
        self.assertEqual(self.m.pick(12, 12), 6)
        self.assertIsNone(self.m.pick(9, 9))

    def test_paste_keeps_background_under_transparent_and_clips(self):
        self.m.begin_edit()
        self.m.set_pixel(0, 0, 3)
        self.m.set_pixel(1, 0, 4)
        patch = self.m.get_patch(0, 0, 1, 0)            # [3, 4]
        patch.transparent[0][0] = True                  # first pixel transparent
        self.m.set_pixel(5, 5, 9)
        self.m.paste_patch(patch, 4, 5)                 # lands on 4 (transparent) and 5 (9)
        self.assertEqual(self.m.pick(4, 5), None)
        self.assertEqual(self.m.pick(5, 5), 4)
        self.m.paste_patch(patch, 15, 15)               # half outside: no crash
        self.assertEqual(self.m.pick(15, 15), None)

    def test_clip_box(self):
        self.assertEqual(self.m.clip_box(-5, 20, 3, -2), (0, 0, 3, 15))

    def test_sheet_layout(self):
        self.m.begin_edit()
        self.m.set_pixel(0, 0, 2)                       # sprite 0: red corner pixel
        self.m.add_sprite(2, 8)                         # sprite 1: 32x8
        self.m.set_pixel(0, 0, 3)                       # green corner pixel
        self.m.add_sprite(1, 16)                        # sprite 2: 16x16
        sheet = sprites_to_sheet(self.m.sprites, self.m.palette, columns=2, padding=1)
        # cells are 32+1 wide, 16+1 high; 2 columns, 2 rows; 1 pixel border
        self.assertEqual(sheet.size, (2 * 33 + 1, 2 * 17 + 1))
        self.assertEqual(sheet.getpixel((1, 1)), (255, 0, 0, 255))        # sprite 0
        self.assertEqual(sheet.getpixel((1 + 33, 1)), (0, 255, 0, 255))   # sprite 1
        self.assertEqual(sheet.getpixel((0, 0))[3], 0)                    # border transparent
        with self.assertRaises(ValueError):
            sprites_to_sheet([], self.m.palette)

    def test_sheet_cells(self):
        cells = sheet_cells((10, 6), 4, 3)
        self.assertEqual(len(cells), 4)                 # 2 columns x 2 rows, 2 pixels left over
        self.assertEqual(cells[1], (4, 0, 8, 3))
        self.assertEqual(sheet_cells((5, 5), 16, 16), [])

    def test_sheet_roundtrip(self):
        """Export a sheet then import it again: same pixels."""
        self.m.begin_edit()
        self.m.draw_rect(1, 1, 5, 5, 3, filled=True)
        self.m.add_sprite(1, 16)
        self.m.draw_line(0, 0, 15, 15, 4)
        self.m.add_sprite(1, 16)                        # stays blank: must be skipped
        sheet = sprites_to_sheet(self.m.sprites, self.m.palette, columns=3, padding=1)
        other = EditorModel()
        other.sprites.clear()
        n = other.add_from_sheet(sheet, 16, 16, margin=1, spacing=1)
        self.assertEqual(n, 2)
        self.assertEqual(other.sprites[0].pixels, self.m.sprites[0].pixels)
        self.assertEqual(other.sprites[1].transparent, self.m.sprites[1].transparent)
        other.undo()
        self.assertEqual(len(other.sprites), 0)         # one undo step removes them all

    def test_sheet_keep_empty(self):
        img = Image.new("RGBA", (32, 16), (0, 0, 0, 0))
        n = EditorModel().add_from_sheet(img, 16, 16, skip_empty=False)
        self.assertEqual(n, 2)

    def test_palette_edit_snaps(self):
        self.m.set_palette_rgb(2, 255, 0, 0)
        self.assertEqual(self.m.palette[2], 0x700)

    def test_png_import_snaps_and_pads(self):
        img = Image.new("RGBA", (20, 3), (0, 0, 0, 0))
        img.putpixel((0, 0), (255, 0, 0, 255))
        spr = sprite_from_pil(img, DEFAULT_PALETTE)
        self.assertEqual(spr.width, 32)           # padded to 2 words
        self.assertEqual(spr.pixels[0][0], 2)     # pure red -> palette slot 2
        self.assertTrue(spr.transparent[0][1])
        back = sprite_to_pil(spr, DEFAULT_PALETTE)
        self.assertEqual(back.getpixel((0, 0)), (255, 0, 0, 255))

    def test_save_and_reload(self):
        self.m.begin_edit()
        self.m.set_pixel(2, 2, 9)
        self.m.set_hotspot(4, 5)
        with tempfile.TemporaryDirectory() as d:
            for name in ("a.MBK", "a.SPR"):
                path = os.path.join(d, name)
                self.m.save(path)
                again = EditorModel.open(path)
                self.assertEqual(again.pick(2, 2), 9)
                self.assertEqual((again.sprite.hot_x, again.sprite.hot_y), (4, 5))

    def test_new_mbk_header_is_valid(self):
        """An .MBK we write parses again and has the right bank number."""
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.MBK")
            self.m.save(path)
            data = open(path, "rb").read()
        self.assertEqual(data[:10], b"Lionpoubnk")
        self.assertEqual(data[10:14], bytes([0, 0, 0, 1]))     # bank 1
        self.assertEqual(len(parse_bank(data).sprites), 1)


if __name__ == "__main__":
    unittest.main()
