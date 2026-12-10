"""STOS packed pictures ("compacted screens", the 0x06071963 format, .PAC files).

The format is the one of AMOS "Pac.Pic." (same author, François Lionet): a run-length coder that first
re-orders the picture so that vertical runs of equal bytes are long.  See docs/packed-screens.md.

Layout of a packed picture (all numbers big-endian, offsets counted from the start of the 06071963 magic):
    0   long   magic 0x06071963
    4   word   resolution (0 = low 4 planes, 1 = medium 2 planes, 2 = high 1 plane)
    6   word   (kept as it is; unknown meaning)
    8   word   (kept as it is; unknown meaning)
    10  word   width of the picture in 16-pixel words
    12  word   number of lump rows
    14  word   (kept as it is; unknown meaning)
    16  word   lines per lump           (height in lines = lump rows * lines per lump)
    18  word   (kept as it is; unknown meaning)
    20  long   offset of the RLE stream
    24  long   offset of the POINTS stream
    28  10 bytes (zeros in all files seen; kept as they are)
    38  16 words palette
    70  PICDATA ... RLE stream ... POINTS stream

How the three streams give the picture bytes (a "picture byte" is 8 pixels of one bit plane):
  * RLE stream: one bit per picture byte, most significant bit first.  1 = take the next byte from PICDATA,
    0 = repeat the previous picture byte.
  * The RLE stream itself is stored compressed: it is cut in bytes, and the POINTS stream has one bit per
    RLE byte (again most significant bit first).  1 = the next byte of the stored RLE stream, 0 = same as the
    previous RLE byte.  (The first POINTS bit belongs to the first RLE byte.)
  * Order of the picture bytes: for each bit plane (plane 0 first), for each lump row (top to bottom),
    for each byte column (left to right), the bytes of that column inside the lump from top to bottom.
"""
import struct
from dataclasses import dataclass, field

MAGIC = bytes.fromhex("06071963")
HEADER_SIZE = 70                      # magic + fields + 10 reserved bytes + 16 palette words
PLANES_FOR_RESOLUTION = {0: 4, 1: 2, 2: 1}
LUMP_HEIGHTS = (1, 2, 4, 5, 10, 20, 25, 40)   # the heights found in real files; pack() only tries these


@dataclass
class PackedPicture:
    resolution: int                   # 0 low, 1 medium, 2 high
    width_words: int                  # width in 16-pixel words
    height: int                       # lines
    planes: list                      # one bytearray per bit plane: width_words*2 bytes per line, height lines
    palette: list                     # 16 ST colour words (raw)
    lump_lines: int = 0               # lines per lump the file used (0 = choose when packing)
    extra: dict = field(default_factory=dict)   # header words / bytes that are kept as they are

    @property
    def width_bytes(self):
        return self.width_words * 2

    @property
    def width(self):
        return self.width_words * 16

    def pixels(self):
        """Colour indices: a list of `height` rows of `width` values (plane 0 is the lowest bit)."""
        rows, wb = [], self.width_bytes
        for y in range(self.height):
            row = []
            for x in range(wb):
                bits = [self.planes[p][y * wb + x] for p in range(len(self.planes))]
                for bit in range(7, -1, -1):
                    row.append(sum(((b >> bit) & 1) << p for p, b in enumerate(bits)))
            rows.append(row)
        return rows


class PackedError(ValueError):
    """The data is not a packed picture we can read."""


# ---- reading ----------------------------------------------------------------------------
def find_picture(data):
    """Offset of the 06071963 magic: 0 for a .PAC file, inside the first bytes of an .MBK bank."""
    index = data.find(MAGIC, 0, 80)
    if index < 0:
        raise PackedError("no packed picture found (magic 06071963 missing)")
    return index


