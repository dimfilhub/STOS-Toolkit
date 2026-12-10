"""Planar <-> chunky conversion for the Atari ST low-res (4 bit plane) format.

"Chunky" means one number per pixel (a colour index 0-15).
"Planar" means the ST way: 16 pixels are stored in 4 words (one word per
bit plane).  Bit 15 of a word is the leftmost pixel, bit 0 the rightmost.
Colour index = bit from plane 0 + 2 * plane 1 + 4 * plane 2 + 8 * plane 3.
"""


def planar_to_chunky(planes):
    """Turn 4 words (plane 0..3) into a list of 16 colour indices."""
    pixels = []
    for x in range(16):
        bit = 15 - x                      # leftmost pixel = bit 15
        index = 0
        for p in range(4):
            index |= ((planes[p] >> bit) & 1) << p
        pixels.append(index)
    return pixels


def chunky_to_planar(pixels):
    """Turn 16 colour indices (0-15) into 4 words (plane 0..3)."""
    if len(pixels) != 16:
        raise ValueError("need exactly 16 pixels, got %d" % len(pixels))
    planes = [0, 0, 0, 0]
    for x, index in enumerate(pixels):
        if not 0 <= index <= 15:
            raise ValueError("colour index out of range: %r" % index)
        bit = 15 - x
        for p in range(4):
            planes[p] |= ((index >> p) & 1) << bit
    return planes
