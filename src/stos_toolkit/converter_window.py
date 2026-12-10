"""Converter window: picture -> ST screen (.NEO / .PI1) or STOS sprite bank (.MBK), with a live preview.

Start it with:   .venv/bin/stos-toolkit converter [picture.png]

Left: options (tab "Screen" or tab "Sprites").  Middle: the original and the result side by side.
Every change of an option converts again after a short pause.  The real work is done by convert_job.py;
this file only shows things and collects the options.
"""
import os
import sys

from PIL import Image
from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QImage, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton,
                               QScrollArea, QSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget)

from .convert_job import (ScreenSettings, SpriteSettings, convert_screen, convert_sprites, palette_line,
                          save_screen, save_sprite_bank)
from .palette import rgb_to_st, st_to_rgb
from .st_colour_dialog import ask_st_colour
from . import help_menu, layout_memory, messages, project as pj, theme
from .palette_strip import PaletteStrip
from .png_convert import DITHER_MODES, FIT_MODES, screen_to_image
from .png_converter import parse_colour_list
from .png_sprites import ALIGNMENTS, apply_transparent_colour, find_sprites
from .screen_to_png import open_picture
from .sprite_model import sheet_cells, sprites_to_sheet

PICTURE_TYPES = "Pictures (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)"


def pil_to_qimage(image):
    """Pillow image -> QImage (a copy, so Qt owns the pixels)."""
    image = image.convert("RGBA")
    return QImage(image.tobytes("raw", "RGBA"), image.width, image.height, image.width * 4,
                  QImage.Format_RGBA8888).copy()


class ColourButton(QPushButton):
    """A button showing a colour; click to choose another. `colour` is (r, g, b) or None."""
    changed = Signal()

    def __init__(self, colour, allow_none=False, st_colours=False):
        super().__init__()
        self.colour = colour
        self.allow_none = allow_none
        self.st_colours = st_colours          # True: pick with the ST picker (only colours the ST can show)
        self.clicked.connect(self.choose)
        self.setFixedWidth(90)
        self.show_colour()

    def show_colour(self):
        if self.colour is None:
            self.setText("none")
            self.setStyleSheet("")
        else:
            r, g, b = self.colour
            self.setText("#%02x%02x%02x" % (r, g, b))
            text = "black" if r * 0.3 + g * 0.6 + b * 0.1 > 128 else "white"
            self.setStyleSheet("background-color: rgb(%d,%d,%d); color: %s;" % (r, g, b, text))

    def choose(self):
        # parent = the window, not this button: the button's own background style would colour the whole dialog
        if self.st_colours:
            word = ask_st_colour(self.window(), rgb_to_st(*(self.colour or (0, 0, 0))), "Choose a colour")
            if word is not None:
                self.set_colour(st_to_rgb(word))
            return
        start = QColor(*self.colour) if self.colour else QColor(0, 0, 0)
        picked = QColorDialog.getColor(start, self.window(), "Choose a colour")
        if picked.isValid():
            self.set_colour((picked.red(), picked.green(), picked.blue()))

    def set_colour(self, colour):
        self.colour = colour
        self.show_colour()
        self.changed.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton and self.allow_none:      # right click = no colour
            self.set_colour(None)
        else:
            super().mousePressEvent(event)


FIT_LABELS = {"fit": "Keep proportions, bars at the sides", "fill": "Keep proportions, crop the edges",
              "stretch": "Stretch to the whole screen", "center": "No scaling, centre it"}
DITHER_LABELS = {"none": "No dithering", "floyd": "Floyd-Steinberg", "ordered": "Ordered (a fixed pattern)"}
HOTSPOT_LABELS = {"topleft": "Top left", "center": "Centre", "bottom": "Bottom centre (the feet)"}
ALIGN_LABELS = {"none": "No: keep each size", "center": "Yes, centred", "top": "Yes, on the top edge",
                "bottom": "Yes, on the bottom edge (feet)", "left": "Yes, on the left edge", "right": "Yes, on the right edge",
                "top-left": "Yes, in the top left corner", "top-right": "Yes, in the top right corner",
                "bottom-left": "Yes, in the bottom left corner", "bottom-right": "Yes, in the bottom right corner"}


