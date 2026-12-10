"""Atari ST palette: 16 colours, 3 bits per channel (9 bits in total).

A colour is stored as one 16-bit word 0x0RGB where R, G and B are 0..7.
(The STE has 4 bits per channel; the lowest bit is in a odd place, which
we ignore here: only the plain ST 3-bit range is supported for now.)
"""


def st_to_rgb(word):
    """ST colour word -> (r, g, b), each 0..255 (3-bit value scaled up)."""
    r = (word >> 8) & 7
    g = (word >> 4) & 7
    b = word & 7
    # 7 * 36 = 252; 255 would be nicer, so scale by 255/7 and round
    return tuple(round(v * 255 / 7) for v in (r, g, b))


def rgb_to_st(r, g, b):
    """(r, g, b) 0..255 -> nearest ST colour word (snaps to 3 bits/channel)."""
    def snap(v):
        return min(7, max(0, round(v * 7 / 255)))
    return (snap(r) << 8) | (snap(g) << 4) | snap(b)


def palette_to_rgb(words):
    """List of ST colour words -> list of (r, g, b) tuples."""
    return [st_to_rgb(w) for w in words]
