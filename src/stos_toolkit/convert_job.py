"""The settings of a conversion and the functions that carry it out.

Used by the converter window (converter_window.py) and the command line tools, so both give the same results.
No GUI code in here.
"""
import os
from dataclasses import dataclass, field

from .mbk import build_bank
from .png_convert import palette_from_file, png_to_screen
from .png_sprites import apply_transparent_colour, build_sprite_bank, cut_auto, cut_grid
from .screen import write_screen


@dataclass
class ScreenSettings:
    """Picture -> ST screen (320x200)."""
    fit: str = "fit"                       # fit | fill | stretch | center
    dither: str = "floyd"                  # none | floyd | ordered
    colours: int = 16                      # 1..16
    palette_file: str | None = None        # None = choose the best colours for this picture
    include: list = field(default_factory=list)       # (r, g, b) colours that must be in the palette
    bars_colour: tuple = (0, 0, 0)         # fills bars (fit) and transparent areas


@dataclass
class SpriteSettings:
    """Picture(s) -> sprite bank."""
    grid: bool = False                     # False: the whole picture is one sprite; True: cut a sheet into cells
    cell: tuple = (32, 32)
    margin: int = 0
    spacing: int = 0
    skip_empty: bool = True
    transparent: tuple | None = None       # this colour becomes transparent (pictures without alpha)
    trim: bool = False
    hotspot: str = "topleft"               # topleft | center | bottom | x,y
    dither: str = "none"
    colours: int = 16
    palette_file: str | None = None
    include: list = field(default_factory=list)
    colour0: tuple | None = (0, 0, 0)      # colour 0 = STOS screen background (None = darkest colour first)
    auto: bool = False                     # True: find the sprites on a sheet by the empty space between them
    gap: int = 4                           # (auto) sprites need at least this many empty pixels between them
    min_pixels: int = 1                    # (auto) ignore specks with fewer visible pixels than this
    align: str | None = None               # None: frames keep their size; else equal cells: center, bottom, ...


def convert_screen(image, s):
    """Picture + ScreenSettings -> screen.Screen"""
    palette = palette_from_file(s.palette_file) if s.palette_file else None
    return png_to_screen(image, palette, s.colours, s.fit, s.dither, s.bars_colour, s.include)


def convert_sprites(image, s):
    """Picture + SpriteSettings -> SpriteBank"""
    if s.transparent is not None:
        image = apply_transparent_colour(image, s.transparent)
    if s.auto and s.grid:
        raise ValueError('use either "auto" or "grid" to cut a sheet, not both')
    if s.auto:
        frames = cut_auto(image, s.gap, s.min_pixels)
    elif s.grid:
        frames = cut_grid(image, s.cell[0], s.cell[1], s.margin, s.spacing, s.skip_empty)
    else:
        frames = [image]
    palette = palette_from_file(s.palette_file) if s.palette_file else None
    return build_sprite_bank(frames, palette, s.colours, s.dither, s.include, s.trim, s.hotspot, s.colour0,
                             s.align)


def palette_line(palette):
    """A line for a STOS program that sets the palette: 'PALETTE $000,$777,...'"""
    return "PALETTE " + ",".join("$%03X" % w for w in palette)


def load_lines(path, palette):
    """Two lines for a STOS program: load the bank and set its palette (STOS does not read the bank's palette).
    The folder is STOS Studio's default 'C:\\CODE' (its setting codeFolder); change it by hand if you changed that."""
    name = os.path.basename(path).upper() if path else "SPRITES.MBK"
    return 'load "C:\\CODE\\%s"\n%s' % (name, palette_line(palette))


def sprite_bank_bytes(bank, path):
    """The bytes of a sprite bank file for this file name: .SPR gets no Lionpoubnk header, .MBK does."""
    if path.lower().endswith(".spr"):
        bank.mbk_header = None
    return build_bank(bank)


def save_sprite_bank(bank, path):
    data = sprite_bank_bytes(bank, path)
    with open(path, "wb") as f:
        f.write(data)


def save_screen(screen, path):
    write_screen(screen, path)
