"""Tests for STOS packed pictures (the 0x06071963 format, .PAC files)."""
import glob
import os
import random
import struct
import tempfile
import unittest

from PIL import Image

from stos_toolkit import packed, screen_to_png
from stos_toolkit.screen import HEIGHT, WIDTH, Screen, build_packed, parse_packed, read_screen, write_screen

SAMPLES = os.environ.get("STOS_SAMPLES") or os.path.expanduser("~/Retro/Atari_ST/hdd/stos/STOS")
# folder with real .PAC files (the default is a game folder of the owner; tests skip when it is not there)
PACS = os.environ.get("STOS_PACS") or os.path.expanduser("~/Retro/Atari_ST/hdd/AtariRW_HD/Games/R/RANX_GX/FILES")


def random_picture(width_words, height, resolution=0, seed=1, runs=True):
    rng = random.Random(seed)
    nplanes = packed.PLANES_FOR_RESOLUTION[resolution]
    wb = width_words * 2
    planes = []
    for _ in range(nplanes):
        plane = bytearray(wb * height)
        for i in range(len(plane)):
            # mostly runs of equal bytes (like real pictures), some noise
            plane[i] = plane[i - 1] if runs and i and rng.random() < 0.7 else rng.randrange(256)
        planes.append(plane)
    return packed.PackedPicture(resolution, width_words, height, planes, [rng.randrange(0x778) for _ in range(16)])


class StreamTests(unittest.TestCase):
    def test_roundtrip_many_shapes(self):
        for width_words, height, resolution in ((20, 200, 0), (7, 17, 0), (10, 22, 1), (29, 258, 2), (1, 1, 0)):
            for lines in packed.LUMP_HEIGHTS:
                if height % lines:
                    continue
                with self.subTest(size=(width_words, height), res=resolution, lump=lines):
                    pic = random_picture(width_words, height, resolution)
                    again = packed.unpack(packed.pack_with(pic, lines))
                    self.assertEqual(again.planes, pic.planes)
                    self.assertEqual((again.width_words, again.height, again.resolution), (width_words, height, resolution))
                    self.assertEqual(again.lump_lines, lines)
                    self.assertEqual(again.palette, pic.palette)

    def test_streams_roundtrip_edge_cases(self):
        for stream in (b"\x00" * 64, b"\xff" * 64, bytes(range(64)), b"\x00" + b"\x07" * 63, bytes([1]) * 8):
            pic, rle, pts = packed.encode_streams(stream)
            out, used_pic, used_rle, _ = packed.decode_streams(pic, rle, pts + b"\x00", len(stream))
            self.assertEqual(out, stream)
            self.assertEqual(used_pic, len(pic))
            # the encoder adds one imaginary look-ahead RLE byte that the decoder never needs to read
            self.assertIn(used_rle, (len(rle), len(rle) - 1))

    def test_first_byte_not_zero_is_flagged_as_changed(self):
        """The compactor starts from an imaginary previous byte 0: a first byte 0x55 is stored after the seed 0."""
        pic, rle, pts = packed.encode_streams(b"\x55" * 16)
        self.assertEqual(pic, b"\x00\x55")
        self.assertEqual(rle[0], 0)                    # the imaginary previous RLE byte
        self.assertEqual(rle[1], 0x80)                 # first flag set, the other 7 flags of byte 1 are 0

    def test_pack_chooses_a_small_valid_lump_height(self):
        # vertical stripes (every line the same): long vertical runs, so the tallest lumps must win
        columns = [0xaa if x % 2 else 0x55 for x in range(40)]
        planes = [bytearray(columns * 200) for _ in range(4)]
        pic = packed.PackedPicture(0, 20, 200, planes, [0] * 16)
        data = packed.pack(pic)
        self.assertEqual(packed.unpack(data).planes, planes)
        self.assertEqual(packed.unpack(data).lump_lines, 40)
        self.assertLess(len(data), len(packed.pack_with(pic, 1)))

    def test_pixels_and_planes(self):
        rows = [[(x + y) % 16 for x in range(32)] for y in range(4)]
        pic = packed.picture_from_pixels(rows, [0] * 16)
        self.assertEqual(pic.pixels(), rows)
        self.assertEqual((pic.width, pic.height, len(pic.planes)), (32, 4, 4))
        with self.assertRaises(packed.PackedError):
            packed.planes_from_pixels([[0] * 20], 4)       # not a multiple of 16 wide

    def test_unreadable_data(self):
        good = packed.pack(random_picture(4, 8))
        for bad in (b"", b"nothing here" * 10, good[:50], good[:len(good) - 40]):
            with self.assertRaises(packed.PackedError):
                packed.unpack(bad)
        header = bytearray(good)
        struct.pack_into(">H", header, 4, 7)               # unknown resolution
        with self.assertRaises(packed.PackedError):
            packed.unpack(bytes(header))
        struct.pack_into(">LL", header, 20, 100000, 200000)  # offsets outside the file
        struct.pack_into(">H", header, 4, 0)
        with self.assertRaises(packed.PackedError):
            packed.unpack(bytes(header))

    def test_unknown_header_fields_are_kept(self):
        pic = random_picture(4, 8)
        pic.extra = {"words": (0, 5, 0x9a, 4, 0, 0, 0, 2), "reserved": bytes(range(10))}
        data = packed.pack_with(pic, 2)
        self.assertEqual(struct.unpack_from(">8H", data, 4), (0, 5, 0x9a, 4, 4, 0, 2, 2))
        self.assertEqual(data[28:38], bytes(range(10)))


