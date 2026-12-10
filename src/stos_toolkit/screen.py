"""Atari ST low-resolution screens (320x200, 16 colours) and the .NEO / .PI1 file formats.

Screen memory is 32000 bytes: 200 rows of 160 bytes.  Each row is 20 groups of
16 pixels, and each group is 4 words (one per bit plane, plane 0 first), exactly
what planar.py converts.

.NEO (NEOchrome): 128-byte header + 32000 bytes.
    0  word  flag (0)            2  word  resolution (0 = low)
    4  16 words  palette         36 12 bytes  file name ("        .   ")
    48 word  colour animation limits   50 word  speed/direction   52 word  steps
    54 word  x offset            56 word  y offset
    58 word  width               60 word  height
    62 .. 127  reserved
.PI1 (DEGAS): word resolution (0 = low), 16 words palette, then 32000 bytes
    (some files have extra colour-animation data after the pixels: 32034 bytes
    is the normal size, 32066 with animation data).

Anything we do not change (NEO header fields, trailing animation data) is kept
as raw bytes, so reading and writing a file unchanged gives the same bytes.
"""
import struct
from dataclasses import dataclass

from . import packed
from .planar import chunky_to_planar, planar_to_chunky

WIDTH, HEIGHT = 320, 200
ROW_BYTES = WIDTH // 16 * 8            # 20 groups x 4 words x 2 bytes = 160
SCREEN_BYTES = ROW_BYTES * HEIGHT      # 32000
NEO_HEADER = 128
PI1_HEADER = 34


@dataclass
class Screen:
    palette: list                 # 16 ST colour words 0x0RGB
    pixels: list                  # HEIGHT rows of WIDTH colour indices 0..15
    neo_header: bytes | None = None    # raw 128-byte NEO header (None = make a standard one)
    trailer: bytes = b""               # raw bytes after the pixels (PI1 animation data)
    pi1_resolution: int = 0            # raw first word of a .PI1 (some tools set extra bits)


def blank_screen():
    return Screen([0] * 16, [[0] * WIDTH for _ in range(HEIGHT)])


def pixels_to_bitmap(pixels):
    """200 rows of 320 indices -> 32000 bytes of ST screen memory."""
    if len(pixels) != HEIGHT or any(len(row) != WIDTH for row in pixels):
        raise ValueError("a screen must be %dx%d pixels" % (WIDTH, HEIGHT))
    words = []
    for row in pixels:
        for x in range(0, WIDTH, 16):
            words += chunky_to_planar(row[x:x + 16])
    return struct.pack(">%dH" % len(words), *words)


def bitmap_to_pixels(data):
    """32000 bytes of ST screen memory -> 200 rows of 320 indices."""
    if len(data) < SCREEN_BYTES:
        raise ValueError("screen data too short (%d bytes)" % len(data))
    words = struct.unpack(">%dH" % (SCREEN_BYTES // 2), data[:SCREEN_BYTES])
    pixels, pos = [], 0
    for _ in range(HEIGHT):
        row = []
        for _ in range(WIDTH // 16):
            row += planar_to_chunky(words[pos:pos + 4])
            pos += 4
        pixels.append(row)
    return pixels


def _check_low_res(resolution):
    if resolution & 3 != 0:
        raise ValueError("only low resolution (320x200, 16 colours) is supported, "
                         "this file has resolution %d" % (resolution & 3))


def parse_neo(data):
    if len(data) < NEO_HEADER + SCREEN_BYTES:
        raise ValueError("not a .NEO file (too short: %d bytes)" % len(data))
    _check_low_res(struct.unpack_from(">H", data, 2)[0])
    palette = list(struct.unpack_from(">16H", data, 4))     # raw words (STE bit kept)
    pixels = bitmap_to_pixels(data[NEO_HEADER:])
    return Screen(palette, pixels, bytes(data[:NEO_HEADER]), bytes(data[NEO_HEADER + SCREEN_BYTES:]))


def build_neo(screen, name=""):
    header = bytearray(screen.neo_header if screen.neo_header else _standard_neo_header(name))
    struct.pack_into(">16H", header, 4, *screen.palette)
    return bytes(header) + pixels_to_bitmap(screen.pixels) + screen.trailer


def _standard_neo_header(name):
    """A header like NEOchrome writes: low res, no colour animation, full-screen size."""
    file_name = (name.upper()[:12] if name else "        .   ").ljust(12).encode("ascii", "replace")
    header = struct.pack(">HH16H", 0, 0, *([0] * 16)) + file_name
    header += struct.pack(">7H", 0, 0, 0, 0, 0, WIDTH, HEIGHT)
    return header.ljust(NEO_HEADER, b"\x00")


def parse_pi1(data):
    if len(data) < PI1_HEADER + SCREEN_BYTES:
        raise ValueError("not a .PI1 file (too short: %d bytes)" % len(data))
    _check_low_res(struct.unpack_from(">H", data, 0)[0])
    palette = list(struct.unpack_from(">16H", data, 2))     # raw words (STE bit kept)
    pixels = bitmap_to_pixels(data[PI1_HEADER:])
    return Screen(palette, pixels, None, bytes(data[PI1_HEADER + SCREEN_BYTES:]),
                  struct.unpack_from(">H", data, 0)[0])


def build_pi1(screen):
    return (struct.pack(">H16H", screen.pi1_resolution, *screen.palette) +
            pixels_to_bitmap(screen.pixels) + screen.trailer)


def parse_packed(data):
    """A STOS packed picture (.PAC, or a bank file) that is a full low-res screen -> Screen."""
    try:
        pic = packed.unpack(data)
    except packed.PackedError as exc:
        raise ValueError(str(exc))
    if (pic.resolution, pic.width, pic.height) != (0, WIDTH, HEIGHT):
        raise ValueError("this packed picture is %dx%d (resolution %d), not a 320x200 low-res screen"
                         % (pic.width, pic.height, pic.resolution))
    return Screen(list(pic.palette), pic.pixels())


def build_packed(screen):
    """Screen -> bytes of a STOS packed picture (.PAC file)."""
    return packed.pack(packed.picture_from_pixels(screen.pixels, screen.palette))


SCREEN_TYPES = "use .neo, .pi1, .pac or .mbk"


def read_screen(path):
    """Read a .NEO, .PI1, .PAC (STOS packed) or .MBK (bank with a packed picture) file (chosen by the extension)."""
    with open(path, "rb") as f:
        data = f.read()
    ext = path.lower().rsplit(".", 1)[-1]
    if ext == "neo":
        return parse_neo(data)
    if ext == "pi1":
        return parse_pi1(data)
    if ext in ("pac", "mbk"):
        return parse_packed(data)
    raise ValueError("unknown screen file type: .%s (%s)" % (ext, SCREEN_TYPES))


def screen_bytes(screen, ext):
    """Screen -> the bytes of a file of this type (ext: 'neo', 'pi1', 'pac' or 'mbk', without the dot)."""
    ext = ext.lower().lstrip(".")
    if ext == "neo":
        return build_neo(screen)
    if ext == "pi1":
        return build_pi1(screen)
    if ext == "pac":
        return build_packed(screen)
    if ext == "mbk":                      # a STOS bank file (bank 5) that holds the packed screen
        return packed.build_bank_file(build_packed(screen))
    raise ValueError("unknown screen file type: .%s (%s)" % (ext, SCREEN_TYPES))


def write_screen(screen, path):
    data = screen_bytes(screen, path.rsplit(".", 1)[-1])
    with open(path, "wb") as f:
        f.write(data)
