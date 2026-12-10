"""Tests for PNG -> sprite bank conversion."""
import os
import tempfile
import unittest

from PIL import Image

from stos_toolkit import png_sprites as ps
from stos_toolkit import png_to_sprites
from stos_toolkit.mbk import build_bank, parse_bank, read_bank
from stos_toolkit.sprite_model import DEFAULT_PALETTE, sprite_to_pil, sprites_to_sheet

SAMPLES = os.environ.get("STOS_SAMPLES") or os.path.expanduser("~/Retro/Atari_ST/hdd/stos/STOS")
RED, GREEN, BLUE, WHITE = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)


def frame(size, colour=None, at=None, alpha=255):
    """A transparent RGBA frame with an optional coloured rectangle at (x0, y0, x1, y1)."""
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    if colour:
        for y in range(at[1], at[3]):
            for x in range(at[0], at[2]):
                img.putpixel((x, y), colour + (alpha,))
    return img


class FrameTests(unittest.TestCase):
    def test_cut_grid_and_skip_empty(self):
        sheet = Image.new("RGBA", (65, 33), (0, 0, 0, 0))       # margin 1, spacing 1, cells 31x31 -> 2x1
        sheet.putpixel((5, 5), RED + (255,))                    # only the first cell has something
        self.assertEqual(len(ps.cut_grid(sheet, 31, 31, 1, 1)), 1)
        self.assertEqual(len(ps.cut_grid(sheet, 31, 31, 1, 1, skip_empty=False)), 2)
        self.assertEqual(ps.cut_grid(sheet, 31, 31, 1, 1, False)[0].size, (31, 31))
        self.assertEqual(ps.cut_grid(sheet, 100, 100), [])

    def test_transparent_colour(self):
        img = Image.new("RGB", (4, 4), (255, 0, 255))
        img.putpixel((1, 1), RED)
        out = ps.apply_transparent_colour(img, (255, 0, 255))
        self.assertEqual(out.getpixel((0, 0))[3], 0)
        self.assertEqual(out.getpixel((1, 1)), RED + (255,))

    def test_trim_uses_the_same_box_for_all_frames(self):
        a = frame((20, 20), RED, (5, 5, 8, 8))
        b = frame((20, 20), GREEN, (10, 6, 12, 15))
        ta, tb = ps.trim_frames([a, b])
        self.assertEqual(ta.size, tb.size)
        self.assertEqual(ta.size, (7, 10))                       # union: x 5..12, y 5..15
        self.assertEqual(ta.getpixel((0, 0)), RED + (255,))      # frame a keeps its position
        self.assertEqual(tb.getpixel((5, 1)), GREEN + (255,))
        empty = frame((8, 8))
        self.assertEqual(ps.trim_frames([empty])[0].size, (8, 8))   # nothing to trim

    def test_pad_to_words(self):
        self.assertEqual(ps.pad_to_words(frame((17, 3))).size, (32, 3))
        self.assertEqual(ps.pad_to_words(frame((16, 3))).size, (16, 3))

    def test_hotspot_specs(self):
        self.assertEqual(ps.hotspot_for("topleft", 32, 20), (0, 0))
        self.assertEqual(ps.hotspot_for("center", 32, 20), (16, 10))
        self.assertEqual(ps.hotspot_for("bottom", 32, 20), (16, 19))
        self.assertEqual(ps.hotspot_for("3,4", 32, 20), (3, 4))
        for bad in ("middle", "1", "1,x", "300,0"):
            with self.assertRaises(ValueError):
                ps.hotspot_for(bad, 32, 20)

    def test_no_visible_pixels(self):
        with self.assertRaises(ValueError):
            ps.opaque_strip([frame((16, 16))])