class BankFileTests(unittest.TestCase):
    def test_bank_file_layout(self):
        picture = packed.pack(random_picture(4, 8))
        bank = packed.build_bank_file(picture, bank_number=5)
        self.assertEqual(bank[:10], b"Lionpoubnk")
        self.assertEqual(bank[10:14], bytes([0, 0, 0, 5]))
        self.assertEqual(bank[14], 0x81)
        length = int.from_bytes(bank[15:18], "big")
        self.assertEqual(length, len(bank) - 18)
        self.assertEqual(length % 256, 0)                      # padded to a multiple of 256
        self.assertEqual(bank[18:18 + len(picture)], picture)
        self.assertEqual(packed.unpack(bank).pixels(), packed.unpack(picture).pixels())   # reads straight from a bank
        with self.assertRaises(packed.PackedError):
            packed.build_bank_file(picture, 0)

    def test_screen_as_mbk(self):
        rng = random.Random(3)
        screen = Screen([rng.randrange(0x778) for _ in range(16)],
                        [[rng.randrange(16) if rng.random() < 0.2 else 1 for _ in range(WIDTH)] for _ in range(HEIGHT)])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "s.MBK")
            write_screen(screen, path)
            self.assertEqual(read_screen(path).pixels, screen.pixels)
            self.assertEqual(open(path, "rb").read(10), b"Lionpoubnk")

    def test_real_picture_banks_are_rebuilt_identically(self):
        """Every real STOS picture bank (bank 5, flags 0x81): our header, picture and length match."""
        checked = 0
        for path in sorted(glob.glob(os.path.join(SAMPLES, "**", "*.MBK"), recursive=True)):
            data = open(path, "rb").read()
            if data[:10] != b"Lionpoubnk" or data[18:22] != packed.MAGIC or data[14] != 0x81:
                continue
            try:
                pic = packed.unpack(data, 18)
            except packed.PackedError:
                continue
            with self.subTest(file=os.path.basename(path)):
                picture = packed.pack_with(pic, pic.lump_lines)
                mine = packed.build_bank_file(picture, int.from_bytes(data[10:14], "big"))
                self.assertEqual(mine[:18], data[:18])
                self.assertEqual(mine[18:17 + len(picture)], data[18:17 + len(picture)])   # the picture, minus its last unused byte
                self.assertEqual(len(mine), len(data))
            checked += 1
        if not checked:
            self.skipTest("no real picture banks found in the STOS folder")


