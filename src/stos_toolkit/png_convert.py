"""Turn any picture (PNG, JPEG, ...) into an Atari ST low-resolution screen.

Steps (each one is a small function you can use on its own):
  1. fit_image      scale / crop the picture to 320x200
  2. choose a palette of up to 16 ST colours
        auto_palette      picks the best colours for this picture (median cut, then snapped
                          to the ST's 9-bit colours)
        palette_from_file takes the palette of an existing .neo / .pi1 / indexed PNG
  3. map_to_palette each pixel -> nearest palette colour, optionally with dithering
  4. png_to_screen  all of the above, giving a screen.Screen you can write as .neo / .pi1
"""
from PIL import Image

from .palette import rgb_to_st, st_to_rgb
from .screen import HEIGHT, WIDTH, Screen, read_screen

FIT_MODES = ("fit", "fill", "stretch", "center")
DITHER_MODES = ("none", "floyd", "ordered")

# 4x4 Bayer matrix for ordered dithering (values 0..15)
BAYER4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def screen_to_image(screen):
    """A Screen -> Pillow RGB image (for previews and checks)."""
    rgb = [st_to_rgb(w) for w in screen.palette]
    image = Image.new("RGB", (WIDTH, HEIGHT))
    image.putdata([rgb[i] for row in screen.pixels for i in row])
    return image


