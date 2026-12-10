"""The Toolkit's icon: a 32x32 pixel picture (navy rounded square, a 4x4 grid of palette swatches, red / orange /
yellow bars like STOS Studio's icon), enlarged without smoothing so the pixels stay sharp.
It is the application icon (Dock, window) and the cover of the user's manual.
"""
import io

from PIL import Image, ImageDraw

SWATCHES = [(0, 0, 0), (255, 255, 255), (224, 64, 48), (64, 160, 72),
            (48, 96, 208), (240, 200, 48), (240, 128, 32), (144, 72, 176),
            (96, 96, 96), (176, 176, 176), (240, 160, 160), (128, 208, 128),
            (128, 176, 240), (255, 240, 144), (160, 96, 48), (64, 208, 208)]
BARS = ((24, (232, 72, 59)), (26, (245, 166, 35)), (28, (250, 210, 40)))


def image(size=256):
    """The icon as a Pillow image, size x size pixels."""
    small = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(small)
    d.rounded_rectangle((0, 0, 31, 31), radius=6, fill=(30, 36, 66))
    for i, colour in enumerate(SWATCHES):                # a 4x4 grid of 4x4 swatches, 1 pixel apart
        x, y = 6 + (i % 4) * 5, 3 + (i // 4) * 5
        d.rectangle((x, y, x + 3, y + 3), fill=colour)
    for y, colour in BARS:
        d.rectangle((5, y, 26, y), fill=colour)
    return small.resize((size, size), Image.NEAREST)


def png_bytes(size=256):
    buffer = io.BytesIO()
    image(size).save(buffer, "PNG")
    return buffer.getvalue()


def qicon():
    """The icon for Qt (needs PySide6)."""
    from PySide6.QtGui import QIcon, QPixmap
    pixmap = QPixmap()
    pixmap.loadFromData(png_bytes(256), "PNG")
    return QIcon(pixmap)
