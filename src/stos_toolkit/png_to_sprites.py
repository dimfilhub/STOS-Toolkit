"""Command line: convert pictures to a STOS sprite bank (.MBK).

A sprite sheet cut into a grid (cells of 32x32 pixels, 1 pixel gap around and between):
    .venv/bin/python -m stos_toolkit.png_to_sprites sheet.png sprites.MBK --cell 32x32 --margin 1 --spacing 1

A sheet whose sprites are NOT on a grid (found by the empty space between them), all put into equal cells
with their feet on one line:
    .venv/bin/python -m stos_toolkit.png_to_sprites sheet.png sprites.MBK --auto --align bottom --hotspot bottom

One picture per sprite (the last name is the output file):
    .venv/bin/python -m stos_toolkit.png_to_sprites walk1.png walk2.png walk3.png walker.MBK --hotspot bottom

Transparency comes from the PNG's alpha channel, or use --transparent '#ff00ff' for a background colour.
All sprites share one palette (auto, or --palette another.MBK / .neo / .pi1 to match existing graphics).
"""
import argparse
import sys

from PIL import Image

from .png_convert import DITHER_MODES, palette_from_file
from .png_converter import parse_colour, parse_colour_list
from .convert_job import palette_line, save_sprite_bank
from .png_sprites import (ALIGNMENTS, apply_transparent_colour, build_sprite_bank, cut_auto, cut_grid)
from .sprite_model import sprites_to_sheet


def parse_cell(text):
    """'32x32' -> (32, 32)"""
    try:
        w, h = (int(v) for v in text.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError("cell size must look like 32x32")
    if w < 1 or h < 1:
        raise argparse.ArgumentTypeError("cell size must be at least 1x1")
    return w, h


def make_parser():
    p = argparse.ArgumentParser(prog="stos-toolkit png-to-sprites",
                                description="Convert pictures to a STOS sprite bank (.MBK).")
    p.add_argument("files", nargs="+", metavar="INPUT... OUTPUT.MBK",
                   help="one sheet (with --cell) or one picture per sprite; the LAST name is the output .MBK")
    p.add_argument("--cell", type=parse_cell, metavar="WxH", help="cut a single sheet into cells of this size")
    p.add_argument("--margin", type=int, default=0, help="space around the edge of the sheet (with --cell)")
    p.add_argument("--spacing", type=int, default=0, help="space between cells (with --cell)")
    p.add_argument("--keep-empty", action="store_true", help="keep cells with nothing visible (with --cell)")
    p.add_argument("--auto", action="store_true",
                   help="find the sprites on one sheet by the empty space between them (instead of --cell)")
    p.add_argument("--gap", type=int, default=4, metavar="N",
                   help="with --auto: sprites need at least N empty pixels between them (default 4)")
    p.add_argument("--min-pixels", type=int, default=1, metavar="N",
                   help="with --auto: ignore specks with fewer than N visible pixels (default 1)")
    p.add_argument("--align", choices=ALIGNMENTS, metavar="WHERE",
                   help="put all sprites into cells of the same size: %s (default: keep each size)"
                        % ", ".join(ALIGNMENTS))
    p.add_argument("--transparent", type=parse_colour, metavar="#RRGGBB",
                   help="this colour becomes transparent (for pictures without an alpha channel)")
    p.add_argument("--trim", action="store_true", help="cut empty space around the sprites (same cut for all)")
    p.add_argument("--hotspot", default="topleft", metavar="SPEC",
                   help="topleft (default), center, bottom (bottom centre) or x,y")
    p.add_argument("--colours", type=int, default=16, metavar="N", help="use at most N colours (1-16). Default: 16")
    p.add_argument("--palette", default="auto", metavar="auto|FILE",
                   help="auto = best colours, or the palette of a .MBK / .SPR / .neo / .pi1 / indexed PNG")
    p.add_argument("--include", type=parse_colour_list, default=[], metavar="#RRGGBB,...",
                   help="colours that must be in the palette")
    p.add_argument("--background", type=parse_colour, default=(0, 0, 0), metavar="#RRGGBB",
                   help="colour 0 of an automatic palette = the STOS screen background (default #000000)")
    p.add_argument("--no-background", action="store_true", help="do not reserve colour 0 (darkest colour first)")
    p.add_argument("--dither", choices=DITHER_MODES, default="none", help="none (default), floyd or ordered")
    p.add_argument("--preview", metavar="FILE.png", help="also save all sprites as one PNG sheet, to look at them")
    return p


def main(argv=None):
    args = make_parser().parse_args(argv)
    if len(args.files) < 2:
        print("error: give at least one input picture and the output .MBK file", file=sys.stderr)
        return 2
    *inputs, output = args.files
    if not output.lower().endswith((".mbk", ".spr")):
        print("error: the last name must be the output file (.MBK or .SPR), got %s" % output, file=sys.stderr)
        return 2
    if args.cell and args.auto:
        print("error: use either --cell or --auto to cut a sheet, not both", file=sys.stderr)
        return 2
    if (args.cell or args.auto) and len(inputs) != 1:
        print("error: --cell and --auto work on exactly one sheet picture", file=sys.stderr)
        return 2
    if args.gap < 1 or args.min_pixels < 1:
        print("error: --gap and --min-pixels must be at least 1", file=sys.stderr)
        return 2
    if not 1 <= args.colours <= 16:
        print("error: --colours must be between 1 and 16", file=sys.stderr)
        return 2
    try:
        images = [Image.open(name) for name in inputs]
        if args.transparent:
            images = [apply_transparent_colour(im, args.transparent) for im in images]
        if args.auto:
            frames = cut_auto(images[0], args.gap, args.min_pixels)
        elif args.cell:
            frames = cut_grid(images[0], args.cell[0], args.cell[1], args.margin, args.spacing,
                              not args.keep_empty)
        else:
            frames = images
        palette = None if args.palette == "auto" else palette_from_file(args.palette)
        bank = build_sprite_bank(frames, palette, args.colours, args.dither, args.include,
                                 args.trim, args.hotspot, None if args.no_background else args.background,
                                 args.align)
        save_sprite_bank(bank, output)
        if args.preview:
            sprites_to_sheet(bank.sprites, bank.palette, columns=8, padding=1).save(args.preview)
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    print("%d sprites -> %s" % (len(bank.sprites), output))
    print("palette: " + " ".join("%03x" % w for w in bank.palette))
    print("STOS:    " + palette_line(bank.palette))                    # paste into a STOS program
    return 0


if __name__ == "__main__":
    sys.exit(main())
