"""Reader and writer for STOS sprite banks (.MBK bank 1 and plain .SPR files).

The format is described in docs/mbk-format.md.  Anything we do not understand
yet (icons, mouse pointers, padding, header flags) is kept as raw bytes, so
that reading a file and writing it back gives exactly the same bytes.
"""
import struct
from dataclasses import dataclass, field

from .planar import chunky_to_planar, planar_to_chunky

MBK_ID = b"Lionpoubnk"        # first 10 bytes of every .MBK file
MBK_HEADER_SIZE = 0x12        # ID + bank number + flags + length
SPRITE_MAGIC = bytes.fromhex("19861987")
PALT_TAG = b"PALT"


@dataclass
class Sprite:
    """One sprite.  Width is always a multiple of 16 pixels."""
    width_words: int          # width in 16-pixel words
    height: int               # height in rows
    hot_x: int = 0
    hot_y: int = 0
    # pixels[y][x] = colour index 0..15 (kept even under transparent pixels,
    # so that files round-trip byte for byte)
    pixels: list = field(default_factory=list)
    # transparent[y][x] = True if the pixel is not drawn
    transparent: list = field(default_factory=list)

    @property
    def width(self):
        return self.width_words * 16


@dataclass
class SpriteBank:
    sprites: list
    palette: list | None          # 16 ST colour words, or None (mouse .SPR files)
    mbk_header: bytes | None      # the 18-byte "Lionpoubnk" header, or None for .SPR
    icon_gap: int                 # offset3 - offset2 (size of the icon section)
    counts: tuple                 # (n_sprites, n_icons, n_pointers)
    rest: bytes                   # everything after the sprite section, kept raw


def _decode_sprite(data, base, w, h, hot_x, hot_y):
    """Decode one sprite whose data starts at byte `base`."""
    def word(n):
        return struct.unpack_from(">H", data, base + 2 * n)[0]

    pixels, transparent = [], []
    for y in range(h):
        row_pixels, row_trans = [], []
        for col in range(w):
            mask = word(y * w + col)                       # mask block first
            planes = [word(h * w + (y * w + col) * 4 + p) for p in range(4)]
            row_pixels += planar_to_chunky(planes)
            row_trans += [bool((mask >> (15 - x)) & 1) for x in range(16)]
        pixels.append(row_pixels)
        transparent.append(row_trans)
    return Sprite(w, h, hot_x, hot_y, pixels, transparent)


def _encode_sprite(sprite):
    """Sprite -> bytes (mask block, then interleaved colour words)."""
    w, h = sprite.width_words, sprite.height
    mask_words, colour_words = [], []
    for y in range(h):
        for col in range(w):
            x0 = col * 16
            mask = 0
            for x in range(16):
                if sprite.transparent[y][x0 + x]:
                    mask |= 1 << (15 - x)
            mask_words.append(mask)
            colour_words += chunky_to_planar(sprite.pixels[y][x0:x0 + 16])
    words = mask_words + colour_words
    return struct.pack(">%dH" % len(words), *words)


def parse_bank(data):
    """bytes of a .MBK / .SPR file -> SpriteBank."""
    if data[:10] == MBK_ID:
        b = MBK_HEADER_SIZE
        header = data[:b]
    else:
        b = 0
        header = None
    if data[b:b + 4] != SPRITE_MAGIC:
        raise ValueError("not a sprite bank (magic 19861987 not found)")

    o1, o2, o3 = struct.unpack_from(">3I", data, b + 4)
    counts = struct.unpack_from(">3H", data, b + 16)
    n = counts[0]
    table = b + 22
    if o1 != 0x12:
        raise ValueError("unexpected sprite section offset 0x%x" % o1)

    # palette chunk ("PALT" + 16 words) sits right after the table, if present
    palette = None
    palt_at = table + 8 * n
    if data[palt_at:palt_at + 4] == PALT_TAG:
        palette = list(struct.unpack_from(">16H", data, palt_at + 4))

    sprites = []
    for i in range(n):
        off, w, h, hx, hy = struct.unpack_from(">IBBBB", data, table + 8 * i)
        sprites.append(_decode_sprite(data, table + off, w, h, hx, hy))

    section_end = b + 4 + o2
    return SpriteBank(sprites, palette, header, o3 - o2, counts,
                      data[section_end:])


def build_bank(bank):
    """SpriteBank -> bytes (the inverse of parse_bank)."""
    n = len(bank.sprites)
    palt = b""
    if bank.palette is not None:
        palt = PALT_TAG + struct.pack(">16H", *bank.palette)

    # sprite table + data; offsets are relative to the start of the table
    pos = 8 * n + len(palt)
    table, blobs = b"", []
    for s in bank.sprites:
        blob = _encode_sprite(s)
        table += struct.pack(">IBBBB", pos, s.width_words, s.height, s.hot_x, s.hot_y)
        blobs.append(blob)
        pos += len(blob)

    o1 = 0x12
    o2 = 0x12 + pos                    # end of the sprite section
    o3 = o2 + bank.icon_gap
    counts = (n, bank.counts[1], bank.counts[2])
    body = (SPRITE_MAGIC + struct.pack(">3I", o1, o2, o3) +
            struct.pack(">3H", *counts) + table + palt + b"".join(blobs) +
            bank.rest)
    header = bank.mbk_header
    if header is not None:
        header = _fix_header_length(header, len(body))
    return (header or b"") + body


def make_mbk_header(bank_number=1, flags=0x81, length=0):
    """Build the 18-byte MBK header for a new file.

    Layout (see docs/mbk-format.md): ID, 4-byte bank number, 1 flags byte,
    3-byte length.  Flags 0x81 is what real sprite banks use.
    """
    return (MBK_ID + struct.pack(">I", bank_number) + bytes([flags]) +
            length.to_bytes(3, "big"))


def _fix_header_length(header, body_len):
    """Keep the header's length field in step with the real body size.

    Real files store the body length, often rounded up to a multiple of 256.
    If the old value still fits (body_len <= old < body_len + 256) we keep it,
    so unchanged files stay byte-identical.  Otherwise we write the size
    rounded up to 256.  (UNVERIFIED in STOS itself: test saved banks in Hatari.)
    """
    old = int.from_bytes(header[15:18], "big")
    if body_len <= old < body_len + 256:
        return header
    new = (body_len + 255) // 256 * 256
    return header[:15] + new.to_bytes(3, "big")


def read_bank(path):
    with open(path, "rb") as f:
        return parse_bank(f.read())


def write_bank(bank, path):
    with open(path, "wb") as f:
        f.write(build_bank(bank))