class BankTests(unittest.TestCase):
    def setUp(self):
        self.frames = [frame((16, 16), RED, (2, 2, 10, 10)), frame((16, 16), GREEN, (4, 4, 14, 14))]

    def test_build_bank_exact_colours_and_transparency(self):
        bank = ps.build_sprite_bank(self.frames, palette=DEFAULT_PALETTE, hotspot="center")
        self.assertEqual(len(bank.sprites), 2)
        s = bank.sprites[0]
        self.assertEqual((s.width, s.height, s.hot_x, s.hot_y), (16, 16, 8, 8))
        self.assertTrue(s.transparent[0][0])
        self.assertFalse(s.transparent[5][5])
        self.assertEqual(s.pixels[5][5], 2)                      # red = slot 2 of the default palette
        self.assertEqual(bank.sprites[1].pixels[5][5], 3)        # green = slot 3

    def test_bank_bytes_roundtrip(self):
        bank = ps.build_sprite_bank(self.frames, dither="floyd")
        again = parse_bank(build_bank(bank))
        self.assertEqual(len(again.sprites), 2)
        self.assertEqual(again.sprites[1].pixels, bank.sprites[1].pixels)
        self.assertEqual(again.palette, bank.palette)

    def test_colour_0_is_the_background_colour(self):
        """Default: black is colour 0 (the STOS screen background), even if no sprite uses black."""
        bank = ps.build_sprite_bank(self.frames)
        self.assertEqual(bank.palette[0], 0x000)
        self.assertIn(0x700, bank.palette)                        # red is still there
        other = ps.build_sprite_bank(self.frames, background=(0, 0, 255))
        self.assertEqual(other.palette[0], 0x007)
        plain = ps.build_sprite_bank(self.frames, background=None)
        self.assertEqual(plain.palette[0], 0x700)                 # darkest colour first: red (darker than green)
        # no room for it with 1 colour: skipped, no error
        self.assertEqual(len(ps.build_sprite_bank(self.frames, colours=1).sprites), 2)

    def test_auto_palette_is_shared_and_ignores_transparent_pixels(self):
        bank = ps.build_sprite_bank(self.frames, colours=3)
        # 3 colours: black (colour 0), red and green; nothing wasted on the transparent area
        self.assertEqual(len([w for w in bank.palette if w]), 2)
        used = {i for s in bank.sprites for row in s.pixels for i in row}
        self.assertLessEqual(len(used), 3)                       # the two colours + clean index 0

    def test_partial_alpha_and_width_padding(self):
        wide = frame((20, 4), BLUE, (0, 0, 20, 4), alpha=200)
        faint = frame((20, 4), RED, (0, 0, 20, 4), alpha=50)     # too faint: transparent
        bank = ps.build_sprite_bank([wide, faint], palette=DEFAULT_PALETTE)
        self.assertEqual(bank.sprites[0].width, 32)
        self.assertTrue(bank.sprites[0].transparent[0][25])      # padding
        self.assertFalse(bank.sprites[0].transparent[0][5])
        self.assertTrue(all(all(row) for row in bank.sprites[1].transparent))

    def test_trim_option(self):
        bank = ps.build_sprite_bank(self.frames, palette=DEFAULT_PALETTE, trim=True)
        self.assertEqual(bank.sprites[0].height, 12)             # union box y 2..14

    def test_errors(self):
        with self.assertRaises(ValueError):
            ps.build_sprite_bank([])
        with self.assertRaises(ValueError):
            ps.build_sprite_bank(self.frames, dither="blur")
        with self.assertRaises(ValueError):
            ps.build_sprite_bank([frame((16, 300), RED, (0, 0, 4, 4))], palette=DEFAULT_PALETTE)

    def test_real_bank_roundtrip(self):
        """A real sprite bank -> sheet PNG -> sprite bank with the same palette: every sprite comes back identical."""
        path = os.path.join(SAMPLES, "ACBS", "OVER", "DROID.MBK")
        if not os.path.exists(path):
            self.skipTest("DROID.MBK not found in the STOS folder")
        original = read_bank(path)
        w = max(s.width for s in original.sprites)
        h = max(s.height for s in original.sprites)
        sheet = sprites_to_sheet(original.sprites, original.palette, columns=4, padding=1)
        frames = ps.cut_grid(sheet, w, h, margin=1, spacing=1, skip_empty=False)
        bank = ps.build_sprite_bank(frames, palette=original.palette, dither="none")
        self.assertEqual(len(bank.sprites), len(original.sprites))
        for i, (a, b) in enumerate(zip(original.sprites, bank.sprites)):
            with self.subTest(sprite=i):
                self.assertEqual(sprite_to_pil(b, bank.palette).tobytes(), sprite_to_pil(a, original.palette).tobytes())


def block(img, colour, x0, y0, x1, y1):
    """Fill a rectangle of an RGBA picture with an opaque colour."""
    for y in range(y0, y1):
        for x in range(x0, x1):
            img.putpixel((x, y), colour + (255,))


