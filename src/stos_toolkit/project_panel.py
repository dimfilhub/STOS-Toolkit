"""The project panel of the workbench: the items of a project with their status, the project's files, and a build log.

It only shows things and reports what you click as signals; the workbench does the work (see workbench.py).
"""
import os

from PySide6.QtCore import QDir, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QFileSystemModel, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter,
                               QStackedWidget, QTreeView, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import project as pj, theme

FILE_FILTERS = ["*.mbk", "*.spr", "*.neo", "*.pi1", "*.pac", "*.png", "*.jpg", "*.jpeg", "*.gif", "*.bmp",
                "*.json", "*.stos", "*.asc"]
# status -> theme colour of its dot (the words next to the dot are in the normal text colour, so they stay readable)
STATUS_COLOURS = {pj.UP_TO_DATE: "good", pj.OUT_OF_DATE: "warn", pj.MISSING: "rule",
                  pj.EDITED: "bad", pj.UNMANAGED: "bad", pj.NO_SOURCE: "bad", pj.FAILED: "bad"}
EMPTY_PROJECT = ("A project is a folder with your pictures and a stos-toolkit.json that remembers how each file is built.\n\n"
                 "Open a folder to see its files and build its graphics, or start a new project.")
NO_ITEMS = ("Nothing to build yet.\n\nOpen a picture in a converter tab and choose Project, Add picture to project.")


def status_icon(colour):
    """A small round dot in the status colour. (The text colour alone is hidden when a row is selected: Qt then
    draws the text in the selection colour. The dot always shows.)"""
    pixmap = QPixmap(14, 14)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(colour))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(1, 1, 12, 12)
    painter.end()
    return QIcon(pixmap)