class ChoiceBox(QComboBox):
    """A drop-down that shows plain words but works with the setting values ('floyd', 'bottom'...).
    value() / set_value() use the setting; the text on screen is only for reading."""

    def __init__(self, choices, current):
        super().__init__()
        for value, label in choices:
            self.addItem(label, value)
        self.set_value(current)

    def value(self):
        return self.currentData()

    def set_value(self, value):
        index = self.findData(value)
        if index < 0:                                    # for example a custom "3,4" hotspot from the manifest
            self.addItem(value, value)
            index = self.count() - 1
        self.setCurrentIndex(index)


class ImagePane(QScrollArea):
    """Shows a QImage with a title; a spin box sets the zoom (pixels are shown sharp, not smoothed)."""

    def __init__(self, title, zoom, fit_to_window=False):
        super().__init__()
        self.title = QLabel(title)
        self.label = QLabel()
        self.label.setAlignment(Qt.AlignCenter)
        self.setWidgetResizable(True)
        self.setWidget(self.label)
        self.image = None
        self.zoom = zoom
        self.fit_to_window = fit_to_window
        self.overlay_boxes = []          # rectangles (in picture pixels) drawn over the image

    def set_image(self, image, boxes=()):
        self.image = image
        self.overlay_boxes = list(boxes)
        self.redraw()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit_to_window or self.zoom == 0:
            self.redraw()

    def redraw(self):
        if self.image is None:
            self.label.clear()
            return
        if self.fit_to_window or self.zoom == 0:       # scale to the pane, keep proportions (at most 8 times)
            size = self.viewport().size()
            scale = max(0.05, min(8, (size.width() - 4) / self.image.width(), (size.height() - 4) / self.image.height()))
        else:
            scale = self.zoom
        w, h = max(1, round(self.image.width() * scale)), max(1, round(self.image.height() * scale))
        mode = Qt.SmoothTransformation if scale < 1 else Qt.FastTransformation
        pixmap = QPixmap.fromImage(self.image.scaled(w, h, Qt.IgnoreAspectRatio, mode))
        if self.overlay_boxes:
            p = QPainter(pixmap)
            p.setPen(QPen(QColor(0, 200, 255), 1))
            for left, top, right, bottom in self.overlay_boxes:
                p.drawRect(QRect(round(left * scale), round(top * scale),
                                 round((right - left) * scale) - 1, round((bottom - top) * scale) - 1))
            p.end()
        self.label.setPixmap(pixmap)