def irregular_sheet():
    """A sheet whose sprites are not on a grid: A 10x20, B 16x8 and a 1-pixel speck in row 1; C 20x10 and
    D 8x8 in row 2 (D is 2 pixels away from a small spark that belongs to it)."""
    img = Image.new("RGBA", (100, 70), (0, 0, 0, 0))
    block(img, RED, 5, 5, 15, 25)            # A
    block(img, GREEN, 30, 10, 46, 18)        # B (not at the same height as A)
    block(img, WHITE, 70, 7, 71, 8)          # a speck
    block(img, BLUE, 5, 40, 25, 50)          # C
    block(img, RED, 40, 42, 48, 50)          # D
    block(img, WHITE, 50, 44, 53, 46)        # the spark: 2 empty pixels after D
    return img


class AutoSliceTests(unittest.TestCase):
    def test_finds_sprites_in_reading_order_with_tight_boxes(self):
        boxes = ps.find_sprites(irregular_sheet(), gap=4, min_pixels=2)         # min_pixels 2 drops the speck
        self.assertEqual(boxes, [(5, 5, 15, 25), (30, 10, 46, 18), (5, 40, 25, 50), (40, 42, 53, 50)])

    def test_gap_decides_what_belongs_together(self):
        sheet = irregular_sheet()
        self.assertEqual(len(ps.find_sprites(sheet, gap=4, min_pixels=2)), 4)    # D and its spark: one sprite
        self.assertEqual(len(ps.find_sprites(sheet, gap=2, min_pixels=2)), 5)    # 2 empty pixels are enough to split
        self.assertEqual(len(ps.find_sprites(sheet, gap=4)), 5)                  # a speck counts unless min_pixels says no

    def test_cut_auto_gives_the_pictures(self):
        frames = ps.cut_auto(irregular_sheet(), 4, 2)
        self.assertEqual([f.size for f in frames], [(10, 20), (16, 8), (20, 10), (13, 8)])
        self.assertEqual(frames[0].getpixel((0, 0)), RED + (255,))

    def test_empty_sheet(self):
        self.assertEqual(ps.find_sprites(Image.new("RGBA", (20, 20), (0, 0, 0, 0))), [])
        with self.assertRaises(ValueError):                                      # the bank builder says so
            ps.build_sprite_bank(ps.cut_auto(Image.new("RGBA", (20, 20), (0, 0, 0, 0))))

    def test_align_frames(self):
        frames = ps.cut_auto(irregular_sheet(), 4, 2)
        bottom = ps.align_frames(frames, "bottom")
        self.assertEqual({f.size for f in bottom}, {(32, 20)})                    # biggest 20x20, width up to 16s
        self.assertEqual(bottom[1].getpixel((8, 19)), GREEN + (255,))             # B: centred, on the bottom line
        self.assertEqual(bottom[1].getpixel((8, 11)), (0, 0, 0, 0))               # nothing above it
        self.assertEqual(ps.align_frames(frames, "bottom-left")[1].getpixel((0, 19)), GREEN + (255,))
        self.assertEqual(ps.align_frames(frames, "top-right")[1].getpixel((31, 0)), GREEN + (255,))
        self.assertEqual(ps.align_frames(frames, "center")[1].getpixel((16, 10)), GREEN + (255,))
        with self.assertRaises(ValueError):
            ps.align_frames(frames, "middle")

    def test_bank_with_align_has_equal_sprites_and_the_hotspot_on_the_floor_line(self):
        bank = ps.build_sprite_bank(ps.cut_auto(irregular_sheet(), 4, 2), hotspot="bottom", align="bottom",
                                    background=None)
        self.assertEqual({(s.width, s.height) for s in bank.sprites}, {(32, 20)})
        self.assertEqual({(s.hot_x, s.hot_y) for s in bank.sprites}, {(16, 19)})

    def test_without_align_every_sprite_keeps_its_size(self):
        bank = ps.build_sprite_bank(ps.cut_auto(irregular_sheet(), 4, 2), background=None)
        self.assertEqual([(s.width, s.height) for s in bank.sprites], [(16, 20), (16, 8), (32, 10), (16, 8)])


