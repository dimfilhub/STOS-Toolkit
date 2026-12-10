"""Turn pictures (PNG, ...) into a STOS sprite bank.

Steps (each is a small function):
  1. get frames      cut_grid (a sprite sheet on a regular grid), cut_auto (a sheet with sprites
                     anywhere: found by the empty space between them) or one picture per frame
  2. transparency    from the PNG's alpha channel, or one colour you name (apply_transparent_colour)
  3. align_frames    optional: put all frames into cells of the same size (feet on one line, ...)
     trim_frames     optional: cut away empty space around the sprites (same cut for all frames,
                     so animation frames stay lined up)
  4. a shared palette of up to 16 ST colours for all sprites (auto, or from an existing file)
  5. frames_to_sprites / build_sprite_bank   map the colours, set hotspots, make the bank
Sprite widths in STOS are multiples of 16 pixels; narrower frames are padded on the right.
"""
from PIL import Image

from .mbk import Sprite, SpriteBank, make_mbk_header
from .palette import rgb_to_st
from .png_convert import DITHER_MODES, auto_palette, map_to_palette
from .sprite_model import sheet_cells

def _pixel_list(image):
    """All pixels of an image as a list of tuples (Pillow 13 renamed getdata)."""
    getter = getattr(image, "get_flattened_data", None) or image.getdata
    return list(getter())


ALPHA_LIMIT = 128          # alpha below this = transparent (same rule as the sprite editor)
MAX_SIZE = 255             # the sprite table stores width (words) and height in one byte each


# ---- 1. frames -------------------------------------------------------------------------
def cut_grid(image, cell_w, cell_h, margin=0, spacing=0, skip_empty=True):
    """Cut a sheet into equal cells (RGBA images). Cells with nothing visible are skipped."""
    image = image.convert("RGBA")
    frames = []
    for box in sheet_cells(image.size, cell_w, cell_h, margin, spacing):
        cell = image.crop(box)
        if skip_empty and cell.getchannel("A").getextrema()[1] < ALPHA_LIMIT:
            continue
        frames.append(cell)
    return frames


def _runs(flags, gap):
    """[start, end) ranges of consecutive True flags. Two ranges closer than `gap` flags are joined."""
    runs, start = [], None
    for i, flag in enumerate(flags):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            runs.append([start, i])
            start = None
    if start is not None:
        runs.append([start, len(flags)])
    joined = []
    for run in runs:
        if joined and run[0] - joined[-1][1] < gap:
            joined[-1][1] = run[1]
        else:
            joined.append(run)
    return joined


def _used_lines(mask, rows):
    """For every row (rows=True) or every column of an opaque mask: does it hold a visible pixel?
    One resize does the counting: the average of a line is above 0 as soon as one pixel is lit.
    ("F" mode keeps even one pixel in a wide sheet exact; 8 bits would round it down to 0.)"""
    width, height = mask.size
    flat = mask.point(lambda v: 1 if v else 0).convert("F")
    averages = flat.resize((1, height) if rows else (width, 1), Image.BOX)
    return [value > 0 for value in _pixel_list(averages)]


def find_sprites(image, gap=4, min_pixels=1):
    """Find the sprites on a sheet whose pictures are NOT on a regular grid.

    The sheet is cut into rows at the empty horizontal lines, and each row is cut into sprites at
    the empty vertical lines. Two sprites need at least `gap` empty pixels between them; parts that
    are closer than that (a thin arm, a flying hat, a spark) stay in the same sprite.
    Sprites with fewer than `min_pixels` visible pixels (specks) are dropped.
    Returns boxes (x0, y0, x1, y1) tight around the visible pixels, in reading order:
    top to bottom, and left to right inside a row."""
    mask = _is_opaque_mask(image.convert("RGBA"))
    width, height = mask.size
    boxes = []
    for top, bottom in _runs(_used_lines(mask, rows=True), gap):
        row = mask.crop((0, top, width, bottom))
        for left, right in _runs(_used_lines(row, rows=False), gap):
            tight = row.crop((left, 0, right, bottom - top)).getbbox()   # tight box around the pixels
            box = (left + tight[0], top + tight[1], left + tight[2], top + tight[3])
            if mask.crop(box).histogram()[255] >= min_pixels:
                boxes.append(box)
    return boxes


