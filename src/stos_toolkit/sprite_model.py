"""Editing logic for the sprite editor, with no GUI code in it.

The window (sprite_editor.py) only shows things and forwards mouse clicks to
this class.  Keeping the logic separate makes it easy to test, and means the
GUI toolkit could be swapped later without rewriting the editing rules.
"""
import copy
from dataclasses import dataclass

from PIL import Image

from .mbk import (Sprite, SpriteBank, build_bank, make_mbk_header, parse_bank)
from .palette import rgb_to_st, st_to_rgb

# Colours of the standard ST desktop palette, used for new banks
DEFAULT_PALETTE = [0x000, 0x777, 0x700, 0x070, 0x007, 0x770, 0x707, 0x077,
                   0x555, 0x333, 0x733, 0x373, 0x337, 0x773, 0x737, 0x377]


@dataclass
class Patch:
    """A rectangle of pixels cut out of a sprite (the clipboard / selection contents)."""
    width: int
    height: int
    pixels: list
    transparent: list


def new_sprite(width_words=1, height=16):
    """A blank, fully transparent sprite."""
    w = width_words * 16
    return Sprite(width_words, height, 0, 0,
                  [[0] * w for _ in range(height)],
                  [[True] * w for _ in range(height)])


def sprite_to_rgba(sprite, palette):
    """Sprite -> raw RGBA bytes (transparent pixels get alpha 0)."""
    rgb = [st_to_rgb(c) for c in palette]
    out = bytearray()
    for y in range(sprite.height):
        for x in range(sprite.width):
            if sprite.transparent[y][x]:
                out += b"\x00\x00\x00\x00"
            else:
                r, g, b = rgb[sprite.pixels[y][x]]
                out += bytes((r, g, b, 255))
    return bytes(out)


def sprite_to_pil(sprite, palette):
    """Sprite -> Pillow RGBA image."""
    return Image.frombytes("RGBA", (sprite.width, sprite.height),
                           sprite_to_rgba(sprite, palette))


