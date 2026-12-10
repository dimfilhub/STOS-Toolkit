"""Command line: convert an ST screen or picture to a PNG (to look at it, or to edit it elsewhere).

    .venv/bin/stos-toolkit screen-to-png picture.pi1 picture.png
    .venv/bin/stos-toolkit screen-to-png INTRO.PAC intro.png --scale 2
    .venv/bin/stos-toolkit screen-to-png PICLOW.MBK picLow.png        (a STOS bank that holds a packed picture)

Reads .neo, .pi1, .pac and .mbk (packed pictures only; any size, any of the three ST resolutions).
"""
import argparse
import sys

from PIL import Image

from . import packed
from .palette import st_to_rgb
from .screen import parse_neo, parse_pi1


def load_picture(path):
    """File -> (pixels rows of colour indices, 16 ST palette words, resolution 0/1/2)."""
    with open(path, "rb") as f:
        data = f.read()
    ext = path.lower().rsplit(".", 1)[-1]
    if ext == "neo":
        screen = parse_neo(data)
        return screen.pixels, screen.palette, 0
    if ext == "pi1":
        screen = parse_pi1(data)
        return screen.pixels, screen.palette, 0
    if ext in ("pac", "mbk"):
        try:
            pic = packed.unpack(data)
        except packed.PackedError as exc:
            raise ValueError("%s: %s" % (path, exc))
        return pic.pixels(), pic.palette, pic.resolution
    raise ValueError("unknown file type: .%s (use .neo, .pi1, .pac or .mbk)" % ext)


def picture_to_image(pixels, palette, resolution=0):
    """Colour index rows -> Pillow RGB image. Monochrome (high resolution) pictures are shown black on white."""
    if resolution == 2:
        colours = [(255, 255, 255), (0, 0, 0)]
    else:
        colours = [st_to_rgb(w) for w in palette]
    image = Image.new("RGB", (len(pixels[0]), len(pixels)))
    image.putdata([colours[i] for row in pixels for i in row])
    return image


ST_PICTURE_TYPES = (".neo", ".pi1", ".pac", ".mbk")


def open_picture(path):
    """Open any picture a converter can use: an ordinary image (PNG, JPEG, ...) or an ST screen / packed picture.
    Returns a Pillow image; raises OSError / ValueError when the file cannot be read."""
    if path.lower().endswith(ST_PICTURE_TYPES):
        return picture_to_image(*load_picture(path))
    image = Image.open(path)
    image.load()
    return image


def make_parser():
    p = argparse.ArgumentParser(prog="stos-toolkit screen-to-png",
                                description="Convert an ST screen (.neo, .pi1, .pac, packed .mbk) to a PNG.")
    p.add_argument("input")
    p.add_argument("output", help="the PNG file to write")
    p.add_argument("--scale", type=int, default=1, metavar="N", help="enlarge by N (sharp pixels). Default: 1")
    return p


def main(argv=None):
    args = make_parser().parse_args(argv)
    if args.scale < 1:
        print("error: --scale must be at least 1", file=sys.stderr)
        return 2
    try:
        image = picture_to_image(*load_picture(args.input))
        if args.scale > 1:
            image = image.resize((image.width * args.scale, image.height * args.scale), Image.NEAREST)
        image.save(args.output)
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    print("%s -> %s (%dx%d)" % (args.input, args.output, image.width, image.height))
    return 0


if __name__ == "__main__":
    sys.exit(main())
