"""STOS sprite editor (PySide6 window).

Run it from the project folder with:
    .venv/bin/python -m stos_toolkit.sprite_editor [file.MBK|file.SPR]

All editing rules live in sprite_model.py; this file only draws things and
turns mouse / menu actions into calls on the EditorModel.
"""
import os
import sys

from PIL import Image
from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QActionGroup, QColor, QIcon, QImage,
                           QKeySequence, QPainter, QPen, QPixmap)
from PySide6.QtWidgets import QAbstractSpinBox, QGridLayout, QLineEdit, QMenu, QToolBar
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog,
                               QDialogButtonBox, QDockWidget, QFormLayout,
                               QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QListWidget, QListWidgetItem, QMainWindow,
                               QPushButton, QScrollArea, QSpinBox,
                               QVBoxLayout, QWidget)

from . import help_menu, layout_memory, messages, theme
from .convert_job import load_lines, palette_line
from .palette import st_to_rgb
from .st_colour_dialog import ask_st_colour
from .sprite_model import (EditorModel, sheet_cells, sprite_to_pil, sprite_to_rgba,
                           sprites_to_sheet)


def sprite_to_qimage(sprite, palette):
    """Sprite -> QImage (RGBA, transparent pixels have alpha 0)."""
    data = sprite_to_rgba(sprite, palette)
    image = QImage(data, sprite.width, sprite.height, sprite.width * 4,
                   QImage.Format_RGBA8888)
    return image.copy()          # copy, so Qt owns the pixels (data goes away)


SHAPE_TOOLS = ("line", "rect", "frect", "ellipse", "fellipse")
# what Edit > Undo says after using a tool ("Undo rectangle")
TOOL_UNDO_NAMES = {"pencil": "drawing", "line": "line", "rect": "rectangle", "frect": "filled rectangle",
                   "ellipse": "ellipse", "fellipse": "filled ellipse", "fill": "fill", "hotspot": "hotspot"}