def cut_auto(image, gap=4, min_pixels=1):
    """Cut every sprite found by find_sprites out of the sheet (RGBA images, tight around each sprite)."""
    image = image.convert("RGBA")
    return [image.crop(box) for box in find_sprites(image, gap, min_pixels)]


# ---- 2. transparency --------------------------------------------------------------------
def apply_transparent_colour(image, colour):
    """Make every pixel of exactly this (r, g, b) colour transparent."""
    image = image.convert("RGBA")
    pixels = [(r, g, b, 0) if (r, g, b) == tuple(colour) else (r, g, b, a)
              for r, g, b, a in _pixel_list(image)]
    out = Image.new("RGBA", image.size)
    out.putdata(pixels)
    return out


def _is_opaque_mask(image):
    return image.getchannel("A").point(lambda a: 255 if a >= ALPHA_LIMIT else 0)


# ---- 3. trim and pad ---------------------------------------------------------------------
def trim_frames(frames):
    """Crop all frames to the box that holds the visible pixels of ANY frame."""
    boxes = [_is_opaque_mask(f).getbbox() for f in frames]
    boxes = [b for b in boxes if b is not None]
    if not boxes:
        return frames
    box = (min(b[0] for b in boxes), min(b[1] for b in boxes),
           max(b[2] for b in boxes), max(b[3] for b in boxes))
    return [f.crop(box) for f in frames]


ALIGNMENTS = ("center", "top", "bottom", "left", "right",
              "top-left", "top-right", "bottom-left", "bottom-right")