# ---- 1. size -------------------------------------------------------------------------
def fit_image(image, mode="fit", size=(WIDTH, HEIGHT), background=(0, 0, 0)):
    """Make the picture exactly `size` pixels (RGB). Transparent parts become `background`.

    fit      keep the proportions, whole picture visible, empty bars filled with `background`
    fill     keep the proportions, fill the screen, cut off what does not fit (centred)
    stretch  ignore the proportions
    center   no scaling: cut off or pad around the centre
    """
    if mode not in FIT_MODES:
        raise ValueError("fit mode must be one of %s" % ", ".join(FIT_MODES))
    image = image.convert("RGBA")
    flat = Image.new("RGBA", image.size, background + (255,))
    flat.alpha_composite(image)
    image = flat.convert("RGB")
    w, h = size
    if mode == "stretch":
        return image.resize(size, Image.LANCZOS)
    if mode == "center":
        scaled = image
    else:
        ratio = min(w / image.width, h / image.height) if mode == "fit" else max(w / image.width, h / image.height)
        new_size = (max(1, round(image.width * ratio)), max(1, round(image.height * ratio)))
        scaled = image.resize(new_size, Image.LANCZOS)
    canvas = Image.new("RGB", size, background)
    canvas.paste(scaled, ((w - scaled.width) // 2, (h - scaled.height) // 2))   # negative offsets crop
    return canvas


# ---- 2. palette ----------------------------------------------------------------------
def _luminance(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def snap_palette(colours, size=16):
    """List of (r, g, b) -> list of `size` ST colour words: snapped to 9 bits, no duplicates,
    darkest first, padded with black."""
    words = {rgb_to_st(*c) for c in colours}
    ordered = sorted(words, key=lambda w: _luminance(st_to_rgb(w)))
    return (ordered + [0] * size)[:size]


def auto_palette(image, colours=16, include=()):
    """The best `colours` ST colours for this picture (at most 16).

    include: (r, g, b) colours that must be in the palette, e.g. white for thin white lines that
    the automatic choice would lose. They use up some of the `colours`."""
    if not 1 <= colours <= 16:
        raise ValueError("colours must be between 1 and 16")
    forced = {rgb_to_st(*c) for c in include}
    if len(forced) >= colours:
        raise ValueError("--include uses %d colours; allow more than that with --colours" % len(forced))
    small = image.convert("RGB")
    free = colours - len(forced)                 # colours left for the automatic choice
    quantised = small.quantize(colors=free, method=Image.MEDIANCUT, dither=Image.NONE)
    flat = quantised.getpalette()[:3 * free]
    used = {tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)}
    return snap_palette(used | {st_to_rgb(w) for w in forced})


def read_packed_palette(path):
    """Palette of a STOS packed picture file."""
    from . import packed
    with open(path, "rb") as f:
        try:
            return packed.unpack(f.read()).palette
        except packed.PackedError as exc:
            raise ValueError("%s: %s" % (path, exc))


def palette_from_file(path):
    """Palette of an existing .neo / .pi1 screen, a sprite bank (.mbk / .spr) or an indexed (palette mode) PNG."""
    if path.lower().endswith((".neo", ".pi1")):
        return list(read_screen(path).palette)
    if path.lower().endswith(".pac"):
        return list(read_packed_palette(path))
    if path.lower().endswith((".mbk", ".spr")):
        from .mbk import read_bank                    # imported here: png_convert does not need banks otherwise
        try:
            palette = read_bank(path).palette
        except ValueError:                            # not a sprite bank: maybe a packed picture bank
            return list(read_packed_palette(path))
        if palette is None:
            raise ValueError("%s has no palette" % path)
        return list(palette)
    image = Image.open(path)
    if image.mode != "P":
        raise ValueError("%s is not an indexed image; use --palette auto instead" % path)
    flat = image.getpalette()[:48]
    return snap_palette({tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)})


# ---- 3. mapping and dithering ----------------------------------------------------------
def _nearest(rgb, palette_rgb):
    r, g, b = rgb
    return min(range(len(palette_rgb)),
               key=lambda i: (palette_rgb[i][0] - r) ** 2 + (palette_rgb[i][1] - g) ** 2 + (palette_rgb[i][2] - b) ** 2)


def map_to_palette(image, palette, dither="floyd", colours=16):
    """RGB picture (320x200) -> 200 rows of palette indices.

    dither: none (nearest colour), floyd (error diffusion, smooth), ordered (regular pattern,
    good for sprites and when the result is scaled)."""
    if dither not in DITHER_MODES:
        raise ValueError("dither must be one of %s" % ", ".join(DITHER_MODES))
    palette_rgb = [st_to_rgb(w) for w in palette[:colours]]
    if dither == "floyd":
        return _floyd(image, palette_rgb)
    cache, rows = {}, []
    width, height = image.size
    pixels = image.load()
    for y in range(height):
        row = []
        for x in range(width):
            r, g, b = pixels[x, y]
            if dither == "ordered":
                # shift the colour by up to half a colour step, in a fixed 4x4 pattern
                shift = (BAYER4[y % 4][x % 4] / 16 - 0.5) * 36
                r, g, b = (min(255, max(0, round(v + shift))) for v in (r, g, b))
            key = (r, g, b)
            if key not in cache:
                cache[key] = _nearest(key, palette_rgb)
            row.append(cache[key])
        rows.append(row)
    return rows


def _floyd(image, palette_rgb):
    """Floyd-Steinberg error diffusion: the rounding error of each pixel is passed on to its
    neighbours (7/16 right, 3/16 below-left, 5/16 below, 1/16 below-right)."""
    width, height = image.size
    pixels = image.load()
    # work rows as lists of [r, g, b] floats so errors can pile up
    current = [[float(v) for v in pixels[x, 0]] for x in range(width)]
    rows, cache = [], {}
    for y in range(height):
        nxt = ([[float(v) for v in pixels[x, y + 1]] for x in range(width)] if y + 1 < height else None)
        row = []
        for x in range(width):
            old = current[x]
            key = tuple(min(255, max(0, round(v))) for v in old)
            if key not in cache:
                cache[key] = _nearest(key, palette_rgb)
            index = cache[key]
            row.append(index)
            new = palette_rgb[index]
            err = [old[c] - new[c] for c in range(3)]
            for dx, dy, weight in ((1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)):
                nx = x + dx
                if not 0 <= nx < width:
                    continue
                target = current if dy == 0 else nxt
                if target is None:
                    continue
                for c in range(3):
                    target[nx][c] += err[c] * weight / 16
        rows.append(row)
        if nxt is not None:
            current = nxt
    return rows


# ---- 4. everything -----------------------------------------------------------------------
def png_to_screen(image, palette=None, colours=16, fit="fit", dither="floyd", background=(0, 0, 0), include=()):
    """Picture -> Screen.

    palette: a list of 16 ST words to use, or None to choose the best `colours` colours
    (include = (r, g, b) colours that must be part of that choice)."""
    fitted = fit_image(image, fit, (WIDTH, HEIGHT), background)
    if palette is None:
        palette = auto_palette(fitted, colours, include)
    else:
        palette = (list(palette) + [0] * 16)[:16]
    pixels = map_to_palette(fitted, palette, dither, colours if palette is not None and colours < 16 else 16)
    return Screen(list(palette), pixels)