class PixelCanvas(QWidget):
    """The zoomed pixel grid where you draw."""
    edited = Signal()            # a pixel changed
    hotspot_changed = Signal()
    colour_picked = Signal(int)
    selection_changed = Signal()
    zoom_requested = Signal(int, QPoint)   # new zoom, the canvas point that should stay under the mouse

    def __init__(self, model):
        super().__init__()
        self.model = model
        self.zoom = 16
        self.show_grid = True
        self.tool = "pencil"
        self.colour = 1
        self._last = None        # last pixel touched during a pencil drag
        self._start = None       # where a shape drag began
        self._base = None        # copy of the sprite before the shape (for the live preview)
        self._erase = False
        self.selection = None    # (x0, y0, x1, y1) box or None
        self._sel_mode = None    # "select" while dragging a new box, "move" while moving it
        self._sel_anchor = None  # pixel where the drag began
        self._sel_patch = None   # pixels being moved
        self._sel_lift = None    # sprite with the moved pixels lifted out
        self._sel_origin = None  # selection box when the move began
        self.scroll = None       # the scroll area around the canvas (set by the window), for panning
        self._space = False      # Space is held: the left button pans
        self._pan = None         # (mouse position, scroll bar values) when a pan began
        self._pinch = 0.0        # trackpad pinch not yet turned into a zoom step
        self.setFocusPolicy(Qt.StrongFocus)               # to hear Space
        self.setMouseTracking(False)
        self.update_size()

    # ---- zoom with the wheel or a pinch, pan with Space or the middle button ----------------
    def zoom_step(self, steps, pos):
        """Zoom in (steps > 0) or out, keeping `pos` under the mouse. Bigger zooms take bigger steps."""
        z = self.zoom
        for _ in range(abs(steps)):
            z = max(z + 1, round(z * 1.2)) if steps > 0 else min(z - 1, round(z / 1.2))
        z = max(1, min(40, z))
        if z != self.zoom:
            self.zoom_requested.emit(z, pos)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:       # Cmd on the Mac, Ctrl elsewhere
            notches = round(event.angleDelta().y() / 120) or (1 if event.angleDelta().y() > 0 else -1)
            if event.angleDelta().y():
                self.zoom_step(notches, event.position().toPoint())
            event.accept()
        else:
            event.ignore()                               # the scroll area scrolls

    def event(self, event):
        if event.type() == QEvent.NativeGesture and event.gestureType() == Qt.ZoomNativeGesture:
            self._pinch += event.value()                 # a pinch on the trackpad
            if abs(self._pinch) >= 0.15:
                self.zoom_step(1 if self._pinch > 0 else -1, event.position().toPoint())
                self._pinch = 0.0
            return True
        return super().event(event)

    def enterEvent(self, event):
        focus = QApplication.focusWidget()
        if not isinstance(focus, (QAbstractSpinBox, QLineEdit)):   # do not take the keys from a field being typed in
            self.setFocus()
        super().enterEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space = True
            self.setCursor(Qt.OpenHandCursor)
        elif event.key() != Qt.Key_Space:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space = False
            if self._pan is None:
                self.unsetCursor()
        elif event.key() != Qt.Key_Space:
            super().keyReleaseEvent(event)

    def start_pan(self, event):
        if self.scroll is None:
            return False
        bars = (self.scroll.horizontalScrollBar().value(), self.scroll.verticalScrollBar().value())
        self._pan = (event.globalPosition().toPoint(), bars)
        self.setCursor(Qt.ClosedHandCursor)
        return True

    def move_pan(self, event):
        start, (h, v) = self._pan
        moved = event.globalPosition().toPoint() - start
        self.scroll.horizontalScrollBar().setValue(h - moved.x())
        self.scroll.verticalScrollBar().setValue(v - moved.y())

    def update_size(self):
        s = self.model.sprite
        if s is None:
            self.setFixedSize(100, 100)
        else:
            self.setFixedSize(s.width * self.zoom, s.height * self.zoom)
        self.update()

    # ---- drawing ------------------------------------------------------
    def paintEvent(self, event):
        s = self.model.sprite
        p = QPainter(self)
        if s is None:
            return
        z = self.zoom
        # grey checkerboard (8 screen pixels per square) behind transparent pixels; both greys
        # fall between ST levels, so neither equals a sprite colour
        for cy in range(0, s.height * z, 8):
            for cx in range(0, s.width * z, 8):
                light = (cx // 8 + cy // 8) % 2 == 0
                p.fillRect(cx, cy, 8, 8, QColor(164, 164, 164) if light else QColor(128, 128, 128))
        image = sprite_to_qimage(s, self.model.palette)
        p.drawImage(QRect(0, 0, s.width * z, s.height * z), image)
        if self.show_grid and z >= 6:
            p.setPen(QPen(QColor(0, 0, 0, 50)))
            for x in range(s.width + 1):
                p.drawLine(x * z, 0, x * z, s.height * z)
            for y in range(s.height + 1):
                p.drawLine(0, y * z, s.width * z, y * z)
            # stronger line at every 16-pixel word boundary
            p.setPen(QPen(QColor(0, 0, 255, 120)))
            for x in range(0, s.width + 1, 16):
                p.drawLine(x * z, 0, x * z, s.height * z)
        if self.selection is not None:
            x0, y0, x1, y1 = self.selection
            rect = QRect(x0 * z, y0 * z, (x1 - x0 + 1) * z, (y1 - y0 + 1) * z)
            p.setPen(QPen(QColor(255, 255, 255), 2))
            p.drawRect(rect)
            pen = QPen(QColor(0, 0, 0), 2, Qt.DashLine)
            p.setPen(pen)
            p.drawRect(rect)
        # hotspot: red square outline on its pixel
        p.setPen(QPen(QColor(255, 0, 0), 2))
        p.drawRect(s.hot_x * z, s.hot_y * z, z - 1, z - 1)
        p.drawLine(s.hot_x * z, s.hot_y * z, (s.hot_x + 1) * z, (s.hot_y + 1) * z)

    # ---- mouse --------------------------------------------------------
    def _pixel(self, event):
        pos = event.position().toPoint()
        return pos.x() // self.zoom, pos.y() // self.zoom

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton or (event.button() == Qt.LeftButton and self._space):
            if self.start_pan(event):
                return
        x, y = self._pixel(event)
        m = self.model
        if m.sprite is None or event.button() not in (Qt.LeftButton, Qt.RightButton):
            return
        right = event.button() == Qt.RightButton      # right button = erase
        if self.tool == "picker":
            index = m.pick(x, y)
            if index is not None:
                self.colour = index
                self.colour_picked.emit(index)
            return
        if self.tool == "select":
            self._press_select(x, y)
            return
        m.begin_edit(TOOL_UNDO_NAMES.get(self.tool, "drawing"))
        if self.tool == "hotspot":
            m.set_hotspot(x, y)
            self.hotspot_changed.emit()
        elif self.tool == "fill":
            m.flood_fill(x, y, self.colour, erase=right)
        elif self.tool in SHAPE_TOOLS:
            # remember the sprite as it was, so the shape can be redrawn while dragging
            self._base = m.sprite_copy()
            self._start = (x, y)
            self._erase = right
            self._draw_shape(x, y)
        else:                                         # pencil
            if right:
                m.erase_pixel(x, y)
            else:
                m.set_pixel(x, y, self.colour)
            self._last = (x, y)
        self.update()
        self.edited.emit()

    def _draw_shape(self, x, y):
        """Redraw the shape from the drag start to (x, y) on top of the saved sprite."""
        m, (x0, y0) = self.model, self._start
        m.restore_sprite(self._base)
        kind = self.tool
        if kind == "line":
            m.draw_line(x0, y0, x, y, self.colour, erase=self._erase)
        elif kind in ("rect", "frect"):
            m.draw_rect(x0, y0, x, y, self.colour, filled=kind == "frect", erase=self._erase)
        else:                                         # "ellipse" / "fellipse"
            m.draw_ellipse(x0, y0, x, y, self.colour, filled=kind == "fellipse", erase=self._erase)

    # ---- selection ----------------------------------------------------
    def _inside_selection(self, x, y):
        if self.selection is None:
            return False
        x0, y0, x1, y1 = self.selection
        return x0 <= x <= x1 and y0 <= y <= y1

    def _clamp(self, x, y):
        s = self.model.sprite
        return max(0, min(x, s.width - 1)), max(0, min(y, s.height - 1))

    def _press_select(self, x, y):
        m = self.model
        if self._inside_selection(x, y):
            # start moving the selected pixels: lift them out of the sprite
            m.begin_edit("move selection")
            self._sel_mode = "move"
            self._sel_anchor = (x, y)
            self._sel_origin = self.selection
            self._sel_patch = m.get_patch(*self.selection)
            m.clear_region(*self.selection)
            self._sel_lift = m.sprite_copy()
        else:
            self._sel_mode = "select"
            self._sel_anchor = self._clamp(x, y)
            self.selection = self._sel_anchor + self._sel_anchor
        self.update()
        self.selection_changed.emit()

    def _drag_select(self, x, y):
        m = self.model
        if self._sel_mode == "select":
            x, y = self._clamp(x, y)
            ax, ay = self._sel_anchor
            self.selection = (min(ax, x), min(ay, y), max(ax, x), max(ay, y))
            return
        # move: shift by the mouse distance, keeping the whole box inside the sprite
        ox0, oy0, ox1, oy1 = self._sel_origin
        dx = x - self._sel_anchor[0]
        dy = y - self._sel_anchor[1]
        dx = max(-ox0, min(dx, m.sprite.width - 1 - ox1))
        dy = max(-oy0, min(dy, m.sprite.height - 1 - oy1))
        m.restore_sprite(self._sel_lift)
        m.paste_patch(self._sel_patch, ox0 + dx, oy0 + dy)
        self.selection = (ox0 + dx, oy0 + dy, ox1 + dx, oy1 + dy)

    def mouseMoveEvent(self, event):
        if self._pan is not None:
            self.move_pan(event)
            return
        x, y = self._pixel(event)
        if self._sel_mode is not None:
            self._drag_select(x, y)
            self.selection_changed.emit()
            if self._sel_mode == "move":
                self.edited.emit()
        elif self._start is not None:                   # dragging a shape
            self._draw_shape(x, y)
        elif self._last is not None and self.tool == "pencil":
            right = bool(event.buttons() & Qt.RightButton)
            self.model.draw_line(self._last[0], self._last[1], x, y, self.colour, erase=right)
            self._last = (x, y)
        else:
            return
        self.update()
        self.edited.emit()

    def mouseReleaseEvent(self, event):
        if self._pan is not None:
            self._pan = None
            self.setCursor(Qt.OpenHandCursor) if self._space else self.unsetCursor()
            return
        self._last = None
        self._start = None
        self._base = None
        self._sel_mode = None


class PaletteWidget(QWidget):
    """16 colour swatches (4 x 4). Click selects, double-click edits."""
    selected = Signal(int)
    edit_requested = Signal(int)

    CELL = 32

    def __init__(self, model):
        super().__init__()
        self.model = model
        self.index = 1
        self.setFixedSize(self.CELL * 4 + 1, self.CELL * 4 + 1)

    def paintEvent(self, event):
        p = QPainter(self)
        for i, word in enumerate(self.model.palette):
            x, y = (i % 4) * self.CELL, (i // 4) * self.CELL
            r, g, b = st_to_rgb(word)
            p.fillRect(x, y, self.CELL, self.CELL, QColor(r, g, b))
            p.setPen(QColor(255 - r, 255 - g, 255 - b))
            p.drawText(x + 3, y + 13, str(i))
        # highlight the selected slot
        x, y = (self.index % 4) * self.CELL, (self.index // 4) * self.CELL
        p.setPen(QPen(QColor(255, 255, 0), 3))
        p.drawRect(x + 1, y + 1, self.CELL - 3, self.CELL - 3)

    def _slot(self, event):
        pos = event.position().toPoint()
        return (pos.y() // self.CELL) * 4 + pos.x() // self.CELL

    def mousePressEvent(self, event):
        self.index = self._slot(event)
        self.selected.emit(self.index)
        self.update()

    def mouseDoubleClickEvent(self, event):
        self.edit_requested.emit(self._slot(event))


class AnimPreview(QWidget):
    """Plays the sprites in a range of the list as an animation."""

    def __init__(self, model):
        super().__init__()
        self.model = model
        self.frame = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.next_frame)

        self.first = QSpinBox()
        self.last = QSpinBox()
        self.fps = QSpinBox()
        self.fps.setRange(1, 60)
        self.fps.setValue(8)
        self.play = QPushButton("Play")
        self.play.setCheckable(True)
        self.play.toggled.connect(self._toggle)
        self.fps.valueChanged.connect(self._toggle)

        controls = QHBoxLayout()
        for text, widget in (("From", self.first), ("to", self.last), ("fps", self.fps)):
            widget.setMinimumWidth(55)           # macOS clips the number otherwise
            controls.addWidget(QLabel(text))
            controls.addWidget(widget)
        self.view = QLabel()
        self.view.setFixedSize(220, 160)
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setProperty("role", "surround")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(controls)
        layout.addWidget(self.play)
        layout.addWidget(self.view)

    def refresh_range(self):
        """Call when the sprite list changes."""
        n = max(1, len(self.model.sprites))
        for box in (self.first, self.last):
            box.setRange(1, n)                       # image numbers as STOS counts them
        if self.last.value() > n or self.last.value() == 1:
            self.last.setValue(n)
        self.show_frame()

    def _toggle(self, *_):
        if self.play.isChecked():
            self.timer.start(1000 // self.fps.value())
            self.play.setText("Stop")
        else:
            self.timer.stop()
            self.play.setText("Play")

    def frame_range(self):
        """First and last list index of the range (the spin boxes count from 1)."""
        return self.first.value() - 1, max(self.first.value(), self.last.value()) - 1

    def next_frame(self):
        lo, hi = self.frame_range()
        self.frame = lo if not lo <= self.frame < hi else self.frame + 1
        self.show_frame()

    def show_frame(self):
        sprites = self.model.sprites
        if not sprites:
            self.view.clear()
            return
        index = min(self.frame, len(sprites) - 1)
        s = sprites[index]
        image = sprite_to_qimage(s, self.model.palette)
        canvas = QPixmap(self.view.size())
        canvas.fill(theme.colour("surround"))
        # How far the frames in the range reach from their hotspot (left, right, up, down).
        # The hotspot stays on one screen point; this box around it is what must fit in the view.
        lo, hi = self.frame_range()
        frames = sprites[lo:hi + 1] + [s]
        left = max(0, max(f.hot_x for f in frames))
        right = max(1, max(f.width - f.hot_x for f in frames))
        up = max(0, max(f.hot_y for f in frames))
        down = max(1, max(f.height - f.hot_y for f in frames))
        # zoom 1 to 4, as big as fits with a few pixels of border
        z = max(1, min(4, (canvas.width() - 8) // (left + right),
                          (canvas.height() - 8) // (up + down)))
        # put the hotspot where that box ends up centred in the view
        cx = (canvas.width() - (left + right) * z) // 2 + left * z
        cy = (canvas.height() - (up + down) * z) // 2 + up * z
        # draw the frame so its hotspot stays on the same screen position
        p = QPainter(canvas)
        p.drawImage(QRect(cx - s.hot_x * z, cy - s.hot_y * z, s.width * z, s.height * z), image)
        p.setPen(QColor(255, 0, 0))
        p.drawPoint(QPoint(cx, cy))
        p.end()
        self.view.setPixmap(canvas)


class SizeDialog(QDialog):
    """Width and height of a sprite in one dialog. The width is in 16-pixel words (what STOS stores); a line under the
    fields says what that is in pixels."""

    def __init__(self, parent, title, accept_text, width_words, height):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.width_box = QSpinBox()
        self.width_box.setRange(1, 20)
        self.width_box.setValue(width_words)
        self.height_box = QSpinBox()
        self.height_box.setRange(1, 255)
        self.height_box.setValue(height)
        self.height_box.setSuffix(" rows")
        self.width_box.setSuffix(" words")
        self.pixels = QLabel()
        self.pixels.setProperty("role", "muted")
        form = QFormLayout()
        form.setVerticalSpacing(theme.SPACE)
        form.addRow("Width", self.width_box)
        form.addRow("Height", self.height_box)
        form.addRow("", self.pixels)
        buttons = QDialogButtonBox()
        buttons.addButton(accept_text, QDialogButtonBox.AcceptRole)
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(theme.SPACE * 2)
        layout.addLayout(form)
        layout.addWidget(buttons)
        for box in (self.width_box, self.height_box):
            box.valueChanged.connect(self.show_pixels)
        self.show_pixels()

    def show_pixels(self, *_):
        self.pixels.setText("%d x %d pixels (one word is 16 pixels)" % (self.width_box.value() * 16, self.height_box.value()))

    def sizes(self):
        return self.width_box.value(), self.height_box.value()


def ask_size(parent, title, accept_text, width_words, height):
    """Returns (width in words, height in rows), or None if cancelled."""
    dialog = SizeDialog(parent, title, accept_text, width_words, height)
    return dialog.sizes() if dialog.exec() == QDialog.Accepted else None


class SheetImportDialog(QDialog):
    """Asks how a PNG sheet is divided into sprites, and shows how many cells that gives."""

    def __init__(self, parent, image_size):
        super().__init__(parent)
        self.setWindowTitle("Import PNG sheet")
        self.image_size = image_size
        self.cell_w = self._spin(16, 1, 4080)
        self.cell_h = self._spin(min(image_size[1], 16), 1, 255)
        self.margin = self._spin(0, 0, 64)
        self.spacing = self._spin(0, 0, 64)
        self.skip = QCheckBox("Skip empty (fully transparent) cells")
        self.skip.setChecked(True)
        self.count = QLabel()
        form = QFormLayout(self)
        form.addRow(QLabel("Image is %d x %d pixels" % image_size))
        form.addRow("Cell width", self.cell_w)
        form.addRow("Cell height", self.cell_h)
        form.addRow("Margin (edge)", self.margin)
        form.addRow("Spacing (between)", self.spacing)
        form.addRow(self.skip)
        form.addRow(self.count)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.update_count()

    def _spin(self, value, low, high):
        box = QSpinBox()
        box.setRange(low, high)
        box.setValue(value)
        box.valueChanged.connect(self.update_count)
        return box

    def values(self):
        return (self.cell_w.value(), self.cell_h.value(), self.margin.value(),
                self.spacing.value(), self.skip.isChecked())

    def update_count(self, *_):
        w, h, margin, spacing, _skip = self.values()
        self.count.setText("Grid: %d cells" % len(sheet_cells(self.image_size, w, h, margin, spacing)))


class MainWindow(QMainWindow):
    """The sprite editor. Runs as a window of its own, or as one tab of the workbench (embedded=True):
    then it does not create a menu bar; the workbench takes file_actions() and page_menus() instead."""
    title_changed = Signal(str)          # the text for the tab / window title changed
    saved = Signal(str)                  # a file was written (its path): the workbench re-checks the project
    palette_changed = Signal()           # the palette may have changed (the workbench palette strip follows)

    def __init__(self, model=None, embedded=False):
        super().__init__()
        self.embedded = embedded
        self.host = None                 # the workbench, when embedded (for actions that involve other tools)
        self.model = model or EditorModel()
        self.clipboard = None            # a Patch from copy / cut
        self.tool_actions = {}
        self.resize(1100, 720)

        # central area: the canvas inside a scroll area
        self.canvas = PixelCanvas(self.model)
        scroll = self.scroll = QScrollArea()
        self._fit_pending = True         # fit the zoom once the window has its real size
        scroll.setWidget(self.canvas)
        self.canvas.scroll = scroll
        self.canvas.zoom_requested.connect(self.zoom_at)
        scroll.setAlignment(Qt.AlignCenter)
        self.setCentralWidget(scroll)

        # left dock: sprite list with buttons
        self.list = QListWidget()
        self.list.setIconSize(QSize(48, 48))
        self.list.currentRowChanged.connect(self.on_select)
        left = QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(theme.SPACE, theme.SPACE, theme.SPACE, theme.SPACE)
        lay.setSpacing(theme.SPACE)
        lay.addWidget(self.list)
        grid = QGridLayout()                       # two columns: five tall bars would waste the space
        grid.setSpacing(theme.SPACE)
        for n, (text, slot) in enumerate((("New sprite...", self.new_sprite), ("Duplicate", self.model_op("duplicate_sprite")),
                                          ("Move up", self.model_op("move_sprite", -1)),
                                          ("Move down", self.model_op("move_sprite", 1)),
                                          ("Delete", self.model_op("delete_sprite")))):
            b = QPushButton(text)
            b.clicked.connect(slot)
            grid.addWidget(b, n // 2, n % 2)
        lay.addLayout(grid)
        left.setMaximumWidth(280)                  # the list does not need more; the canvas does
        self._dock("Sprites", left, Qt.LeftDockWidgetArea)

        # right dock: palette, options, animation preview
        self.palette = PaletteWidget(self.model)
        self.palette.selected.connect(self.on_colour)
        self.palette.edit_requested.connect(self.edit_colour)
        self.zoom_box = QSpinBox()
        self.zoom_box.setRange(1, 40)
        self.zoom_box.setValue(self.canvas.zoom)
        self.zoom_box.valueChanged.connect(self.on_zoom)
        self.grid_box = QCheckBox("Grid")
        self.grid_box.setChecked(True)
        self.grid_box.toggled.connect(self.on_grid)
        self.info = QLabel()
        self.preview = AnimPreview(self.model)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(theme.SPACE, theme.SPACE, theme.SPACE, theme.SPACE)
        rl.setSpacing(theme.SPACE)
        rl.addWidget(QLabel("Palette (double-click to edit)"))
        rl.addWidget(self.palette)
        row = QHBoxLayout()
        row.addWidget(QLabel("Zoom"))
        row.addWidget(self.zoom_box)
        row.addWidget(self.grid_box)
        rl.addLayout(row)
        rl.addWidget(self.info)
        hint = QLabel("Left button draws, right button erases.")
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        rl.addWidget(hint)
        rl.addWidget(QLabel("Animation preview"))
        rl.addWidget(self.preview)
        rl.addStretch()
        right.setMaximumWidth(300)
        self._dock("Palette and preview", right, Qt.RightDockWidgetArea)

        self.canvas.edited.connect(self.on_edited)
        self.canvas.hotspot_changed.connect(self.update_info)
        self.canvas.colour_picked.connect(self.on_picked)

        self._make_menus()
        if not embedded:
            self.attach_menus()
        self.refresh_all()

    # ---- menus: used by the window itself or by the workbench ------------
    def attach_menus(self):
        """Put the menus in this window's own menu bar (stand-alone use)."""
        bar = self.menuBar()
        bar.addMenu(self.file_menu)
        bar.addMenu(self.edit_menu)
        bar.addMenu(self.sprite_menu)
        bar.addMenu(theme.view_menu(self))
        bar.addMenu(help_menu.help_menu(self, lambda: [self]))

    def file_actions(self):
        """Actions for the File menu of the workbench (the workbench provides New and Open itself)."""
        return [a for a in self.file_menu.actions() if a not in (self.new_action, self.open_action)]

    def page_menus(self):
        """Menus the workbench adds to its menu bar while this tab is active."""
        return [self.edit_menu, self.sprite_menu]

    def strip_palette(self):
        """The 16 colours for the workbench palette strip."""
        return self.model.palette

    def tab_title(self):
        name = os.path.basename(self.model.path) if self.model.path else getattr(self, "display_name", "untitled")
        return "%s%s" % (name, " *" if self.model.dirty else "")

    # ---- building the window ------------------------------------------
    def _dock(self, title, widget, area):
        dock = QDockWidget(title)
        dock.setWidget(widget)
        dock.setFeatures(QDockWidget.DockWidgetMovable)
        self.addDockWidget(area, dock)

    def _action(self, menu, text, slot, shortcut=None):
        act = QAction(text, self)
        if shortcut:
            act.setShortcut(shortcut)
        act.triggered.connect(slot)
        menu.addAction(act)
        self.addAction(act)              # so the shortcut works while this window / tab is visible, menu bar or not
        return act

    def _make_menus(self):
        f = QMenu("&File", self)
        self.new_action = self._action(f, "New bank", self.file_new, QKeySequence.New)
        self.open_action = self._action(f, "Open...", self.file_open, QKeySequence.Open)
        if self.embedded:                # the workbench has its own New and Open: no double shortcuts
            for act in (self.new_action, self.open_action):
                act.setShortcut(QKeySequence())
                self.removeAction(act)
        self._action(f, "Save", self.file_save, QKeySequence.Save)
        self._action(f, "Save as...", self.file_save_as, QKeySequence.SaveAs)
        f.addSeparator()
        self._action(f, "Import PNG as new sprite...", self.import_png)
        self._action(f, "Import PNG sheet as sprites...", self.import_sheet)
        self._action(f, "Export sprite as PNG...", self.export_png)
        self._action(f, "Export all sprites as PNG sheet...", self.export_sheet)
        f.addSeparator()
        self._action(f, "Copy PALETTE line", self.copy_palette_line)
        self._action(f, "Copy load and PALETTE lines", self.copy_load_lines)
        e = QMenu("&Edit", self)
        self.file_menu, self.edit_menu = f, e
        self.undo_action = self._action(e, "Undo", self.undo, QKeySequence.Undo)
        self.redo_action = self._action(e, "Redo", self.redo, QKeySequence.Redo)
        e.addSeparator()
        self._action(e, "Select all", self.select_all, QKeySequence.SelectAll)
        self._action(e, "Deselect", self.deselect, "Escape")
        self._action(e, "Copy", self.copy_selection, QKeySequence.Copy)
        self._action(e, "Cut", self.cut_selection, QKeySequence.Cut)
        self._action(e, "Paste", self.paste, QKeySequence.Paste)
        self._action(e, "Delete selection", self.delete_selection, "Backspace")
        s = QMenu("&Sprite", self)               # what changes the whole sprite (Edit is for the selection and undo)
        self.sprite_menu = s
        self._action(s, "Flip horizontally", self.sprite_op("flip_horizontal", undo_name="flip"))
        self._action(s, "Flip vertically", self.sprite_op("flip_vertical", undo_name="flip"))
        for text, dx, dy, key in (("Shift left", -1, 0, "Ctrl+Left"), ("Shift right", 1, 0, "Ctrl+Right"),
                                  ("Shift up", 0, -1, "Ctrl+Up"), ("Shift down", 0, 1, "Ctrl+Down")):
            self._action(s, text + " (wraps around)", self.sprite_op("shift", dx, dy, undo_name="shift"), key)
        s.addSeparator()
        self._action(s, "Resize...", self.resize_sprite)
        self._action(s, "Clear", self.sprite_op("clear_sprite", undo_name="clear"))

        # tool buttons in a toolbar; only one is active at a time
        # two rows of five: the tools fit in a narrow window, so none hides behind a ">>" button
        rows = []
        for title in ("Drawing tools", "More tools"):
            tb = QToolBar(title, self)
            tb.setMovable(False)
            tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
            if rows:
                self.addToolBarBreak(Qt.TopToolBarArea)
            self.addToolBar(Qt.TopToolBarArea, tb)
            rows.append(tb)
        group = QActionGroup(self)
        for n, (name, label, key) in enumerate((("pencil", "Pencil", "B"), ("line", "Line", "L"),
                                 ("rect", "Rectangle", "R"), ("frect", "Filled rectangle", "Shift+R"),
                                 ("ellipse", "Ellipse", "E"), ("fellipse", "Filled ellipse", "Shift+E"),
                                 ("fill", "Fill", "G"), ("picker", "Pick colour", "I"),
                                 ("select", "Select", "S"), ("hotspot", "Hotspot", "H"))):
            act = QAction(label, self)
            act.setToolTip("%s (%s)" % (label, key))
            act.setCheckable(True)
            act.setShortcut(key)
            act.setChecked(name == "pencil")
            act.triggered.connect(lambda checked, n=name: self.set_tool(n))
            group.addAction(act)
            rows[n // 5].addAction(act)
            self.tool_actions[name] = act

    # ---- refreshing ---------------------------------------------------
    def model_op(self, name, *args):
        """Wrap a model method (given by name) so the window refreshes after it ran.
        The method is looked up when the button is clicked, not when it is made: opening a file
        puts a new model in self.model, and the buttons must work on that one."""
        def run(*_):
            getattr(self.model, name)(*args)
            self.refresh_all()
        return run

    def sprite_op(self, name, *args, undo_name="change"):
        """Like model_op, for operations on the current sprite's pixels (undoable; undo_name for the Edit menu)."""
        def run(*_):
            if self.model.sprite is None:
                return
            self.model.begin_edit(undo_name)
            getattr(self.model, name)(*args)
            self.canvas.update()
            self.on_edited()
        return run

    def resize_sprite(self):
        s = self.model.sprite
        if s is None:
            return
        size = ask_size(self, "Resize sprite", "Resize", s.width_words, s.height)
        if size:
            self.model.begin_edit("resize")
            self.model.resize_sprite(*size)
            self.refresh_all()

    # ---- selection commands -------------------------------------------
    def select_all(self):
        s = self.model.sprite
        if s is not None:
            self.canvas.selection = (0, 0, s.width - 1, s.height - 1)
            self.canvas.update()

    def deselect(self):
        self.canvas.selection = None
        self.canvas.update()

    def copy_selection(self):
        if self.canvas.selection is not None:
            self.clipboard = self.model.get_patch(*self.canvas.selection)

    def cut_selection(self):
        if self.canvas.selection is not None:
            self.copy_selection()
            self.delete_selection()

    def delete_selection(self):
        if self.canvas.selection is not None:
            self.model.begin_edit("delete selection")
            self.model.clear_region(*self.canvas.selection)
            self.canvas.update()
            self.on_edited()

    def paste(self):
        """Paste at the selection's corner (or the sprite's top-left), then select it so it can be moved."""
        patch, s = self.clipboard, self.model.sprite
        if patch is None or s is None:
            return
        x, y = self.canvas.selection[:2] if self.canvas.selection else (0, 0)
        self.model.begin_edit("paste")
        self.model.paste_patch(patch, x, y)
        self.canvas.selection = (x, y, min(x + patch.width, s.width) - 1, min(y + patch.height, s.height) - 1)
        self.tool_actions["select"].setChecked(True)
        self.set_tool("select")
        self.canvas.update()
        self.on_edited()

    def thumbnail(self, sprite):
        image = sprite_to_qimage(sprite, self.model.palette)
        return QIcon(QPixmap.fromImage(image.scaled(48, 48, Qt.KeepAspectRatio, Qt.FastTransformation)))

    def refresh_all(self):
        """Rebuild everything after a structural change (list, undo, open...)."""
        self.canvas.selection = None
        self.list.blockSignals(True)
        self.list.clear()
        for i, s in enumerate(self.model.sprites):
            item = QListWidgetItem(self.thumbnail(s), "%d  (%dx%d)" % (i + 1, s.width, s.height))
            self.list.addItem(item)
        self.list.setCurrentRow(self.model.current)
        self.list.blockSignals(False)
        self.palette.update()
        self.palette_changed.emit()
        self.canvas.update_size()
        self.preview.refresh_range()
        self.update_info()
        self.update_title()

    def on_edited(self):
        """A pixel changed: refresh only what depends on it."""
        item = self.list.item(self.model.current)
        if item is not None:
            item.setIcon(self.thumbnail(self.model.sprite))
        self.preview.show_frame()
        self.update_title()

    def update_info(self):
        s = self.model.sprite
        if s is None:
            self.info.setText("No sprite")
        else:
            self.info.setText("Sprite %d: %dx%d px   hotspot (%d, %d)   colour %d" % (
                self.model.current + 1, s.width, s.height, s.hot_x, s.hot_y, self.canvas.colour))

    def update_title(self):
        name = os.path.basename(self.model.path) if self.model.path else "untitled"
        self.setWindowTitle("STOS Sprite Editor - %s%s" % (name, " *" if self.model.dirty else ""))
        self.title_changed.emit(self.tab_title())
        self.update_undo_names()

    def update_undo_names(self):
        """Edit > Undo flip / Redo drawing: say what the step is; greyed out when there is none."""
        if not hasattr(self, "undo_action"):
            return
        for act, word, name in ((self.undo_action, "Undo", self.model.undo_name()),
                                (self.redo_action, "Redo", self.model.redo_name())):
            act.setText("%s %s" % (word, name) if name else word)
            act.setEnabled(name is not None)

    # ---- slots --------------------------------------------------------
    def on_select(self, row):
        if row >= 0:
            self.canvas.selection = None
            self.model.select(row)
            self.canvas.update_size()
            self.update_info()

    def set_tool(self, name):
        self.canvas.tool = name

    def on_colour(self, index):
        self.canvas.colour = index
        self.update_info()

    def on_picked(self, index):
        self.palette.index = index
        self.palette.update()
        self.update_info()

    def edit_colour(self, slot):
        word = ask_st_colour(self, self.model.palette[slot], "Colour %d" % slot)
        if word is not None and word != self.model.palette[slot]:
            self.model.begin_edit("colour %d" % slot)
            self.model.set_palette_colour(slot, word)
            self.refresh_all()

    def on_zoom(self, value):
        self.canvas.zoom = value
        self.canvas.update_size()

    def zoom_at(self, zoom, pos):
        """Change the zoom so the sprite pixel at `pos` (canvas coordinates) stays under the mouse."""
        h, v = self.scroll.horizontalScrollBar(), self.scroll.verticalScrollBar()
        old = self.canvas.zoom
        in_view = pos - QPoint(h.value(), v.value())     # where the mouse is in the visible area
        self.zoom_box.setValue(zoom)                     # (on_zoom resizes the canvas, and the scroll bars follow)
        h.setValue(round(pos.x() * zoom / old) - in_view.x())
        v.setValue(round(pos.y() * zoom / old) - in_view.y())

    def fit_zoom(self):
        """Biggest zoom at which the whole current sprite is visible."""
        s, view = self.model.sprite, self.scroll.viewport().size()
        if s is not None:
            self.zoom_box.setValue(min((view.width() - 2) // s.width, (view.height() - 2) // s.height))

    def showEvent(self, event):
        super().showEvent(event)
        if self._fit_pending:
            self._fit_pending = False
            QTimer.singleShot(0, self.fit_zoom)      # after the docks have been laid out

    def on_grid(self, on):
        self.canvas.show_grid = on
        self.canvas.update()

    def new_sprite(self):
        size = ask_size(self, "New sprite", "Add sprite", 1, 16)
        if size:
            self.model.add_sprite(*size)
            self.refresh_all()

    def undo(self):
        if self.model.undo():
            self.refresh_all()

    def redo(self):
        if self.model.redo():
            self.refresh_all()

    # ---- files --------------------------------------------------------
    def confirm_discard(self):
        if not self.model.dirty:
            return True
        return messages.ask(self, "Unsaved changes", "This bank has changes that are not saved. Going on loses them.",
                            "Discard changes", "Keep editing")

    def load(self, path):
        """Open a bank in this editor. Returns True when it worked (problems are shown to the user)."""
        try:
            self.model = EditorModel.open(path)
        except Exception as exc:                    # show any problem to the user
            messages.error(self, "Cannot open %s" % os.path.basename(path), str(exc),
                           "Check that it is a STOS sprite bank (.MBK or .SPR) and that the file is not damaged.")
            return False
        self.rebind_model()
        messages.say(self, "Opened %s" % os.path.basename(path))
        if self.isVisible():
            self.fit_zoom()
        else:
            self._fit_pending = True
        return True

    open_path = load                                # the name the workbench uses for every kind of page

    def rebind_model(self):
        """Point every widget at the (new) model."""
        for widget in (self.canvas, self.palette, self.preview):
            widget.model = self.model
        self.palette.index = self.canvas.colour = 1
        self.refresh_all()

    def file_new(self):
        if self.confirm_discard():
            self.model = EditorModel()
            self.rebind_model()

    def file_open(self):
        if not self.confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open sprite bank", "", "STOS banks (*.mbk *.MBK *.spr *.SPR)")
        if path:
            self.load(path)

    def file_save(self):
        if self.model.path is None:
            return self.file_save_as()
        self._save(self.model.path)

    def file_save_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save sprite bank", self.model.path or "sprites.MBK",
                                              "STOS banks (*.MBK *.SPR)")
        if path:
            self._save(path)

    def _save(self, path):
        try:
            self.model.save(path)
        except Exception as exc:
            messages.error(self, "Cannot save the bank", str(exc), "Check that the folder exists and that you may write to it.")
            self.update_title()
            return
        self.update_title()
        self.saved.emit(path)
        messages.say(self, "Saved %s" % os.path.basename(path))

    def import_png(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import PNG", "", "Images (*.png)")
        if not path:
            return
        try:
            self.model.add_from_image(Image.open(path))
        except Exception as exc:
            messages.error(self, "Cannot import %s" % os.path.basename(path), str(exc), "Use a PNG picture that is not damaged.")
            return
        self.refresh_all()
        messages.say(self, "Added %s as a new sprite" % os.path.basename(path))

    def import_sheet(self):
        """Cut a PNG sheet into equal cells and add each non-empty cell as a sprite."""
        path, _ = QFileDialog.getOpenFileName(self, "Import PNG sheet", "", "Images (*.png)")
        if not path:
            return
        try:
            image = Image.open(path)
            image.load()
            dialog = SheetImportDialog(self, image.size)
            if dialog.exec() != QDialog.Accepted:
                return
            added = self.model.add_from_sheet(image, *dialog.values())
        except Exception as exc:
            messages.error(self, "Cannot import %s" % os.path.basename(path), str(exc), "Use a PNG picture that is not damaged.")
            return
        if added == 0:
            messages.inform(self, "Nothing to import", "No cells with visible pixels were found.",
                            "Check the cell size, margin and spacing.")
        else:
            messages.say(self, "Added %d sprite(s) from %s" % (added, os.path.basename(path)))
        self.refresh_all()

    def copy_palette_line(self):
        """Put 'PALETTE $000,...' on the clipboard, ready to paste into a STOS program."""
        QApplication.clipboard().setText(palette_line(self.model.palette))
        messages.say(self, "Copied the PALETTE line")

    def copy_load_lines(self):
        """Put the load line of this bank and its PALETTE line on the clipboard."""
        QApplication.clipboard().setText(load_lines(self.model.path, self.model.palette))
        messages.say(self, "Copied the load and PALETTE lines")

    def export_png(self):
        if self.model.sprite is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export PNG", "sprite.png", "PNG (*.png)")
        if path:
            sprite_to_pil(self.model.sprite, self.model.palette).save(path)
            messages.say(self, "Exported the sprite to %s" % os.path.basename(path))

    def export_sheet(self):
        """Write every sprite into one PNG, laid out in a grid."""
        n = len(self.model.sprites)
        if n == 0:
            return
        columns, ok = QInputDialog.getInt(self, "Export sheet", "Sprites per row:", min(n, 8), 1, n)
        if not ok:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export sheet", "sheet.png", "PNG (*.png)")
        if path:
            sheet = sprites_to_sheet(self.model.sprites, self.model.palette, columns, padding=1)
            sheet.save(path)
            messages.say(self, "Exported %d sprites to %s" % (n, os.path.basename(path)))

    def closeEvent(self, event):
        if self.confirm_discard():
            layout_memory.save(self)
            event.accept()
        else:
            event.ignore()


def main(argv=None):
    argv = sys.argv if argv is None else argv
    app = QApplication(argv)
    theme.apply(app)
    win = MainWindow()
    layout_memory.remember(win, "sprite-editor")
    if len(argv) > 1:
        win.load(argv[1])
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
