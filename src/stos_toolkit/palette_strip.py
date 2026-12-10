"""The palette strip: the 16 colours of the open file as one row of swatches, each with its number.

Hover a swatch to see its ST colour word; click it to copy that word ("$742") to paste into a STOS program.
One strip sits under the tabs of the workbench; the converter window uses the same widget when it runs on its own.
"""
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from . import messages, theme
from .palette import st_to_rgb


def colour_word(word):
    """An ST colour word as STOS writes it: '$742'."""
    return "$%03X" % word


class PaletteStrip(QWidget):
    HEIGHT = 30

    def __init__(self):
        super().__init__()
        self.palette = [0] * 16
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def set_palette(self, palette):
        self.palette = list(palette)[:16] + [0] * (16 - len(palette))
        self.update()

    def swatch_at(self, x):
        """The colour number under a horizontal position (0 to 15)."""
        return max(0, min(15, int(x * 16 / max(1, self.width()))))

    def swatch_rect(self, i):
        w = self.width()
        return QRect(i * w // 16, 0, (i + 1) * w // 16 - i * w // 16, self.height())

    def paintEvent(self, event):
        p = QPainter(self)
        font = QFont(self.font())
        font.setPointSize(10)
        p.setFont(font)
        for i, word in enumerate(self.palette):
            rect = self.swatch_rect(i)
            r, g, b = st_to_rgb(word)
            p.fillRect(rect, QColor(r, g, b))
            light = (r * 299 + g * 587 + b * 114) / 1000 > 128         # number in black or white, whichever reads
            p.setPen(QColor(0, 0, 0) if light else QColor(255, 255, 255))
            p.drawText(rect.adjusted(6, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, str(i))
        p.setPen(QPen(theme.colour("rule")))
        p.drawRect(0, 0, self.width() - 1, self.height() - 1)

    def mouseMoveEvent(self, event):
        i = self.swatch_at(event.position().x())
        self.setToolTip("Colour %d: %s (click to copy)" % (i, colour_word(self.palette[i])))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            word = colour_word(self.palette[self.swatch_at(event.position().x())])
            QApplication.clipboard().setText(word)
            messages.say(self, "Copied colour %s" % word)