class ScreenFileTests(unittest.TestCase):
    def full_screen(self):
        rng = random.Random(7)
        rows = [[rng.randrange(16) if rng.random() < 0.2 else 3 for _ in range(WIDTH)] for _ in range(HEIGHT)]
        return Screen([rng.randrange(0x778) for _ in range(16)], rows)

    def test_screen_to_pac_and_back(self):
        screen = self.full_screen()
        again = parse_packed(build_packed(screen))
        self.assertEqual(again.pixels, screen.pixels)
        self.assertEqual(again.palette, screen.palette)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.PAC")
            write_screen(screen, path)
            self.assertEqual(read_screen(path).pixels, screen.pixels)

    def test_only_full_screens_become_screens(self):
        small = packed.pack(random_picture(4, 8))
        with self.assertRaises(ValueError):
            parse_packed(small)
        with self.assertRaises(ValueError):
            parse_packed(b"garbage")

    def test_converter_command_writes_pac(self):
        from stos_toolkit import png_converter
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.png")
            Image.new("RGB", (64, 64), (200, 30, 30)).save(src)
            out = os.path.join(d, "out.pac")
            self.assertEqual(png_converter.main([src, out, "--dither", "none"]), 0)
            screen = read_screen(out)
            self.assertEqual((len(screen.pixels), len(screen.pixels[0])), (HEIGHT, WIDTH))
            self.assertLess(os.path.getsize(out), 32000)       # packed: much smaller than a raw screen

    def test_screen_to_png_tool(self):
        with tempfile.TemporaryDirectory() as d:
            pac = os.path.join(d, "a.pac")
            with open(pac, "wb") as f:
                f.write(packed.pack(random_picture(4, 8)))
            png = os.path.join(d, "a.png")
            self.assertEqual(screen_to_png.main([pac, png, "--scale", "2"]), 0)
            self.assertEqual(Image.open(png).size, (128, 16))
            self.assertEqual(screen_to_png.main([os.path.join(d, "missing.pac"), png]), 1)
            self.assertEqual(screen_to_png.main([png, png]), 1)        # a png is not an ST picture
            self.assertEqual(screen_to_png.main([pac, png, "--scale", "0"]), 2)

    def test_mono_pictures_are_black_on_white(self):
        image = screen_to_png.picture_to_image([[0, 1], [1, 0]], [0xFFFF] * 16, resolution=2)
        self.assertEqual((image.getpixel((0, 0)), image.getpixel((1, 0))), ((255, 255, 255), (0, 0, 0)))


class RealFileTests(unittest.TestCase):
    """Against real packed pictures from the owner's disks (skipped when they are not there)."""

    def test_pac_files_unpack_and_repack_identically(self):
        files = sorted(glob.glob(os.path.join(PACS, "*.PAC")))
        if not files:
            self.skipTest("no real .PAC files found (set STOS_PACS)")
        checked = 0
        for path in files:
            data = open(path, "rb").read()
            try:
                pic = packed.unpack(data)
            except packed.PackedError:
                continue                      # not every .PAC is a STOS picture
            with self.subTest(file=os.path.basename(path)):
                again = packed.pack_with(pic, pic.lump_lines)
                # the original compactor ends the file with one byte that is never used: ignore that byte
                self.assertEqual(len(again), len(data))
                self.assertEqual(again[:-1], data[:-1])
            checked += 1
        self.assertGreater(checked, 3)

    def test_compiler_pictures(self):
        low = os.path.join(SAMPLES, "COMPILER", "PICLOW.MBK")
        if not os.path.exists(low):
            self.skipTest("PICLOW.MBK not found in the STOS folder")
        pic = packed.unpack(open(low, "rb").read())
        self.assertEqual((pic.resolution, pic.width, pic.height), (0, 240, 130))
        self.assertEqual(len(pic.pixels()), 130)
        high = packed.unpack(open(os.path.join(SAMPLES, "COMPILER", "PICHI.MBK"), "rb").read())
        self.assertEqual((high.resolution, len(high.planes)), (2, 1))


if __name__ == "__main__":
    unittest.main()