class CommandLineTests(unittest.TestCase):
    def make_sheet(self, d):
        sheet = Image.new("RGB", (66, 34), (255, 0, 255))        # magenta background, 2 cells of 32x32
        for x in range(1, 33):
            for y in range(1, 33):
                sheet.putpixel((x, y), RED if (x + y) % 2 else WHITE)
        for x in range(34, 66):
            for y in range(1, 33):
                sheet.putpixel((x, y), GREEN)
        path = os.path.join(d, "sheet.png")
        sheet.save(path)
        return path

    def test_sheet_to_mbk_with_preview(self):
        with tempfile.TemporaryDirectory() as d:
            sheet, out, prev = self.make_sheet(d), os.path.join(d, "s.MBK"), os.path.join(d, "p.png")
            code = png_to_sprites.main([sheet, out, "--cell", "32x32", "--margin", "1", "--spacing", "1",
                                        "--transparent", "#ff00ff", "--hotspot", "bottom", "--preview", prev])
            self.assertEqual(code, 0)
            bank = read_bank(out)
            self.assertEqual(len(bank.sprites), 2)
            self.assertEqual((bank.sprites[0].width, bank.sprites[0].hot_x, bank.sprites[0].hot_y), (32, 16, 31))
            self.assertEqual(Image.open(prev).mode, "RGBA")

    def test_auto_slice_with_align(self):
        with tempfile.TemporaryDirectory() as d:
            sheet, out = os.path.join(d, "irregular.png"), os.path.join(d, "a.MBK")
            irregular_sheet().save(sheet)
            code = png_to_sprites.main([sheet, out, "--auto", "--min-pixels", "2", "--align", "bottom",
                                        "--hotspot", "bottom"])
            self.assertEqual(code, 0)
            bank = read_bank(out)
            self.assertEqual(len(bank.sprites), 4)
            self.assertEqual({(s.width, s.height, s.hot_x, s.hot_y) for s in bank.sprites}, {(32, 20, 16, 19)})

    def test_auto_errors(self):
        with tempfile.TemporaryDirectory() as d:
            sheet, out = os.path.join(d, "irregular.png"), os.path.join(d, "a.MBK")
            irregular_sheet().save(sheet)
            self.assertEqual(png_to_sprites.main([sheet, out, "--auto", "--cell", "8x8"]), 2)       # one way to cut
            self.assertEqual(png_to_sprites.main([sheet, sheet, out, "--auto"]), 2)                 # one sheet only
            self.assertEqual(png_to_sprites.main([sheet, out, "--auto", "--gap", "0"]), 2)
            with self.assertRaises(SystemExit):                                                     # not a choice
                png_to_sprites.main([sheet, out, "--align", "middle"])
            blank = os.path.join(d, "blank.png")
            Image.new("RGBA", (16, 16), (0, 0, 0, 0)).save(blank)
            self.assertEqual(png_to_sprites.main([blank, out, "--auto"]), 1)                        # nothing found

    def test_separate_files_and_spr_output(self):
        with tempfile.TemporaryDirectory() as d:
            names = []
            for i, colour in enumerate((RED, GREEN)):
                n = os.path.join(d, "f%d.png" % i)
                Image.new("RGB", (16, 16), colour).save(n)
                names.append(n)
            out = os.path.join(d, "a.SPR")
            self.assertEqual(png_to_sprites.main(names + [out, "--colours", "2"]), 0)
            self.assertEqual(open(out, "rb").read(4), bytes.fromhex("19861987"))   # no Lionpoubnk header
            self.assertEqual(len(read_bank(out).sprites), 2)

    def test_palette_from_existing_bank(self):
        with tempfile.TemporaryDirectory() as d:
            first = os.path.join(d, "one.MBK")
            img = os.path.join(d, "x.png")
            Image.new("RGB", (16, 16), RED).save(img)
            png_to_sprites.main([img, first, "--colours", "1"])
            second = os.path.join(d, "two.MBK")
            green = os.path.join(d, "g.png")
            Image.new("RGB", (16, 16), GREEN).save(green)
            self.assertEqual(png_to_sprites.main([green, second, "--palette", first]), 0)
            self.assertEqual(read_bank(second).palette, read_bank(first).palette)

    def test_errors(self):
        with tempfile.TemporaryDirectory() as d:
            img = os.path.join(d, "x.png")
            Image.new("RGB", (16, 16), RED).save(img)
            out = os.path.join(d, "o.MBK")
            self.assertEqual(png_to_sprites.main([img]), 2)                          # no output name
            self.assertEqual(png_to_sprites.main([img, os.path.join(d, "o.txt")]), 2)  # wrong output type
            self.assertEqual(png_to_sprites.main([img, img, out, "--cell", "8x8"]), 2)  # --cell needs one sheet
            self.assertEqual(png_to_sprites.main([os.path.join(d, "nope.png"), out]), 1)
            self.assertEqual(png_to_sprites.main([img, out, "--cell", "64x64"]), 1)    # no cell fits
            self.assertEqual(png_to_sprites.main([img, out, "--hotspot", "middle"]), 1)


if __name__ == "__main__":
    unittest.main()
