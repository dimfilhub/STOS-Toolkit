"""Command line: describe a sprite bank as JSON (for other programs such as STOS Studio).

    stos-toolkit bank-info BALLS.MBK                     print the sprites: number, size, hot spot, and the palette
    stos-toolkit bank-info BALLS.MBK --preview folder    also write one PNG per sprite (folder/1.png, 2.png, ...)

Sprites are numbered from 1, like STOS. Preview pictures show the sprite on a transparent background.
"""
import argparse
import json
import os
import sys

from .mbk import read_bank
from .palette import st_to_rgb
from .sprite_model import DEFAULT_PALETTE, sprite_to_pil


def bank_info(path, preview_folder=None):
    """A dictionary describing the bank; writes the preview PNGs when a folder is given."""
    bank = read_bank(path)
    palette = bank.palette or list(DEFAULT_PALETTE)       # mouse .SPR files have no palette
    if preview_folder:
        os.makedirs(preview_folder, exist_ok=True)
    sprites = []
    for number, sprite in enumerate(bank.sprites, 1):
        entry = {"number": number, "width": sprite.width, "height": sprite.height,
                 "hot_x": sprite.hot_x, "hot_y": sprite.hot_y}
        if preview_folder:
            entry["preview"] = os.path.abspath(os.path.join(preview_folder, "%d.png" % number))
            sprite_to_pil(sprite, palette).save(entry["preview"])
        sprites.append(entry)
    return {"file": os.path.abspath(path), "sprites": sprites,
            "palette": ["#%02x%02x%02x" % st_to_rgb(c) for c in palette]}


def make_parser():
    p = argparse.ArgumentParser(prog="stos-toolkit bank-info",
                                description="Print a sprite bank (.mbk / .spr) as JSON: sprite sizes, hot spots, palette.")
    p.add_argument("input", help="the sprite bank")
    p.add_argument("--preview", metavar="FOLDER", help="also write one PNG per sprite into this folder")
    return p


def main(argv=None):
    args = make_parser().parse_args(argv)
    try:
        info = bank_info(args.input, args.preview)
    except (OSError, ValueError) as exc:          # ValueError: not a sprite bank
        print("error: %s" % exc, file=sys.stderr)
        return 1
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