def decode_streams(picdata, rledata, points, count):
    """Rebuild `count` picture bytes from the three streams. Raises PackedError if a stream is too short."""
    pi, ri = 1, 1
    try:
        picbyte, rlebyte = picdata[0], rledata[0]
        if points[0] & 0x80:                       # first POINTS bit: the first RLE byte is a new one
            rlebyte = rledata[ri]
            ri += 1
        pbit = 1                                   # next POINTS bit to use
        rbit = 7
        out = bytearray(count)
        for n in range(count):
            if (rlebyte >> rbit) & 1:
                picbyte = picdata[pi]
                pi += 1
            out[n] = picbyte
            rbit -= 1
            if rbit < 0 and n < count - 1:         # (no need to look ahead after the very last byte)
                rbit = 7
                if (points[pbit >> 3] >> (7 - (pbit & 7))) & 1:
                    rlebyte = rledata[ri]
                    ri += 1
                pbit += 1
    except IndexError:
        raise PackedError("the picture data is damaged or incomplete")
    return bytes(out), pi, ri, pbit


def unpack(data, offset=None):
    """bytes (a .PAC file, or an .MBK bank with a packed picture) -> PackedPicture"""
    base = find_picture(data) if offset is None else offset
    if len(data) < base + HEADER_SIZE:
        raise PackedError("file too short")
    h = data[base:]
    if h[:4] != MAGIC:
        raise PackedError("no packed picture here (magic 06071963 missing)")
    words = struct.unpack_from(">8H", h, 4)
    resolution, w1, w2, width_words, rows, w5, lump_lines, w7 = words
    rle_off, pts_off = struct.unpack_from(">LL", h, 20)
    if resolution not in PLANES_FOR_RESOLUTION:
        raise PackedError("unknown resolution %d" % resolution)
    nplanes = PLANES_FOR_RESOLUTION[resolution]
    if width_words < 1 or rows < 1 or lump_lines < 1:
        raise PackedError("empty picture")
    if not HEADER_SIZE <= rle_off <= pts_off <= len(h):
        raise PackedError("stream offsets are outside the file")
    wb = width_words * 2
    height = rows * lump_lines
    count = nplanes * wb * height
    stream, pi, ri, _bits = decode_streams(h[HEADER_SIZE:rle_off], h[rle_off:pts_off], h[pts_off:], count)

    # put the bytes in place: plane, lump row, byte column, line inside the lump
    planes = [bytearray(wb * height) for _ in range(nplanes)]
    i = 0
    for p in range(nplanes):
        plane = planes[p]
        for row in range(rows):
            top = row * lump_lines
            for col in range(wb):
                for y in range(lump_lines):
                    plane[(top + y) * wb + col] = stream[i]
                    i += 1
    palette = list(struct.unpack_from(">16H", h, 38))
    extra = {"words": words, "reserved": bytes(h[28:38]), "trailer": bytes(), "used": (pi, ri)}
    return PackedPicture(resolution, width_words, height, planes, palette, lump_lines, extra)


# ---- writing ----------------------------------------------------------------------------
def picture_stream(picture, lump_lines):
    """The picture bytes in the order the packed format stores them (see the top of this file)."""
    wb, height = picture.width_bytes, picture.height
    if height % lump_lines:
        raise PackedError("lump height %d does not divide the height %d" % (lump_lines, height))
    out = bytearray()
    for plane in picture.planes:
        for top in range(0, height, lump_lines):
            for col in range(wb):
                for y in range(top, top + lump_lines):
                    out.append(plane[y * wb + col])
    return bytes(out)