class ConverterWindow(QMainWindow):
    """The picture converter. Runs as a window of its own, or as one tab of the workbench (embedded=True)."""
    title_changed = Signal(str)          # the text for the tab / window title changed
    saved = Signal(str)                  # a file was written (its path): the workbench re-checks the project
    palette_changed = Signal()           # the palette of the result changed (the workbench palette strip follows)

    def __init__(self, embedded=False):
        super().__init__()
        self.embedded = embedded
        self.host = None                 # the workbench, when embedded (for sending results to other tools)
        self.recipe = None               # name of the project item this tab edits (set by load_recipe)
        self.setWindowTitle("STOS Picture Converter")
        self.resize(1250, 760)
        self.setAcceptDrops(True)
        self.source = None               # the picture (Pillow image)
        self.source_path = None
        self.result = None               # Screen or SpriteBank
        self.timer = QTimer(self)        # converts once things have been quiet for a moment
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.refresh)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.build_screen_tab(), "Screen")
        self.tabs.addTab(self.build_sprite_tab(), "Sprites")
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.tabs.setFixedWidth(390)                  # narrower clips "From file..." on macOS

        self.original = ImagePane("Original", 1, fit_to_window=True)
        self.output = ImagePane("Result", 0)
        self.zoom_box = QSpinBox()
        self.zoom_box.setRange(0, 8)
        self.zoom_box.setSpecialValueText("fit")        # 0 = fit to the pane
        self.zoom_box.setValue(0)
        self.zoom_box.setMinimumWidth(60)               # macOS clips "fit" otherwise
        self.zoom_box.valueChanged.connect(self.on_zoom)
        panes = QSplitter(Qt.Horizontal)
        for pane, extra in ((self.original, None), (self.output, self.zoom_box)):
            box = QWidget()
            lay = QVBoxLayout(box)
            lay.setContentsMargins(2, 2, 2, 2)
            head = QHBoxLayout()
            head.addWidget(pane.title)
            head.addStretch()
            if extra is not None:
                head.addWidget(QLabel("Zoom"))
                head.addWidget(extra)
            lay.addLayout(head)
            lay.addWidget(pane)
            panes.addWidget(box)

        self.info = QLabel("Open a picture (File > Open, or drop one on the window).")
        self.info.setWordWrap(True)
        self.strip = PaletteStrip()
        open_button = QPushButton("Open picture...")
        open_button.clicked.connect(self.open_dialog)
        self.save_button = QPushButton("Save...")
        self.save_button.clicked.connect(self.save_dialog)
        self.copy_button = QPushButton("Copy PALETTE line")
        self.copy_button.clicked.connect(self.copy_palette_line)
        self.send_button = QPushButton("Send to Sprite editor")
        self.send_button.setToolTip("Open the converted sprites as a new bank in the Sprites tab")
        self.send_button.clicked.connect(self.send_to_editor)
        self.add_button = QPushButton("Add to project...")
        self.add_button.setToolTip("Write the result into the project's assets and remember how it was made")
        self.add_button.clicked.connect(lambda: self.host.add_to_project(self))
        self.update_button = QPushButton("Update recipe")
        self.update_button.setToolTip("Save these settings in the project and rebuild the output")
        self.update_button.clicked.connect(lambda: self.host.update_recipe(self))
        bottom = QHBoxLayout()
        bottom.addWidget(open_button)
        bottom.addWidget(self.save_button)
        bottom.addWidget(self.copy_button)
        bottom.addWidget(self.send_button)
        bottom.addWidget(self.add_button)
        bottom.addWidget(self.update_button)
        bottom.addSpacing(12)
        self.palette_label = QLabel("Palette:")           # the workbench shows its own strip under the tabs
        bottom.addWidget(self.palette_label)
        bottom.addWidget(self.strip, 1)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.addWidget(panes, 1)
        rl.addWidget(self.info)
        rl.addLayout(bottom)
        central = QWidget()
        cl = QHBoxLayout(central)
        cl.addWidget(self.tabs)
        cl.addWidget(right, 1)
        self.setCentralWidget(central)
        self.update_buttons()
        self._make_menus()
        self.palette_label.setVisible(not embedded)       # embedded: the workbench strip shows the palette
        self.strip.setVisible(not embedded)
        if not embedded:
            self.attach_menus()

    # ---- option panels -------------------------------------------------
    def combo(self, labels, current, values=None):
        """A drop-down of plain-word choices. labels: {setting value: words}; values limits and orders the choices."""
        box = ChoiceBox([(v, labels[v]) for v in (values or labels)], current)
        box.currentIndexChanged.connect(self.schedule)
        return box

    @staticmethod
    def heading(text):
        """A bold line that starts a group of options."""
        label = QLabel(text)
        label.setStyleSheet("font-weight: bold;")
        return label

    def spin(self, low, high, value):
        box = QSpinBox()
        box.setRange(low, high)
        box.setValue(value)
        box.valueChanged.connect(self.schedule)
        return box

    def colour_button(self, colour, allow_none=False, st_colours=True):
        button = ColourButton(colour, allow_none, st_colours)
        button.changed.connect(self.schedule)
        return button

    def check(self, text, on):
        box = QCheckBox(text)
        box.setChecked(on)
        box.toggled.connect(self.schedule)
        return box

    def palette_row(self):
        """'Palette from file' controls shared by both tabs: returns (widget, state holder)."""
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        label = QLabel("auto")
        choose = QPushButton("From file...")
        auto = QPushButton("Auto")
        lay.addWidget(label, 1)
        lay.addWidget(choose)
        lay.addWidget(auto)
        holder = {"path": None, "label": label}

        def pick():
            path, _ = QFileDialog.getOpenFileName(self, "Take the palette from...", "",
                                                  "Palettes (*.mbk *.spr *.neo *.pi1 *.png)")
            if path:
                holder["path"] = path
                label.setText(os.path.basename(path))
                self.schedule()

        def reset():
            holder["path"] = None
            label.setText("auto")
            self.schedule()
        choose.clicked.connect(pick)
        auto.clicked.connect(reset)
        return row, holder

    def build_screen_tab(self):
        tab = QWidget()
        form = QFormLayout(tab)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)     # or "From file..." is clipped on macOS
        form.setVerticalSpacing(theme.SPACE)
        self.s_fit = self.combo(FIT_LABELS, "fit", FIT_MODES)
        self.s_dither = self.combo(DITHER_LABELS, "floyd", DITHER_MODES)
        self.s_colours = self.spin(1, 16, 16)
        self.s_bars = self.colour_button((0, 0, 0))
        self.s_include = QLineEdit()
        self.s_include.setPlaceholderText("#ffffff, #000000")
        self.s_include.setToolTip("Colours that must be in the palette, written like #ffffff, separated by commas.")
        self.s_include.textChanged.connect(self.schedule)
        row, self.s_palette = self.palette_row()
        form.addRow(self.heading("Picture"))
        form.addRow("Size", self.s_fit)
        form.addRow("Bar colour", self.s_bars)
        form.addRow(self.heading("Colours"))
        form.addRow("Dithering", self.s_dither)
        form.addRow("Most colours", self.s_colours)
        form.addRow("Palette from", row)
        form.addRow("Always include", self.s_include)
        return tab

    def build_sprite_tab(self):
        tab = QWidget()
        form = QFormLayout(tab)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)     # or "From file..." is clipped on macOS
        self.p_grid = self.check("Cut a sheet into cells", False)
        self.p_cw = self.spin(1, 2000, 32)
        self.p_ch = self.spin(1, 255, 32)
        self.p_margin = self.spin(0, 64, 0)
        self.p_spacing = self.spin(0, 64, 0)
        self.p_skip = self.check("Skip empty cells", True)
        self.p_auto = self.check("Find sprites automatically", False)
        self.p_gap = self.spin(1, 64, 4)
        self.p_minpx = self.spin(1, 100000, 1)
        self.p_align = self.combo(ALIGN_LABELS, "none", ("none",) + tuple(ALIGNMENTS))
        self.p_grid.toggled.connect(lambda on: on and self.p_auto.setChecked(False))     # one way to cut a sheet
        self.p_auto.toggled.connect(lambda on: on and self.p_grid.setChecked(False))
        self.p_grid.toggled.connect(self.update_slice_fields)
        self.p_auto.toggled.connect(self.update_slice_fields)
        self.p_transparent_on = self.check("Transparent colour", False)
        self.p_transparent = self.colour_button((255, 0, 255), st_colours=False)     # must match the picture exactly
        self.p_trim = self.check("Trim empty space", False)
        self.p_hotspot = self.combo(HOTSPOT_LABELS, "topleft")
        self.p_dither = self.combo(DITHER_LABELS, "none", DITHER_MODES)
        self.p_colours = self.spin(1, 16, 16)
        self.p_colour0 = self.colour_button((0, 0, 0), allow_none=True)
        self.p_include = QLineEdit()
        self.p_include.setPlaceholderText("#ffffff")
        self.p_include.setToolTip("Colours that must be in the palette, written like #ffffff, separated by commas.")
        self.p_include.textChanged.connect(self.schedule)
        row, self.p_palette = self.palette_row()
        trow = QWidget()
        tl = QHBoxLayout(trow)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.p_transparent_on)
        tl.addWidget(self.p_transparent)
        form.setVerticalSpacing(theme.SPACE)
        self.p_auto.setToolTip("For sheets that are not on a grid: sprites are found by the empty space between them "
                               "and boxed on the picture on the left.")
        self.p_gap.setToolTip("Parts closer together than this many pixels stay in one sprite.")
        self.p_align.setToolTip("Give every sprite the size of the biggest one. 'On the bottom edge' puts all the feet "
                                "on one line (then use the hotspot 'Bottom centre').")
        self.p_colour0.setToolTip("The colour STOS shows as background (colour 0). Right click: none, the darkest colour first.")
        form.addRow(self.heading("Cut the sheet into sprites"))
        form.addRow(self.p_grid)
        form.addRow("Cell width", self.p_cw)
        form.addRow("Cell height", self.p_ch)
        form.addRow("Margin", self.p_margin)
        form.addRow("Spacing", self.p_spacing)
        form.addRow(self.p_skip)
        form.addRow(self.p_auto)
        form.addRow("Gap (pixels)", self.p_gap)
        form.addRow("Ignore specks under", self.p_minpx)
        form.addRow(self.heading("Each sprite"))
        form.addRow(trow)
        form.addRow(self.p_trim)
        form.addRow("Same size for all", self.p_align)
        form.addRow("Hotspot", self.p_hotspot)
        form.addRow(self.heading("Colours"))
        form.addRow("Dithering", self.p_dither)
        form.addRow("Most colours", self.p_colours)
        form.addRow("Background (colour 0)", self.p_colour0)
        form.addRow("Palette from", row)
        form.addRow("Always include", self.p_include)
        self.update_slice_fields()
        return tab

    def closeEvent(self, event):
        layout_memory.save(self)                                 # only does something for the program's own window
        super().closeEvent(event)

    def update_slice_fields(self, *_):
        """The cell options belong to the grid, gap and specks to the automatic search."""
        grid, auto = self.p_grid.isChecked(), self.p_auto.isChecked()
        for box in (self.p_cw, self.p_ch, self.p_margin, self.p_spacing, self.p_skip):
            box.setEnabled(grid)
        for box in (self.p_gap, self.p_minpx):
            box.setEnabled(auto)

    # ---- reading the options --------------------------------------------
    @property
    def sprite_mode(self):
        return self.tabs.currentIndex() == 1

    def read_include(self, text):
        """'#fff000, #000000' -> list of (r, g, b); a bad entry raises ValueError."""
        try:
            return parse_colour_list(text.replace(" ", ""))
        except Exception:
            raise ValueError("\"Always include\" must look like #ffffff, #000000")

    def screen_settings(self):
        return ScreenSettings(self.s_fit.value(), self.s_dither.value(), self.s_colours.value(),
                              self.s_palette["path"], self.read_include(self.s_include.text()),
                              self.s_bars.colour)

    def sprite_settings(self):
        return SpriteSettings(self.p_grid.isChecked(), (self.p_cw.value(), self.p_ch.value()), self.p_margin.value(),
                              self.p_spacing.value(), self.p_skip.isChecked(),
                              self.p_transparent.colour if self.p_transparent_on.isChecked() else None,
                              self.p_trim.isChecked(), self.p_hotspot.value(), self.p_dither.value(),
                              self.p_colours.value(), self.p_palette["path"], self.read_include(self.p_include.text()),
                              self.p_colour0.colour, self.p_auto.isChecked(), self.p_gap.value(),
                              self.p_minpx.value(),
                              None if self.p_align.value() == "none" else self.p_align.value())

    # ---- showing saved settings (a project item's recipe) -------------------------------
    def _set_palette(self, holder, path):
        holder["path"] = path
        holder["label"].setText(os.path.basename(path) if path else "auto")

    def apply_screen_settings(self, s):
        """Show a ScreenSettings in the Screen options."""
        self.s_fit.set_value(s.fit)
        self.s_dither.set_value(s.dither)
        self.s_colours.setValue(s.colours)
        self.s_bars.set_colour(s.bars_colour)
        self.s_include.setText(",".join(pj.colour_text(c) for c in s.include))
        self._set_palette(self.s_palette, s.palette_file)

    def apply_sprite_settings(self, s):
        """Show a SpriteSettings in the Sprites options."""
        self.p_grid.setChecked(s.grid)
        self.p_cw.setValue(s.cell[0])
        self.p_ch.setValue(s.cell[1])
        self.p_margin.setValue(s.margin)
        self.p_spacing.setValue(s.spacing)
        self.p_skip.setChecked(s.skip_empty)
        self.p_transparent_on.setChecked(s.transparent is not None)
        if s.transparent is not None:
            self.p_transparent.set_colour(s.transparent)
        self.p_trim.setChecked(s.trim)
        self.p_hotspot.set_value(s.hotspot)                      # (a custom "x,y" hotspot from the manifest is added)
        self.p_dither.set_value(s.dither)
        self.p_colours.setValue(s.colours)
        self.p_colour0.set_colour(s.colour0)
        self.p_include.setText(",".join(pj.colour_text(c) for c in s.include))
        self._set_palette(self.p_palette, s.palette_file)
        self.p_auto.setChecked(s.auto)                           # (unchecks "grid" when both are set: the build says so)
        self.p_gap.setValue(s.gap)
        self.p_minpx.setValue(s.min_pixels)
        self.p_align.set_value(s.align or "none")
        self.update_slice_fields()

    def current_settings(self):
        """The settings of the visible options tab: a ScreenSettings or a SpriteSettings."""
        return self.sprite_settings() if self.sprite_mode else self.screen_settings()

    def load_recipe(self, project, item):
        """Open a project item for editing: its source picture, with the settings saved in the manifest.
        Returns True when it worked (problems are shown to the user)."""
        if item.type not in ("screen", "sprites") or len(item.sources) != 1:
            messages.inform(self, "Cannot edit %s here" % item.name, "This item is a plain copy, or it is made of several pictures.",
                            "Edit it in stos-toolkit.json.")
            return False
        try:
            settings = pj.settings_from_dict(item.type, item.settings)
            if settings.palette_file:
                settings.palette_file = project.resolve(settings.palette_file, "palette_file")
            image = open_picture(project.resolve(item.sources[0], "source"))
        except (pj.ProjectError, OSError, ValueError) as exc:
            messages.error(self, "Cannot open %s" % item.name, str(exc), "Check that its picture and palette file are still in the project.")
            return False
        self.recipe = item.name
        self.tabs.setCurrentIndex(1 if item.type == "sprites" else 0)
        (self.apply_sprite_settings if item.type == "sprites" else self.apply_screen_settings)(settings)
        self.load_image(image, project.resolve(item.sources[0], "source"))
        return True

    # ---- converting ------------------------------------------------------------
    def schedule(self, *_):
        self.timer.start()

    def refresh(self):
        """Convert with the current options and update everything shown."""
        self.timer.stop()
        if self.source is None:
            return
        try:
            if self.sprite_mode:
                self.show_sprites(convert_sprites(self.source, self.sprite_settings()))
            else:
                self.show_screen(convert_screen(self.source, self.screen_settings()))
        except (ValueError, OSError) as exc:          # bad options or palette file: say so, keep the old result
            self.info.setText("Cannot convert this picture: %s" % exc)
            self.result = None
            self.palette_changed.emit()
            self.update_buttons()
        self.show_original()

    def show_original(self):
        boxes = []
        if self.sprite_mode and self.p_grid.isChecked() and self.source is not None:
            boxes = sheet_cells(self.source.size, self.p_cw.value(), self.p_ch.value(),
                                self.p_margin.value(), self.p_spacing.value())
        elif self.sprite_mode and self.p_auto.isChecked() and self.source is not None:
            picture = self.source                                # the boxes are those the conversion cuts out
            if self.p_transparent_on.isChecked():
                picture = apply_transparent_colour(picture, self.p_transparent.colour)
            boxes = find_sprites(picture, self.p_gap.value(), self.p_minpx.value())
        self.original.set_image(pil_to_qimage(self.source) if self.source else None, boxes)

    def show_screen(self, screen):
        self.result = screen
        self.output.zoom = self.zoom_box.value()
        self.output.set_image(pil_to_qimage(screen_to_image(screen)))
        used = {i for row in screen.pixels for i in row}
        self.strip.set_palette(screen.palette)
        self.palette_changed.emit()
        self.info.setText("Screen 320x200, %d colours used. Save as .neo, .pi1, .pac or .mbk (STOS packed screen)." % len(used))
        self.update_buttons()

    def show_sprites(self, bank):
        self.result = bank
        self.output.zoom = self.zoom_box.value()
        sheet = sprites_to_sheet(bank.sprites, bank.palette, columns=min(len(bank.sprites), 8), padding=2)
        background = Image.new("RGBA", sheet.size, st_to_rgb(bank.palette[0]) + (255,))   # like STOS: on colour 0
        background.alpha_composite(sheet)
        self.output.set_image(pil_to_qimage(background))
        self.strip.set_palette(bank.palette)
        self.palette_changed.emit()
        sizes = sorted({"%dx%d" % (s.width, s.height) for s in bank.sprites})
        self.info.setText("%d sprite(s), sizes: %s. Save as .MBK (or .SPR)." % (len(bank.sprites), ", ".join(sizes)))
        self.update_buttons()

    def on_tab_changed(self, index):
        """Screens are shown fitted to the pane; sprites are small, so they start at zoom 3."""
        self.zoom_box.setValue(3 if index == 1 else 0)
        self.schedule()

    def on_zoom(self, value):
        self.output.zoom = value
        self.output.redraw()

    def update_buttons(self):
        self.save_button.setEnabled(self.result is not None)
        self.copy_button.setEnabled(self.result is not None)
        # only in the workbench, and only for sprites: sending needs another tab to receive them
        self.send_button.setVisible(self.host is not None and self.sprite_mode)
        self.send_button.setEnabled(self.result is not None and self.sprite_mode)
        in_project = self.host is not None and getattr(self.host, "project", None) is not None
        self.add_button.setVisible(in_project and self.recipe is None)         # a new picture: add it to the project
        self.add_button.setEnabled(self.result is not None)
        self.update_button.setVisible(in_project and self.recipe is not None)  # editing an item: update its recipe
        self.update_button.setEnabled(self.result is not None)

    def send_to_editor(self):
        if self.host is not None and self.result is not None and self.sprite_mode:
            name = os.path.splitext(os.path.basename(self.source_path))[0] if self.source_path else "sprites"
            self.host.open_bank(self.result, name)

    # ---- files -------------------------------------------------------------------
    def load_image(self, image, path=None):
        """Use a Pillow image as the picture to convert (also used by the tests)."""
        self.source = image.convert("RGBA")
        self.source_path = path
        self.setWindowTitle("STOS Picture Converter - %s" % (os.path.basename(path) if path else "picture"))
        self.title_changed.emit(self.tab_title())
        self.refresh()

    def strip_palette(self):
        """The 16 colours for the workbench palette strip (None until something is converted)."""
        return self.result.palette if self.result is not None else None

    def tab_title(self):
        if self.recipe:
            return "%s (recipe)" % self.recipe
        return os.path.basename(self.source_path) if self.source_path else "picture"

    def load(self, path):
        """Open a picture (PNG, JPEG, ... or an ST screen .neo / .pi1 / .pac / packed .mbk). True if it worked."""
        try:
            image = open_picture(path)                              # an ST picture becomes an ordinary image
        except (OSError, ValueError) as exc:
            messages.error(self, "Cannot open %s" % os.path.basename(path), str(exc),
                           "Use a PNG, JPEG, BMP or GIF picture, or an ST screen (.NEO, .PI1, .PAC) that is not damaged.")
            return False
        self.load_image(image, path)
        return True

    open_path = load                     # the name the workbench uses for every kind of page

    def confirm_discard(self):
        return True                      # nothing to lose: the converter keeps no unsaved work

    # ---- menus: used by the window itself or by the workbench ------------
    def _make_menus(self):
        self.file_menu = QMenu("&File", self)
        self.open_menu_action = QAction("Open picture...", self)
        if not self.embedded:            # in the workbench its Open (Ctrl+O) opens a new tab instead
            self.open_menu_action.setShortcut(QKeySequence.Open)
        self.open_menu_action.triggered.connect(self.open_dialog)
        self.save_menu_action = QAction("Save...", self)
        self.save_menu_action.setShortcut(QKeySequence.Save)
        self.save_menu_action.triggered.connect(self.save_dialog)
        for act in (self.open_menu_action, self.save_menu_action):
            self.file_menu.addAction(act)
            self.addAction(act)          # shortcut works while this window / tab is visible

    def attach_menus(self):
        self.menuBar().addMenu(self.file_menu)
        self.menuBar().addMenu(theme.view_menu(self))
        self.menuBar().addMenu(help_menu.help_menu(self, lambda: [self]))

    def file_actions(self):
        """Actions for the File menu of the workbench (the workbench provides Open itself)."""
        return [self.save_menu_action]

    def page_menus(self):
        return []

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open picture", "", PICTURE_TYPES)
        if path:
            self.load(path)

    def default_save_name(self):
        stem = os.path.splitext(self.source_path)[0] if self.source_path else "picture"
        return stem + (".MBK" if self.sprite_mode else ".PI1")

    def save_dialog(self):
        if self.result is None:
            return
        filters = "STOS banks (*.MBK *.SPR)" if self.sprite_mode else "ST screens (*.PI1 *.NEO *.PAC *.MBK)"
        path, _ = QFileDialog.getSaveFileName(self, "Save", self.default_save_name(), filters)
        if path:
            self.save_to(path)

    def save_to(self, path):
        """Write the result; the type comes from the file name. Returns True when it worked."""
        try:
            if self.sprite_mode:
                save_sprite_bank(self.result, path)
            else:
                save_screen(self.result, path)
        except (OSError, ValueError) as exc:
            messages.error(self, "Cannot save the file", str(exc), "Check that the folder exists and that you may write to it.")
            return False
        self.info.setText("Saved %s" % path)
        messages.say(self, "Saved %s" % os.path.basename(path))
        self.saved.emit(path)
        return True

    def palette_line_text(self):
        return palette_line(self.result.palette) if self.result is not None else ""

    def copy_palette_line(self):
        QApplication.clipboard().setText(self.palette_line_text())
        self.info.setText("Copied: " + self.palette_line_text())
        messages.say(self, "Copied the PALETTE line")

    # ---- drag and drop ---------------------------------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            self.load(urls[0].toLocalFile())


def main(argv=None):
    argv = sys.argv if argv is None else argv
    app = QApplication(argv)
    theme.apply(app)
    window = ConverterWindow()
    layout_memory.remember(window, "converter")
    if len(argv) > 1:
        window.load(argv[1])
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
