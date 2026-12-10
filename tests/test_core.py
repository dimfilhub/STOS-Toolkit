"""Tests for the core library.  Run from the project root with:
    PYTHONPATH=src python3 -m unittest discover -s tests -v
Real sample banks are read from your own STOS folder (nothing is copied or changed).
The folder is $STOS_SAMPLES, else ~/Retro/Atari_ST/hdd/stos/STOS; tests that need
real banks are skipped when there are none.
"""
import os
import random
import unittest

from stos_toolkit.mbk import build_bank, parse_bank
from stos_toolkit.palette import palette_to_rgb, rgb_to_st, st_to_rgb
from stos_toolkit.planar import chunky_to_planar, planar_to_chunky

SAMPLES = os.environ.get("STOS_SAMPLES") or os.path.expanduser("~/Retro/Atari_ST/hdd/stos/STOS")


def sample_files():
    """Yield (path, bytes) for every .MBK / .SPR under the sample folder that is a sprite bank."""
    for folder, _, files in os.walk(SAMPLES):
        for file in sorted(files):
            if not file.upper().endswith((".MBK", ".SPR")):
                continue
            name = os.path.join(folder, file)
            with open(name, "rb") as f:
                data = f.read()
            if data[:10] == b"Lionpoubnk":
                # bank number 1 = sprites (word at offset 12)
                if data[12:14] != b"\x00\x01":
                    continue
                if data[0x12:0x16] != bytes.fromhex("19861987"):
                    continue
            elif data[:4] != bytes.fromhex("19861987"):
                continue
            yield name, data


class PlanarTests(unittest.TestCase):
    def test_roundtrip_random(self):
        rng = random.Random(1)
        for _ in range(200):
            pixels = [rng.randrange(16) for _ in range(16)]
            self.assertEqual(planar_to_chunky(chunky_to_planar(pixels)), pixels)

    def test_known_values(self):
        # leftmost pixel colour 1 -> only plane 0 has bit 15 set
        self.assertEqual(chunky_to_planar([1] + [0] * 15), [0x8000, 0, 0, 0])
        # rightmost pixel colour 8 -> only plane 3 has bit 0 set
        self.assertEqual(chunky_to_planar([0] * 15 + [8]), [0, 0, 0, 1])

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            chunky_to_planar([16] + [0] * 15)
        with self.assertRaises(ValueError):
            chunky_to_planar([0] * 15)


class PaletteTests(unittest.TestCase):
    def test_st_to_rgb(self):
        self.assertEqual(st_to_rgb(0x000), (0, 0, 0))
        self.assertEqual(st_to_rgb(0x777), (255, 255, 255))
        self.assertEqual(st_to_rgb(0x700), (255, 0, 0))

    def test_snap(self):
        self.assertEqual(rgb_to_st(255, 255, 255), 0x777)
        self.assertEqual(rgb_to_st(0, 0, 0), 0x000)
        self.assertEqual(rgb_to_st(128, 0, 255), 0x407)

    def test_roundtrip_all_512(self):
        for word in [(r << 8) | (g << 4) | b for r in range(8) for g in range(8) for b in range(8)]:
            self.assertEqual(rgb_to_st(*st_to_rgb(word)), word)

    def test_list(self):
        self.assertEqual(len(palette_to_rgb([0] * 16)), 16)


@unittest.skipUnless(any(True for _ in sample_files()), "no sample banks: set STOS_SAMPLES to a STOS folder")
class BankTests(unittest.TestCase):
    def test_have_samples(self):
        self.assertGreater(len(list(sample_files())), 10, "fewer than 10 sample banks in " + SAMPLES)

    def test_roundtrip_bytes(self):
        """Read every real sprite bank and write it back: bytes must be identical."""
        for name, data in sample_files():
            with self.subTest(name=name):
                self.assertEqual(build_bank(parse_bank(data)), data)

    def test_edit_changes_output(self):
        name, data = next(iter(sample_files()))
        bank = parse_bank(data)
        spr = bank.sprites[0]
        spr.pixels[0][0] = (spr.pixels[0][0] + 1) % 16
        self.assertNotEqual(build_bank(bank), data)
        # and the edit survives a second read
        again = parse_bank(build_bank(bank))
        self.assertEqual(again.sprites[0].pixels[0][0], spr.pixels[0][0])

    def test_not_a_bank(self):
        with self.assertRaises(ValueError):
            parse_bank(b"Lionpoubnk" + bytes(50))


if __name__ == "__main__":
    unittest.main()