def _bits_to_bytes(bits):
    """List of 0/1 -> bytes, most significant bit first, last byte padded with zeros."""
    out = bytearray((len(bits) + 7) // 8)
    for i, bit in enumerate(bits):
        if bit:
            out[i >> 3] |= 0x80 >> (i & 7)
    return out


def encode_streams(stream):
    """picture bytes -> (picdata, rledata, points), the three streams of the packed format.

    Like the original compactor, it starts from an imaginary "previous" picture byte 0 and an imaginary
    "previous" RLE byte 0: they are stored first (the seed and the first RLE byte), and a first byte that
    is not 0 is flagged as changed."""
    picdata = bytearray([0])                       # seed
    flags = []
    previous = 0
    for byte in stream:
        changed = byte != previous
        flags.append(1 if changed else 0)
        if changed:
            picdata.append(byte)
            previous = byte
    logical = _bits_to_bytes(flags)                # 8 flags per byte, first flag = highest bit
    logical.append(0)                              # one imaginary all-zero byte after the picture, as the
                                                   # original compactor does (the decoder looks one step ahead)
    rledata = bytearray([0])                       # the imaginary previous RLE byte
    point_bits = []
    previous = 0
    for byte in logical:
        changed = byte != previous
        point_bits.append(1 if changed else 0)
        if changed:
            rledata.append(byte)
            previous = byte
    return bytes(picdata), bytes(rledata), bytes(_bits_to_bytes(point_bits))


def pack_with(picture, lump_lines):
    """Pack a picture with a given lump height. Returns the bytes of a .PAC file."""
    picdata, rledata, points = encode_streams(picture_stream(picture, lump_lines))
    points += b"\x00"                              # the original compactor ends the file with one more byte
                                                   # (its value differs from file to file and is never used)
    rle_off = HEADER_SIZE + len(picdata)
    pts_off = rle_off + len(rledata)
    rows = picture.height // lump_lines
    old = picture.extra.get("words", (picture.resolution, 0, 0, 0, 0, 0, 0, 0))
    words = (picture.resolution, old[1], old[2], picture.width_words, rows, old[5], lump_lines, old[7])
    header = MAGIC + struct.pack(">8H", *words) + struct.pack(">LL", rle_off, pts_off)
    header += picture.extra.get("reserved", bytes(10)) + struct.pack(">16H", *picture.palette)
    return header + picdata + rledata + points


def pack(picture, lump_lines=None):
    """Pack a picture; without lump_lines the usual lump heights that divide the picture height are tried and
    the smallest result is kept (like the original compactor, which tries several lump heights)."""
    if lump_lines:
        return pack_with(picture, lump_lines)
    candidates = [h for h in LUMP_HEIGHTS if picture.height % h == 0] or [1]
    return min((pack_with(picture, h) for h in candidates), key=len)


def planes_from_pixels(pixels, nplanes):
    """Colour indices (rows of equal length, a multiple of 16 pixels wide) -> one bytearray per bit plane."""
    width = len(pixels[0])
    if width % 16 or any(len(r) != width for r in pixels):
        raise PackedError("the picture width must be a multiple of 16 pixels")
    wb = width // 8
    planes = [bytearray(wb * len(pixels)) for _ in range(nplanes)]
    for y, row in enumerate(pixels):
        for x in range(wb):
            chunk = row[x * 8:x * 8 + 8]
            for p in range(nplanes):
                byte = 0
                for value in chunk:
                    byte = (byte << 1) | ((value >> p) & 1)
                planes[p][y * wb + x] = byte
    return planes


def picture_from_pixels(pixels, palette, resolution=0):
    """Colour index rows -> PackedPicture (resolution 0 = 4 planes / 16 colours)."""
    planes = planes_from_pixels(pixels, PLANES_FOR_RESOLUTION[resolution])
    return PackedPicture(resolution, len(pixels[0]) // 16, len(pixels), planes, (list(palette) + [0] * 16)[:16])


def build_bank_file(picture_bytes, bank_number=5):
    """Packed picture bytes -> the bytes of a STOS bank file (.MBK) that holds it.

    Real picture banks (162 checked) all look like this: 'Lionpoubnk', the bank number as a long (5 = the
    usual screen bank), the flag byte 0x81, the length of the bank body as 3 bytes, then the body: the
    packed picture, padded to a multiple of 256 bytes (STOS leaves leftover memory in the padding; we use zeros)."""
    if not 1 <= bank_number <= 15:
        raise PackedError("bank number must be between 1 and 15")
    body = picture_bytes + bytes(-len(picture_bytes) % 256)
    return (b"Lionpoubnk" + struct.pack(">I", bank_number) + b"\x81" +
            len(body).to_bytes(3, "big") + body)
