"""Tests for ST screens (.NEO / .PI1) and the PNG conversion."""
import glob
import os
import random
import tempfile
import unittest

from PIL import Image

from stos_toolkit import png_convert as pc
from stos_toolkit import png_converter
from stos_toolkit.screen import (HEIGHT, NEO_HEADER, PI1_HEADER, SCREEN_BYTES, WIDTH, Screen,
                                 bitmap_to_pixels, blank_screen, build_neo, build_pi1,
                                 parse_neo, parse_pi1, pixels_to_bitmap, read_screen, write_screen)

SAMPLES = os.environ.get("STOS_SAMPLES") or os.path.expanduser("~/Retro/Atari_ST/hdd/stos/STOS")


def random_screen(seed=1):
    rng = random.Random(seed)
    return Screen([rng.randrange(0x778) & 0x777 for _ in range(16)],
                  [[rng.randrange(16) for _ in range(WIDTH)] for _ in range(HEIGHT)])


class ScreenTests(unittest.TestCase):
    def test_bitmap_layout(self):
        """Pixel (0,0) = colour 1 -> plane 0 of the first word has bit 15 set; the last pixel
        of a row = colour 8 -> plane 3 of the row's last group has bit 0 set."""
        s = blank_screen()
        s.pixels[0][0] = 1
        s.pixels[1][WIDTH - 1] = 8
        data = pixels_to_bitmap(s.pixels)
        self.assertEqual(len(data), SCREEN_BYTES)
        self.assertEqual(data[0:2], b"\x80\x00")
        row1 = 160
        self.assertEqual(data[row1 + 158:row1 + 160], b"\x00\x01")      # plane 3, last group

    def test_bitmap_roundtrip(self):
        s = random_screen()
        self.assertEqual(bitmap_to_pixels(pixels_to_bitmap(s.pixels)), s.pixels)

    def test_neo_and_pi1_sizes_and_roundtrip(self):
        s = random_screen()
        neo, pi1 = build_neo(s), build_pi1(s)
        self.assertEqual(len(neo), NEO_HEADER + SCREEN_BYTES)          # 32128
        self.assertEqual(len(pi1), PI1_HEADER + SCREEN_BYTES)          # 32034
        for parsed in (parse_neo(neo), parse_pi1(pi1)):
            self.assertEqual(parsed.pixels, s.pixels)
            self.assertEqual(parsed.palette, s.palette)
        self.assertEqual(build_neo(parse_neo(neo)), neo)
        self.assertEqual(build_pi1(parse_pi1(pi1)), pi1)

    def test_bad_files(self):
        with self.assertRaises(ValueError):
            parse_neo(b"\x00" * 100)
        with self.assertRaises(ValueError):                              # medium resolution
            parse_pi1(b"\x00\x01" + b"\x00" * (PI1_HEADER + SCREEN_BYTES))
        with self.assertRaises(ValueError):
            pixels_to_bitmap([[0] * WIDTH] * 10)

    def test_file_io_by_extension(self):
        s = random_screen(2)
        with tempfile.TemporaryDirectory() as d:
            for name in ("a.neo", "a.PI1"):
                write_screen(s, os.path.join(d, name))
                self.assertEqual(read_screen(os.path.join(d, name)).pixels, s.pixels)
            with self.assertRaises(ValueError):
                write_screen(s, os.path.join(d, "a.png"))

    def test_real_screens_roundtrip(self):
        """Every real low-res .NEO / .PI1 in the owner's folders is read and written back unchanged."""
        base = os.path.expanduser("~/Retro/Atari_ST")
        files = [f for f in glob.glob(base + "/**/*", recursive=True) if f.lower().endswith((".neo", ".pi1"))] \
            if os.path.isdir(base) else []
        checked = 0
        for path in files:
            data = open(path, "rb").read()
            try:
                screen = parse_neo(data) if path.lower().endswith(".neo") else parse_pi1(data)
            except ValueError:
                continue                  # packed, other resolution: not supported
            with self.subTest(file=os.path.basename(path)):
                rebuilt = build_neo(screen) if path.lower().endswith(".neo") else build_pi1(screen)
                self.assertEqual(rebuilt, data)
            checked += 1
        if not checked:
            self.skipTest("no real screens found")