def sprites_to_sheet(sprites, palette, columns=8, padding=0):
    """All sprites on one RGBA image, in a grid (row by row, left to right).

    Every grid cell is as big as the biggest sprite; each sprite sits in the
    top-left of its cell.  The background is transparent.
    """
    if not sprites:
        raise ValueError("no sprites to export")
    columns = max(1, min(columns, len(sprites)))
    rows = (len(sprites) + columns - 1) // columns
    cell_w = max(s.width for s in sprites) + padding
    cell_h = max(s.height for s in sprites) + padding
    sheet = Image.new("RGBA", (columns * cell_w + padding, rows * cell_h + padding), (0, 0, 0, 0))
    for i, spr in enumerate(sprites):
        x = padding + (i % columns) * cell_w
        y = padding + (i // columns) * cell_h
        sheet.paste(sprite_to_pil(spr, palette), (x, y))   # alpha 0 pixels paste as transparent
    return sheet


def sprite_from_pil(image, palette):
    """Pillow image -> Sprite, snapping every pixel to the nearest palette colour.

    Pixels that are mostly transparent become transparent.  The width is
    padded on the right with transparent pixels to a multiple of 16.
    """
    image = image.convert("RGBA")
    width_words = (image.width + 15) // 16
    if not (1 <= width_words <= 255 and 1 <= image.height <= 255):
        raise ValueError("image too big for a STOS sprite (max 255 rows, 255 words wide)")
    sprite = new_sprite(width_words, image.height)
    rgb = [st_to_rgb(c) for c in palette]
    cache = {}
    for y in range(image.height):
        for x in range(image.width):
            r, g, b, a = image.getpixel((x, y))
            if a < 128:
                continue                       # stays transparent
            key = (r, g, b)
            if key not in cache:
                cache[key] = min(range(16), key=lambda i: (rgb[i][0] - r) ** 2 +
                                 (rgb[i][1] - g) ** 2 + (rgb[i][2] - b) ** 2)
            sprite.pixels[y][x] = cache[key]
            sprite.transparent[y][x] = False
    return sprite


def sheet_cells(image_size, cell_w, cell_h, margin=0, spacing=0):
    """Pixel boxes (left, top, right, bottom) of the cells of a regular grid.

    The grid starts `margin` pixels from the top-left, and cells are
    `spacing` pixels apart.  Only whole cells that fit in the image count.
    Cells are listed row by row.  (margin=spacing=1 matches sprites_to_sheet
    with padding=1.)
    """
    width, height = image_size
    cols = (width - margin + spacing) // (cell_w + spacing)
    rows = (height - margin + spacing) // (cell_h + spacing)
    return [(margin + c * (cell_w + spacing), margin + r * (cell_h + spacing),
             margin + c * (cell_w + spacing) + cell_w, margin + r * (cell_h + spacing) + cell_h)
            for r in range(max(rows, 0)) for c in range(max(cols, 0))]


class EditorModel:
    """A sprite bank being edited, with undo / redo."""

    def __init__(self, bank=None, path=None):
        if bank is None:
            bank = SpriteBank([new_sprite()], list(DEFAULT_PALETTE),
                              make_mbk_header(), 0, (1, 0, 0), b"")
        self.bank = bank
        self.path = path
        self.current = 0
        self.dirty = False
        self._undo = []
        self._redo = []

    # ---- loading and saving -------------------------------------------
    @classmethod
    def open(cls, path):
        with open(path, "rb") as f:
            bank = parse_bank(f.read())
        if bank.palette is None:               # mouse .SPR files have no palette
            bank.palette = list(DEFAULT_PALETTE)
            bank.palette_was_missing = True
        return cls(bank, path)

    def save(self, path=None):
        path = path or self.path
        if path is None:
            raise ValueError("no file name")
        # .SPR files are written without the Lionpoubnk header, .MBK with it
        if path.lower().endswith(".spr"):
            self.bank.mbk_header = None
        elif self.bank.mbk_header is None:
            self.bank.mbk_header = make_mbk_header()
        with open(path, "wb") as f:
            f.write(build_bank(self.bank))
        self.path = path
        self.dirty = False

    # ---- convenience --------------------------------------------------
    @property
    def sprites(self):
        return self.bank.sprites

    @property
    def palette(self):
        return self.bank.palette

    @property
    def sprite(self):
        """The sprite being edited, or None if the bank is empty."""
        return self.sprites[self.current] if self.sprites else None

    def select(self, index):
        if self.sprites:
            self.current = max(0, min(index, len(self.sprites) - 1))

    # ---- undo / redo --------------------------------------------------
    def _snapshot(self):
        return copy.deepcopy((self.bank.sprites, self.bank.palette)), self.current

    def _restore(self, snap):
        (sprites, palette), current = snap
        self.bank.sprites = sprites
        self.bank.palette = palette
        self.current = current

    def begin_edit(self, name="change"):
        """Call once before a change (e.g. at mouse-down) so it can be undone. `name` says what the change is
        ("flip", "drawing"...): the Edit menu then shows "Undo flip"."""
        self._undo.append((name, self._snapshot()))
        self._undo = self._undo[-100:]          # keep memory use bounded
        self._redo.clear()
        self.dirty = True

    def undo_name(self):
        """What Undo would take back ("flip"), or None when there is nothing to undo."""
        return self._undo[-1][0] if self._undo else None

    def redo_name(self):
        return self._redo[-1][0] if self._redo else None

    def undo(self):
        if not self._undo:
            return False
        name, snapshot = self._undo.pop()
        self._redo.append((name, self._snapshot()))
        self._restore(snapshot)
        self.dirty = True
        return True

    def redo(self):
        if not self._redo:
            return False
        name, snapshot = self._redo.pop()
        self._undo.append((name, self._snapshot()))
        self._restore(snapshot)
        self.dirty = True
        return True

    # ---- pixel tools (call begin_edit() first) ------------------------
    def _inside(self, x, y):
        s = self.sprite
        return s is not None and 0 <= x < s.width and 0 <= y < s.height

    def set_pixel(self, x, y, index):
        if self._inside(x, y):
            self.sprite.pixels[y][x] = index
            self.sprite.transparent[y][x] = False

    def erase_pixel(self, x, y):
        if self._inside(x, y):
            self.sprite.pixels[y][x] = 0
            self.sprite.transparent[y][x] = True

    def draw_line(self, x0, y0, x1, y1, index, erase=False):
        """Draw a straight line (Bresenham) so fast mouse moves leave no gaps."""
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            if erase:
                self.erase_pixel(x0, y0)
            else:
                self.set_pixel(x0, y0, index)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def pick(self, x, y):
        """Colour index under (x, y), or None if transparent / outside."""
        if not self._inside(x, y) or self.sprite.transparent[y][x]:
            return None
        return self.sprite.pixels[y][x]

    def flood_fill(self, x, y, index, erase=False):
        """Fill the connected area of equal pixels with a colour (or transparency)."""
        if not self._inside(x, y):
            return
        s = self.sprite

        def state(px, py):                      # transparent counts as its own "colour"
            return None if s.transparent[py][px] else s.pixels[py][px]

        target = state(x, y)
        wanted = None if erase else index
        if target == wanted:
            return
        stack = [(x, y)]
        while stack:
            px, py = stack.pop()
            if not self._inside(px, py) or state(px, py) != target:
                continue
            if erase:
                self.erase_pixel(px, py)
            else:
                self.set_pixel(px, py, index)
            stack += [(px + 1, py), (px - 1, py), (px, py + 1), (px, py - 1)]

    def draw_rect(self, x0, y0, x1, y1, index, filled=False, erase=False):
        """Rectangle between two corners (any order), outline or filled."""
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                edge = x in (x0, x1) or y in (y0, y1)
                if filled or edge:
                    if erase:
                        self.erase_pixel(x, y)
                    else:
                        self.set_pixel(x, y, index)

    def draw_ellipse(self, x0, y0, x1, y1, index, filled=False, erase=False):
        """Ellipse that fits in the box between two corners."""
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2 + 0.5, (y1 - y0) / 2 + 0.5

        def inside(x, y):
            return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                # outline = inside the ellipse but with a neighbour outside it
                if not inside(x, y):
                    continue
                edge = not all(inside(x + dx, y + dy)
                               for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                if filled or edge:
                    if erase:
                        self.erase_pixel(x, y)
                    else:
                        self.set_pixel(x, y, index)

    # ---- whole-sprite operations (call begin_edit() first) ------------
    def sprite_copy(self):
        """A deep copy of the current sprite (used for shape previews)."""
        return copy.deepcopy(self.sprite)

    def restore_sprite(self, saved):
        """Put the pixels of a copy made by sprite_copy() back."""
        self.sprite.pixels = copy.deepcopy(saved.pixels)
        self.sprite.transparent = copy.deepcopy(saved.transparent)

    def flip_horizontal(self):
        s = self.sprite
        s.pixels = [row[::-1] for row in s.pixels]
        s.transparent = [row[::-1] for row in s.transparent]
        s.hot_x = s.width - 1 - s.hot_x if s.hot_x < s.width else 0

    def flip_vertical(self):
        s = self.sprite
        s.pixels = s.pixels[::-1]
        s.transparent = s.transparent[::-1]
        s.hot_y = s.height - 1 - s.hot_y if s.hot_y < s.height else 0

    def shift(self, dx, dy):
        """Move all pixels by (dx, dy); what falls off one edge comes back on the other."""
        s = self.sprite
        w, h = s.width, s.height
        pixels = [[0] * w for _ in range(h)]
        transp = [[True] * w for _ in range(h)]
        for y in range(h):
            for x in range(w):
                pixels[(y + dy) % h][(x + dx) % w] = s.pixels[y][x]
                transp[(y + dy) % h][(x + dx) % w] = s.transparent[y][x]
        s.pixels, s.transparent = pixels, transp

    def clear_sprite(self):
        s = self.sprite
        s.pixels = [[0] * s.width for _ in range(s.height)]
        s.transparent = [[True] * s.width for _ in range(s.height)]

    def resize_sprite(self, width_words, height):
        """Change the size, keeping the top-left part; new area is transparent."""
        s = self.sprite
        new = new_sprite(width_words, height)
        for y in range(min(height, s.height)):
            for x in range(min(width_words * 16, s.width)):
                new.pixels[y][x] = s.pixels[y][x]
                new.transparent[y][x] = s.transparent[y][x]
        s.width_words, s.height = width_words, height
        s.pixels, s.transparent = new.pixels, new.transparent
        s.hot_x = min(s.hot_x, s.width - 1)
        s.hot_y = min(s.hot_y, height - 1)

    # ---- selection: copy / clear / paste ------------------------------
    def clip_box(self, x0, y0, x1, y1):
        """Normalise a box (any corner order) and cut it down to the sprite."""
        s = self.sprite
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        return max(0, x0), max(0, y0), min(s.width - 1, x1), min(s.height - 1, y1)

    def get_patch(self, x0, y0, x1, y1):
        """Copy a box of pixels out of the current sprite."""
        x0, y0, x1, y1 = self.clip_box(x0, y0, x1, y1)
        s = self.sprite
        return Patch(x1 - x0 + 1, y1 - y0 + 1,
                     [row[x0:x1 + 1] for row in s.pixels[y0:y1 + 1]],
                     [row[x0:x1 + 1] for row in s.transparent[y0:y1 + 1]])

    def clear_region(self, x0, y0, x1, y1):
        """Make a box transparent."""
        x0, y0, x1, y1 = self.clip_box(x0, y0, x1, y1)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.erase_pixel(x, y)

    def paste_patch(self, patch, x, y):
        """Draw a patch with its top-left corner at (x, y).

        Transparent pixels of the patch leave what is underneath untouched.
        Parts outside the sprite are cut off.
        """
        for py in range(patch.height):
            for px in range(patch.width):
                if not patch.transparent[py][px]:
                    self.set_pixel(x + px, y + py, patch.pixels[py][px])

    def set_hotspot(self, x, y):
        s = self.sprite
        if s is not None:
            s.hot_x = max(0, min(x, 255))
            s.hot_y = max(0, min(y, 255))

    def set_palette_colour(self, slot, st_word):
        self.palette[slot] = st_word & 0x777

    def set_palette_rgb(self, slot, r, g, b):
        self.set_palette_colour(slot, rgb_to_st(r, g, b))

    # ---- sprite list operations (these call begin_edit themselves) ----
    def add_sprite(self, width_words=1, height=16):
        self.begin_edit("new sprite")
        self.sprites.append(new_sprite(width_words, height))
        self.current = len(self.sprites) - 1

    def add_from_image(self, image):
        sprite = sprite_from_pil(image, self.palette)
        self.begin_edit("import")
        self.sprites.append(sprite)
        self.current = len(self.sprites) - 1

    def add_from_sheet(self, image, cell_w, cell_h, margin=0, spacing=0, skip_empty=True):
        """Cut a PNG sheet into cells and add each one as a sprite. Returns how many."""
        image = image.convert("RGBA")
        new = []
        for box in sheet_cells(image.size, cell_w, cell_h, margin, spacing):
            cell = image.crop(box)
            if skip_empty and cell.getchannel("A").getextrema()[1] < 128:
                continue                                   # nothing visible in this cell
            new.append(sprite_from_pil(cell, self.palette))
        if not new:
            return 0
        self.begin_edit("import")
        self.sprites.extend(new)
        self.current = len(self.sprites) - len(new)        # select the first new sprite
        return len(new)

    def duplicate_sprite(self):
        if self.sprite is None:
            return
        self.begin_edit("duplicate")
        self.sprites.insert(self.current + 1, copy.deepcopy(self.sprite))
        self.current += 1

    def delete_sprite(self):
        if self.sprite is None:
            return
        self.begin_edit("delete sprite")
        del self.sprites[self.current]
        self.current = max(0, min(self.current, len(self.sprites) - 1))

    def move_sprite(self, delta):
        """Move the current sprite up (-1) or down (+1) in the list."""
        new = self.current + delta
        if self.sprite is None or not 0 <= new < len(self.sprites):
            return
        self.begin_edit("move sprite")
        self.sprites[self.current], self.sprites[new] = self.sprites[new], self.sprites[self.current]
        self.current = new
