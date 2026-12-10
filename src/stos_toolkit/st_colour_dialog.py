"""A colour picker for the Atari ST: three sliders from 0 to 7 (the ST has 3 bits per colour channel), a big swatch,
and the colour as STOS writes it ($742). Every colour you can pick here is a colour the ST can show,
so nothing has to be snapped afterwards.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QSlider,
                               QVBoxLayout)

from . import theme
from .palette import st_to_rgb


class STColourDialog(QDialog):
    def __init__(self, parent, word, title="Colour"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.sliders = []
        grid = QGridLayout()
        grid.setHorizontalSpacing(theme.SPACE * 2)
        grid.setVerticalSpacing(theme.SPACE)
        self.value_labels = []
        for row, (name, shift, colour) in enumerate((("Red", 8, "#DB2424"), ("Green", 4, "#24B624"), ("Blue", 0, "#2449DB"))):
            slider = QSlider(Qt.Horizontal)
            # the filled part of the track has the channel's own colour, so the slider reads as "how much red"
            slider.setStyleSheet(
                "QSlider::groove:horizontal { height: 8px; border-radius: 4px; background: %s; }"
                "QSlider::sub-page:horizontal { border-radius: 4px; background: %s; }"
                "QSlider::handle:horizontal { width: 18px; margin: -6px 0; border-radius: 9px;"
                " background: %s; border: 2px solid %s; }" % (theme.colour("rule").name(), colour, theme.colour("panel").name(), colour))
            slider.setRange(0, 7)
            slider.setPageStep(1)
            slider.setValue((word >> shift) & 7)
            slider.setMinimumWidth(220)
            slider.valueChanged.connect(self.update_view)
            value = QLabel()
            value.setMinimumWidth(16)
            grid.addWidget(QLabel(name), row, 0)
            grid.addWidget(slider, row, 1)
            grid.addWidget(value, row, 2)
            self.sliders.append(slider)
            self.value_labels.append(value)
        scale = QHBoxLayout()                       # 0 1 2 ... 7 under the sliders
        scale.setContentsMargins(0, 0, 0, 0)
        for level in range(8):
            if level:
                scale.addStretch()
            number = QLabel(str(level))
            number.setProperty("role", "muted")
            scale.addWidget(number)
        grid.addLayout(scale, 3, 1)
        self.swatch = QFrame()
        self.swatch.setFixedHeight(64)
        self.swatch.setFrameShape(QFrame.Box)
        self.code = QLabel()
        self.code.setStyleSheet("font-weight: bold; font-size: 15pt;")
        hint = QLabel("The ST mixes each colour from three levels, 0 to 7. In STOS: PALETTE or COLOUR with this value.")
        hint.setWordWrap(True)
        hint.setProperty("role", "muted")
        buttons = QDialogButtonBox()
        buttons.addButton("Set colour", QDialogButtonBox.AcceptRole)
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        top = QHBoxLayout()
        top.addWidget(self.swatch, 1)
        top.addWidget(self.code)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(theme.SPACE * 2)
        layout.addLayout(top)
        layout.addLayout(grid)
        layout.addWidget(hint)
        layout.addWidget(buttons)
        self.update_view()

    def word(self):
        """The colour as an ST colour word, 0x000 to 0x777."""
        r, g, b = (s.value() for s in self.sliders)
        return (r << 8) | (g << 4) | b

    def update_view(self, *_):
        r, g, b = st_to_rgb(self.word())
        self.swatch.setStyleSheet("background: rgb(%d, %d, %d);" % (r, g, b))
        self.code.setText("$%03X" % self.word())
        for slider, label in zip(self.sliders, self.value_labels):
            label.setText(str(slider.value()))


def ask_st_colour(parent, word, title="Colour"):
    """Show the picker; returns the chosen ST colour word, or None if cancelled."""
    dialog = STColourDialog(parent, word, title)
    return dialog.word() if dialog.exec() == QDialog.Accepted else None