class ConvertTests(unittest.TestCase):
    def test_fit_modes_give_320x200(self):
        wide = Image.new("RGB", (640, 200), (255, 0, 0))
        tall = Image.new("RGB", (100, 400), (0, 255, 0))
        for mode in pc.FIT_MODES:
            for image in (wide, tall):
                self.assertEqual(pc.fit_image(image, mode).size, (320, 200))

    def test_fit_adds_bars_and_fill_does_not(self):
        tall = Image.new("RGB", (100, 400), (0, 255, 0))
        fit = pc.fit_image(tall, "fit", background=(9, 9, 9))
        self.assertEqual(fit.getpixel((0, 100)), (9, 9, 9))              # left bar
        self.assertEqual(fit.getpixel((160, 100)), (0, 255, 0))
        fill = pc.fit_image(tall, "fill")
        self.assertEqual(fill.getpixel((0, 100)), (0, 255, 0))

    def test_transparency_uses_background(self):
        clear = Image.new("RGBA", (320, 200), (255, 0, 0, 0))
        out = pc.fit_image(clear, "stretch", background=(1, 2, 3))
        self.assertEqual(out.getpixel((5, 5)), (1, 2, 3))

    def test_snap_palette(self):
        pal = pc.snap_palette([(255, 255, 255), (254, 254, 254), (0, 0, 0)])
        self.assertEqual(len(pal), 16)
        self.assertEqual(pal[0], 0x000)                                  # darkest first
        self.assertEqual(pal.count(0x777), 1)                            # near-duplicates merged

    def test_exact_colours_are_kept(self):
        """A picture that only uses ST colours converts without any loss."""
        colours = [(0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 255, 0)]
        image = Image.new("RGB", (320, 200))
        image.putdata([colours[(x // 8 + y // 8) % 4] for y in range(200) for x in range(320)])
        for dither in pc.DITHER_MODES:
            screen = pc.png_to_screen(image, dither=dither)
            self.assertEqual(pc.screen_to_image(screen).tobytes(), image.tobytes())

    def test_only_palette_colours_and_indices(self):
        rng = random.Random(3)
        image = Image.new("RGB", (160, 100))
        image.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256)) for _ in range(160 * 100)])
        for dither in pc.DITHER_MODES:
            for n in (2, 5, 16):
                with self.subTest(dither=dither, colours=n):
                    screen = pc.png_to_screen(image, colours=n, dither=dither)
                    used = {i for row in screen.pixels for i in row}
                    self.assertLessEqual(max(used), n - 1)
                    self.assertEqual(len(screen.palette), 16)

    def test_floyd_keeps_the_average_colour(self):
        """Error diffusion should keep the overall brightness; plain rounding may not."""
        image = Image.new("RGB", (320, 200), (110, 110, 110))            # between two ST greys
        screen = pc.png_to_screen(image, palette=[0x000, 0x333, 0x444] + [0] * 13, dither="floyd")
        rgb = pc.screen_to_image(screen)
        mean = sum(rgb.convert("L").tobytes()) / (320 * 200)
        self.assertAlmostEqual(mean, 110, delta=3)

    def test_include_forces_colours_into_the_palette(self):
        """A colour given with include is always part of the palette, even if it covers almost nothing."""
        rng = random.Random(5)
        image = Image.new("RGB", (320, 200))
        image.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256)) for _ in range(320 * 200)])
        image.putpixel((10, 10), (255, 255, 255))
        for n in (3, 8, 16):
            forced = pc.auto_palette(image, n, include=[(255, 255, 255), (0, 0, 0)])
            self.assertIn(0x777, forced)
            self.assertIn(0x000, forced)
        with self.assertRaises(ValueError):
            pc.auto_palette(image, 1, include=[(255, 255, 255)])      # nothing left for the picture

    def test_palette_from_file(self):
        s = random_screen(4)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.neo")
            write_screen(s, path)
            self.assertEqual(pc.palette_from_file(path), s.palette)
            rgb_png = os.path.join(d, "x.png")
            Image.new("RGB", (4, 4)).save(rgb_png)
            with self.assertRaises(ValueError):
                pc.palette_from_file(rgb_png)

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            pc.fit_image(Image.new("RGB", (4, 4)), "zoom")
        with self.assertRaises(ValueError):
            pc.auto_palette(Image.new("RGB", (4, 4)), 17)
        with self.assertRaises(ValueError):
            pc.map_to_palette(Image.new("RGB", (4, 4)), [0] * 16, "blur")


class CommandLineTests(unittest.TestCase):
    def test_convert_and_preview(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.png")
            Image.new("RGB", (64, 64), (200, 30, 30)).save(src)
            out, preview = os.path.join(d, "out.neo"), os.path.join(d, "prev.png")
            self.assertEqual(png_converter.main([src, out, "--dither", "none", "--preview", preview]), 0)
            self.assertEqual(os.path.getsize(out), 32128)
            self.assertEqual(Image.open(preview).size, (320, 200))
            pi1 = os.path.join(d, "out.pi1")
            self.assertEqual(png_converter.main([src, pi1, "--colours", "4", "--fit", "fill"]), 0)
            self.assertEqual(os.path.getsize(pi1), 32034)

    def test_errors_return_codes(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(png_converter.main([os.path.join(d, "missing.png"), os.path.join(d, "o.neo")]), 1)
            src = os.path.join(d, "in.png")
            Image.new("RGB", (8, 8)).save(src)
            self.assertEqual(png_converter.main([src, os.path.join(d, "o.txt")]), 1)       # unknown type
            self.assertEqual(png_converter.main([src, os.path.join(d, "o.neo"), "--colours", "0"]), 2)


if __name__ == "__main__":
    unittest.main()