class ProjectPanel(QWidget):
    open_project_requested = Signal()
    new_project_requested = Signal()
    open_file_requested = Signal(str)          # a file was double-clicked in the file list
    edit_item_requested = Signal(str)          # an item was double-clicked (its name)
    build_requested = Signal(list)             # names of the items to build ([] = all)
    refresh_requested = Signal()

    def __init__(self):
        super().__init__()
        self.project = None
        self.title = QLabel("No project open")
        self.title.setProperty("role", "title")
        self.title.setWordWrap(True)
        open_button = QPushButton("Open...")
        open_button.clicked.connect(self.open_project_requested)
        new_button = QPushButton("New...")
        new_button.clicked.connect(self.new_project_requested)
        head = QHBoxLayout()
        head.addWidget(open_button)
        head.addWidget(new_button)

        self.items = QTreeWidget()
        self.items.setHeaderLabels(["Item", "Output", "Status"])
        self.items.setRootIsDecorated(False)
        self.items.itemDoubleClicked.connect(lambda it, col: self.edit_item_requested.emit(it.data(0, Qt.UserRole)))
        self.items.setToolTip("Double-click an item to edit how it is made")
        self.build_all = QPushButton("Build all")
        self.build_all.clicked.connect(lambda: self.build_requested.emit([]))
        self.build_selected = QPushButton("Build selected")
        self.build_selected.clicked.connect(self.emit_build_selected)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_requested)
        buttons = QHBoxLayout()
        for b in (self.build_all, self.build_selected, refresh):
            buttons.addWidget(b)
        items_box = QWidget()
        il = QVBoxLayout(items_box)
        il.setContentsMargins(0, 0, 0, 0)
        il.addWidget(QLabel("Items (stos-toolkit.json)"))
        self.no_items = self.message(NO_ITEMS)                       # shown instead of an empty table
        self.items_stack = QStackedWidget()
        self.items_stack.addWidget(self.items)
        self.items_stack.addWidget(self.no_items)
        il.addWidget(self.items_stack)
        il.addLayout(buttons)

        self.model = QFileSystemModel(self)
        self.model.setFilter(QDir.AllDirs | QDir.NoDotAndDotDot | QDir.Files)      # hidden folders (.stos-toolkit) stay out
        self.model.setNameFilters(FILE_FILTERS)
        self.model.setNameFilterDisables(False)                                       # hide other files instead of greying them
        self.files = QTreeView()
        self.files.setModel(self.model)
        for column in (1, 2, 3):
            self.files.hideColumn(column)                                             # only the name
        self.files.setHeaderHidden(True)
        self.files.doubleClicked.connect(self.on_file_double_clicked)
        self.model.directoryLoaded.connect(self.expand_top_folders)
        files_box = QWidget()
        fl = QVBoxLayout(files_box)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.addWidget(QLabel("Files"))
        fl.addWidget(self.files)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(500)
        self.log_view.setPlaceholderText("What a build did appears here.")
        log_box = QWidget()
        ll = QVBoxLayout(log_box)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("Build log"))
        ll.addWidget(self.log_view)

        splitter = QSplitter(Qt.Vertical)
        for box in (items_box, files_box, log_box):
            splitter.addWidget(box)
        splitter.setSizes([260, 260, 120])
        self.empty = self.message(EMPTY_PROJECT)                     # no project: say what a project is, hide the empty lists
        self.body = QStackedWidget()
        self.body.addWidget(self.empty)
        self.body.addWidget(splitter)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(theme.SPACE, theme.SPACE, theme.SPACE, theme.SPACE)
        layout.setSpacing(theme.SPACE)
        layout.addWidget(self.title)
        layout.addLayout(head)
        layout.addWidget(self.body, 1)
        self.set_project(None)

    @staticmethod
    def message(text):
        """A wrapped note at the top of an area (an empty state)."""
        label = QLabel(text)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        label.setProperty("role", "muted")
        return label

    # ---- showing a project -----------------------------------------------------------
    def set_project(self, project):
        self.project = project
        have = project is not None
        self.title.setText(os.path.basename(project.root) if have else "No project open")
        self.title.setToolTip(project.root if have else "")
        self.items.clear()
        self.body.setCurrentIndex(1 if have else 0)
        self.items_stack.setCurrentIndex(0 if self.items.topLevelItemCount() else 1)
        for button in (self.build_all, self.build_selected):
            button.setEnabled(have)
        if have:
            self.model.setRootPath(project.root)
            self.files.setRootIndex(self.model.index(project.root))
        else:
            self.files.setRootIndex(self.model.index(""))
            self.model.setRootPath("")

    def expand_top_folders(self, path):
        """When the project folder has been read, open its folders (art/, assets/...) so their files show."""
        if self.project is None or os.path.abspath(path) != self.project.root:
            return
        root = self.model.index(self.project.root)
        for row in range(self.model.rowCount(root)):
            index = self.model.index(row, 0, root)
            if self.model.isDir(index):
                self.files.expand(index)

    def show_statuses(self, rows):
        """rows: [(item, status, detail)] from project.statuses(); keeps the selection."""
        selected = self.selected_name()
        self.items.clear()
        self.items_stack.setCurrentIndex(0 if rows else 1)
        for item, status, detail in rows:
            row = QTreeWidgetItem([item.name, os.path.basename(item.output), status])
            row.setData(0, Qt.UserRole, item.name)
            row.setIcon(2, status_icon(theme.colour(STATUS_COLOURS.get(status, "rule"))))   # a dot: visible when the row is selected
            row.setToolTip(0, "%s: %s -> %s" % (item.type, ", ".join(item.sources), item.output))
            if detail:
                row.setToolTip(2, detail)
            self.items.addTopLevelItem(row)
            if item.name == selected:
                self.items.setCurrentItem(row)
        for column in range(3):
            self.items.resizeColumnToContents(column)

    def selected_name(self):
        current = self.items.currentItem()
        return current.data(0, Qt.UserRole) if current is not None else None

    def log(self, text):
        self.log_view.appendPlainText(text)

    # ---- clicks ----------------------------------------------------------------------------
    def emit_build_selected(self):
        name = self.selected_name()
        if name is not None:
            self.build_requested.emit([name])

    def on_file_double_clicked(self, index):
        if not self.model.isDir(index):
            self.open_file_requested.emit(self.model.filePath(index))
