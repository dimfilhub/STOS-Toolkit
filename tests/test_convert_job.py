"""Tests for the shared conversion settings and functions."""
import os
import tempfile
import unittest

from PIL import Image

from stos_toolkit import convert_job as cj
from stos_toolkit.mbk import read_bank
from stos_toolkit.screen import read_screen

RED, GREEN, MAGENTA = (255, 0, 0), (0, 255, 0), (255, 0, 255)


def sheet():
    """Two 16x16 cells on magenta (no alpha), margin 1, spacing 1."""
    img = Image.new("RGB", (35, 18), MAGENTA)
    for x in range(1, 17):
        for y in range(1, 17):
            img.putpixel((x, y), RED)
    for x in range(18, 34):
        for y in range(1, 17):
            img.putpixel((x, y), GREEN)
    return img


class JobTests(unittest.TestCase):
    def test_screen_defaults_and_options(self):
        screen = cj.convert_screen(sheet(), cj.ScreenSettings())
        self.assertEqual((len(screen.pixels), len(screen.pixels[0])), (200, 320))
        forced = cj.convert_screen(sheet(), cj.ScreenSettings(colours=4, include=[(255, 255, 255)]))
        self.assertIn(0x777, forced.palette)
        with self.assertRaises(ValueError):
            cj.convert_screen(sheet(), cj.ScreenSettings(colours=17))

    def test_screen_palette_from_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.neo")
            cj.save_screen(cj.convert_screen(sheet(), cj.ScreenSettings()), path)
            screen = cj.convert_screen(sheet(), cj.ScreenSettings(palette_file=path))
            self.assertEqual(screen.palette, read_screen(path).palette)

    def test_sprites_whole_picture_and_grid(self):
        one = cj.convert_sprites(Image.new("RGBA", (20, 10), RED + (255,)), cj.SpriteSettings())
        self.assertEqual((len(one.sprites), one.sprites[0].width), (1, 32))      # padded to 32
        grid = cj.convert_sprites(sheet(), cj.SpriteSettings(grid=True, cell=(16, 16), margin=1, spacing=1,
                                                             transparent=MAGENTA, hotspot="bottom"))
        self.assertEqual(len(grid.sprites), 2)
        self.assertEqual((grid.sprites[0].hot_x, grid.sprites[0].hot_y), (8, 15))
        self.assertEqual(grid.palette[0], 0x000)                                  # colour 0 = black
        no_zero = cj.convert_sprites(sheet(), cj.SpriteSettings(grid=True, cell=(16, 16), margin=1, spacing=1,
                                                                transparent=MAGENTA, colour0=None))
        self.assertNotEqual(no_zero.palette[0], 0x000)

    def test_palette_line(self):
        self.assertEqual(cj.palette_line([0x000, 0x777, 0x0A0 & 0x777]), "PALETTE $000,$777,$020")

    def test_save_sprite_bank_types(self):
        bank = cj.convert_sprites(Image.new("RGBA", (16, 16), RED + (255,)), cj.SpriteSettings())
        with tempfile.TemporaryDirectory() as d:
            mbk, spr = os.path.join(d, "a.MBK"), os.path.join(d, "a.SPR")
            cj.save_sprite_bank(bank, mbk)
            self.assertEqual(open(mbk, "rb").read(10), b"Lionpoubnk")
            cj.save_sprite_bank(bank, spr)
            self.assertEqual(open(spr, "rb").read(4), bytes.fromhex("19861987"))
            self.assertEqual(len(read_bank(spr).sprites), 1)


if __name__ == "__main__":
    unittest.main()
