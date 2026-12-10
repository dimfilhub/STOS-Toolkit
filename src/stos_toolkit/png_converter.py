"""Command line: convert a picture (PNG, JPEG, ...) to an Atari ST screen (.neo or .pi1).

    .venv/bin/python -m stos_toolkit.png_converter picture.png screen.neo
    .venv/bin/python -m stos_toolkit.png_converter picture.png screen.pi1 --dither ordered --fit fill
    .venv/bin/python -m stos_toolkit.png_converter picture.png screen.neo --palette other.neo --preview check.png

The output type comes from the file name extension: .neo, .pi1, .pac (a STOS packed screen) or .mbk (a STOS bank file with a packed screen).
"""
import argparse
import sys

from PIL import Image

from .palette import st_to_rgb
from .convert_job import palette_line
from .png_convert import DITHER_MODES, FIT_MODES, palette_from_file, png_to_screen, screen_to_image
from .screen import write_screen


def parse_colour(text):
    """'#rrggbb' or 'rrggbb' -> (r, g, b)"""
    text = text.lstrip("#")
    if len(text) != 6:
        raise argparse.ArgumentTypeError("colour must look like #rrggbb")
    try:
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        raise argparse.ArgumentTypeError("colour must look like #rrggbb")


def parse_colour_list(text):
    """'#fff000,#000000' -> [(r, g, b), ...]"""
    return [parse_colour(part) for part in text.split(",") if part]


def make_parser():
    p = argparse.ArgumentParser(prog="stos-toolkit png-to-screen",
                                description="Convert a picture to an Atari ST low-res screen (.neo / .pi1).")
    p.add_argument("input", help="picture to convert (PNG, JPEG, ...)")
    p.add_argument("output", help="screen file to write; the extension decides: .neo, .pi1, .pac (STOS packed) or .mbk (STOS bank with a packed screen)")
    p.add_argument("--fit", choices=FIT_MODES, default="fit",
                   help="how to get to 320x200: fit (keep proportions, bars), fill (keep proportions, crop), "
                        "stretch, center (no scaling). Default: fit")
    p.add_argument("--dither", choices=DITHER_MODES, default="floyd",
                   help="none, floyd (smooth), ordered (pattern). Default: floyd")
    p.add_argument("--colours", type=int, default=16, metavar="N", help="use at most N colours (1-16). Default: 16")
    p.add_argument("--palette", default="auto", metavar="auto|FILE",
                   help="auto = choose the best colours, or take the palette of a .neo / .pi1 / indexed PNG")
    p.add_argument("--background", type=parse_colour, default=(0, 0, 0), metavar="#RRGGBB",
                   help="colour for bars and transparent areas. Default: #000000")
    p.add_argument("--include", type=parse_colour_list, default=[], metavar="#RRGGBB,...",
                   help="colours that must be in the palette (e.g. #ffffff for thin white lines)")
    p.add_argument("--preview", metavar="FILE.png", help="also save the converted screen as a PNG, to look at it")
    return p


def main(argv=None):
    args = make_parser().parse_args(argv)
    if not 1 <= args.colours <= 16:
        print("error: --colours must be between 1 and 16", file=sys.stderr)
        return 2
    try:
        image = Image.open(args.input)
        palette = None if args.palette == "auto" else palette_from_file(args.palette)
        screen = png_to_screen(image, palette, args.colours, args.fit, args.dither, args.background, args.include)
        write_screen(screen, args.output)
        if args.preview:
            screen_to_image(screen).save(args.preview)
    except (OSError, ValueError) as exc:          # missing file, not an image, bad palette file, ...
        print("error: %s" % exc, file=sys.stderr)
        return 1
    print("%s -> %s" % (args.input, args.output))
    print("palette: " + " ".join("%03x" % w for w in screen.palette))
    print("STOS:    " + palette_line(screen.palette))                  # paste into a STOS program
    return 0


if __name__ == "__main__":
    sys.exit(main())