def align_frames(frames, align):
    """Put all frames into cells of the same size (the biggest frame, width rounded up to 16 pixels).

    `align` says where a frame sits when it is smaller than the cell: "bottom" = bottom centre (feet on
    the floor line), "center", "top", "left", "right", or a corner like "bottom-left".
    Frames cut out of a sheet have different sizes; with equal cells an animation does not jump about,
    and the hotspot 'bottom' / 'center' lands on the same spot of every frame.
    This only looks at the edges of the pictures, not at what is drawn: a frame whose body is not in
    the middle (an arm reaching out) is not recognised."""
    if align not in ALIGNMENTS:
        raise ValueError("align must be one of %s" % ", ".join(ALIGNMENTS))
    if not frames:
        return frames
    parts = align.split("-")
    vertical = next((p for p in parts if p in ("top", "bottom")), "center")
    horizontal = next((p for p in parts if p in ("left", "right")), "center")
    cell_w = (max(f.width for f in frames) + 15) // 16 * 16
    cell_h = max(f.height for f in frames)
    out = []
    for f in frames:
        x = {"left": 0, "right": cell_w - f.width}.get(horizontal, (cell_w - f.width) // 2)
        y = {"top": 0, "bottom": cell_h - f.height}.get(vertical, (cell_h - f.height) // 2)
        cell = Image.new("RGBA", (cell_w, cell_h), (0, 0, 0, 0))
        cell.paste(f, (x, y))
        out.append(cell)
    return out


def pad_to_words(frame):
    """Pad the width on the right (transparent) to a multiple of 16 pixels."""
    width = (frame.width + 15) // 16 * 16
    if width == frame.width:
        return frame
    padded = Image.new("RGBA", (width, frame.height), (0, 0, 0, 0))
    padded.paste(frame, (0, 0))
    return padded


# ---- 4. palette --------------------------------------------------------------------------
def opaque_strip(frames):
    """All visible colours of all frames as one 1-pixel-high picture (for choosing a palette)."""
    colours = []
    for f in frames:
        colours += [(r, g, b) for r, g, b, a in _pixel_list(f) if a >= ALPHA_LIMIT]
    if not colours:
        raise ValueError("the pictures have no visible pixels")
    strip = Image.new("RGB", (len(colours), 1))
    strip.putdata(colours)
    return strip


# ---- 5. sprites ---------------------------------------------------------------------------
def hotspot_for(spec, width, height):
    """'topleft' | 'center' | 'bottom' (bottom centre) | 'x,y' -> (x, y)."""
    if spec == "topleft":
        return 0, 0
    if spec == "center":
        return width // 2, height // 2
    if spec == "bottom":
        return width // 2, height - 1
    try:
        x, y = (int(v) for v in spec.split(","))
    except ValueError:
        raise ValueError("hotspot must be topleft, center, bottom or x,y")
    if not (0 <= x < 256 and 0 <= y < 256):
        raise ValueError("hotspot x and y must be between 0 and 255")
    return x, y


def _fill_transparent(frame):
    """RGB copy of a frame where transparent pixels get the average colour of the visible ones,
    so they do not disturb the error diffusion near the edges."""
    opaque = [(r, g, b) for r, g, b, a in _pixel_list(frame) if a >= ALPHA_LIMIT]
    if opaque:
        fill = tuple(round(sum(c[i] for c in opaque) / len(opaque)) for i in range(3))
    else:
        fill = (0, 0, 0)
    flat = Image.new("RGB", frame.size, fill)
    flat.paste(frame.convert("RGB"), mask=_is_opaque_mask(frame))
    return flat


def frames_to_sprites(frames, palette, dither="none", colours=16, hotspot="topleft"):
    """RGBA frames (width a multiple of 16) -> Sprite objects that use `palette`."""
    sprites = []
    for frame in frames:
        w, h = frame.size
        if w % 16 or not (1 <= w // 16 <= MAX_SIZE and 1 <= h <= MAX_SIZE):
            raise ValueError("sprite size %dx%d is not allowed (width: multiple of 16, at most %d; "
                             "height at most %d)" % (w, h, MAX_SIZE * 16, MAX_SIZE))
        indices = map_to_palette(_fill_transparent(frame), palette, dither, colours)
        opaque = _is_opaque_mask(frame)
        transparent = [[opaque.getpixel((x, y)) == 0 for x in range(w)] for y in range(h)]
        for y in range(h):                      # transparent pixels get index 0 (clean data)
            for x in range(w):
                if transparent[y][x]:
                    indices[y][x] = 0
        hx, hy = hotspot_for(hotspot, w, h)
        sprites.append(Sprite(w // 16, h, hx, hy, indices, transparent))
    return sprites


def build_sprite_bank(frames, palette=None, colours=16, dither="none", include=(),
                      trim=False, hotspot="topleft", background=(0, 0, 0), align=None):
    """RGBA frames -> SpriteBank (palette: 16 ST words, or None to choose one for all frames).

    background: with an automatic palette this colour becomes colour 0. In STOS colour 0 is the
    screen background, so black (the default) is usually what you want. None = no special colour 0.
    It uses one of the `colours`; it is skipped when there is no room for it.
    align: None keeps every frame at its own size; a name from ALIGNMENTS puts all frames into cells of
    the same size first (see align_frames)."""
    if dither not in DITHER_MODES:
        raise ValueError("dither must be one of %s" % ", ".join(DITHER_MODES))
    if not frames:
        raise ValueError("no sprites found (check the cell size, margin and spacing)")
    frames = [f.convert("RGBA") for f in frames]
    if align:
        frames = align_frames(frames, align)
    if trim:
        frames = trim_frames(frames)
    frames = [pad_to_words(f) for f in frames]
    if palette is None:
        forced = list(include)
        use_background = background is not None and colours > len({rgb_to_st(*c) for c in forced}) + 1
        if use_background:
            forced.append(background)
        palette = auto_palette(opaque_strip(frames), colours, forced)
        if use_background:
            word = rgb_to_st(*background)
            palette.remove(word)               # it is in the palette (it was forced); put it first
            palette.insert(0, word)
    else:
        palette = (list(palette) + [0] * 16)[:16]
        colours = 16
    sprites = frames_to_sprites(frames, palette, dither, colours, hotspot)
    return SpriteBank(sprites, list(palette), make_mbk_header(), 0, (len(sprites), 0, 0), b"")
