"""The workbench: all tools in one window, one tab per document.

Start it with:   .venv/bin/stos-toolkit workbench [--project FOLDER [--assets-folder NAME]] [file ...]

Each tab is one of the tools: the sprite editor (a bank .MBK / .SPR) or the picture converter (a PNG / JPEG
picture, an ST screen .neo / .pi1 / .pac, or a bank that holds a packed screen).  The tools also still run as
windows of their own (stos-toolkit sprite-editor, stos-toolkit converter).

What the workbench adds: one window, one menu bar that follows the active tab, "Open" that picks the right tool
for a file, drag and drop, and actions between tools (the converter can send sprites to a new Sprites tab).

A page (a tab) is any widget that has these methods:
    tab_title()            text for the tab ("name *" when there are unsaved changes)
    title_changed          signal(str), emitted when that text changes
    file_actions()         QActions to show in the File menu while the tab is active (Save, Export...)
    page_menus()           other QMenus to show in the menu bar while the tab is active (Edit...)
    open_path(path)        load a file; returns True when it worked
    confirm_discard()      True if the tab may be closed (asks the user when there are unsaved changes)
and the workbench sets page.host = the workbench.
"""
import json
import os
import sys

from PySide6.QtCore import QEvent, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QDockWidget, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QPushButton,
                               QStackedWidget, QTabBar, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from . import help_menu, layout_memory, messages, packed, theme
from .palette_strip import PaletteStrip
from . import project as pj
from .build_tool import MARKS
from .project_panel import ProjectPanel
from .sprite_model import EditorModel

SPRITE_TYPES = (".mbk", ".spr")
PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".neo", ".pi1", ".pac")
OPEN_FILTER = ("All supported files (*.mbk *.spr *.png *.jpg *.jpeg *.bmp *.gif *.neo *.pi1 *.pac);;"
               "Sprite banks (*.mbk *.spr);;Pictures and ST screens (*.png *.jpg *.jpeg *.bmp *.gif *.neo *.pi1 *.pac)")


def tool_for(path):
    """Which tool opens this file: 'sprites', 'converter', or None when the type is not known."""
    ext = os.path.splitext(path)[1].lower()
    if ext in PICTURE_TYPES:
        return "converter"
    if ext in SPRITE_TYPES:
        try:
            with open(path, "rb") as f:
                head = f.read(80)
        except OSError:
            return "sprites"                      # let the sprite editor report the problem
        if packed.MAGIC in head and bytes.fromhex("19861987") not in head:
            return "converter"                    # a bank that holds a packed picture, not sprites
        return "sprites"
    return None


class AddToProjectDialog(QDialog):
    """Asks for the item name and the output file name when a converted picture is added to a project."""

    def __init__(self, parent, name, output, kind):
        super().__init__(parent)
        self.setWindowTitle("Add to project")
        self.name_edit = QLineEdit(name)
        self.output_edit = QLineEdit(output)
        form = QFormLayout(self)
        form.addRow(QLabel("The picture is copied into the project's art folder if it is not in the project yet.\n"
                           "The result is built into the output file, and the settings are saved in stos-toolkit.json."))
        form.addRow("Item name", self.name_edit)
        form.addRow("Output file", self.output_edit)
        ends = ".MBK or .SPR (a sprite bank)" if kind == "sprites" else ".MBK, .PI1, .PAC or .NEO (an ST screen)"
        hint = QLabel("Atari name: up to 8 letters, a dot, up to 3 letters. Ends in %s." % ends)
        hint.setProperty("role", "muted")
        form.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def name(self):
        return self.name_edit.text().strip()

    def output(self):
        return self.output_edit.text().strip()


class WorkbenchWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.project = None                           # the open project (project.Project) or None
        self.setWindowTitle("STOS Toolkit")
        self.resize(1300, 820)
        self.setAcceptDrops(True)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setMovable(True)
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.stack = QStackedWidget()                 # page 0 = welcome (no tabs open), page 1 = the tabs
        self.stack.addWidget(self.make_welcome())
        self.stack.addWidget(self.tabs)
        self.strip = PaletteStrip()                   # the colours of the open file, under the tabs
        self.strip.setVisible(False)
        centre = QWidget()
        column = QVBoxLayout(centre)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.stack, 1)
        column.addWidget(self.strip)
        self.setCentralWidget(centre)

        # actions of the workbench itself
        self.act_new_sprites = self.action("New sprite bank", self.new_sprite_bank, QKeySequence.New)
        self.act_new_converter = self.action("New converter", self.new_converter, "Ctrl+Shift+N")
        self.act_open = self.action("Open...", self.open_dialog, QKeySequence.Open)
        self.act_close = self.action("Close tab", lambda: self.close_tab(self.tabs.currentIndex()), QKeySequence.Close)
        self.act_quit = self.action("Quit", self.close, QKeySequence.Quit)
        self.file_menu = QMenu("&File", self)
        self.menuBar().addMenu(self.file_menu)
        self.recent_menu = QMenu("Open recent", self)
        self.recent_menu.aboutToShow.connect(self.fill_recent_menu)
        self.keep_recent = False                      # only the program's main() turns this on (tests leave the list alone)
        self.make_project_ui()
        self.page_menu_objects = []                   # the menus of the active tab, currently in the menu bar
        self.view_menu = theme.view_menu(self)
        self.view_menu.insertAction(self.view_menu.actions()[0], self.act_show_panel)   # Show project panel, then Theme
        self.view_menu.insertSeparator(self.view_menu.actions()[1])
        self.help_menu = help_menu.help_menu(self, lambda: [self] + ([self.current_page()] if self.current_page() else []))
        self.rebuild_menus()

    # ---- the project panel and menu -----------------------------------------------------------
    def make_project_ui(self):
        self.panel = ProjectPanel()
        self.project_dock = QDockWidget("Project", self)
        self.project_dock.setObjectName("project")                    # needed to save the panel layout
        self.project_dock.setWidget(self.panel)
        self.project_dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.project_dock)
        self.panel.open_project_requested.connect(self.open_project_dialog)
        self.panel.new_project_requested.connect(self.new_project)
        self.panel.open_file_requested.connect(self.open_file)
        self.panel.edit_item_requested.connect(self.edit_recipe)
        self.panel.build_requested.connect(lambda names: self.build(names or None))
        self.panel.refresh_requested.connect(self.refresh_statuses)
        self.panel.items.currentItemChanged.connect(lambda *_: self.update_project_actions())

        menu = QMenu("&Project", self)
        self.menuBar().addMenu(menu)
        self.act_open_project = self.action("Open project...", self.open_project_dialog)
        self.act_new_project = self.action("New project...", self.new_project)
        self.act_close_project = self.action("Close project", self.close_project)
        self.act_build_all = self.action("Build all", lambda: self.build(None), "Ctrl+B")
        self.act_build_selected = self.action("Build selected item", self.build_selected)
        self.act_refresh = self.action("Refresh status", self.refresh_statuses, "F5")
        self.act_add = self.action("Add picture to project...", lambda: self.add_to_project(self.current_page()))
        self.act_edit = self.action("Edit recipe of selected item", lambda: self.edit_recipe(None))
        self.act_show_panel = self.project_dock.toggleViewAction()
        self.act_show_panel.setText("Show project panel")
        for act in (self.act_open_project, self.act_new_project, self.act_close_project, None, self.act_build_all,
                    self.act_build_selected, self.act_refresh, None, self.act_add, self.act_edit):
            menu.addSeparator() if act is None else menu.addAction(act)
        self.project_menu = menu
        self.update_project_actions()

    def update_project_actions(self):
        have = self.project is not None
        page = self.current_page()
        is_converter = page is not None and hasattr(page, "add_button")
        selected = self.panel.selected_name() is not None
        self.act_close_project.setEnabled(have)
        self.act_build_all.setEnabled(have)
        self.act_build_selected.setEnabled(have and selected)
        self.act_refresh.setEnabled(have)
        self.act_edit.setEnabled(have and selected)
        self.act_add.setEnabled(have and is_converter and getattr(page, "recipe", None) is None)

    def open_project_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Open project folder (it contains stos-toolkit.json)")
        if folder:
            self.open_project(folder, remember=True)

    def new_project(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose or create the folder of the new project")
        if folder:
            self.setup_project(folder, ask=False)                 # you chose "New project": no need to ask again

    def setup_project(self, folder, assets=None, ask=True):
        """Open the project in a folder, starting one first if the folder has none.

        With ask=True (when the workbench is started on a folder, e.g. by STOS Studio) a folder without a manifest
        triggers one question: create the Toolkit files here? Only your answer "Yes" writes anything.
        Returns True when a project is open afterwards."""
        folder = os.path.abspath(os.path.expanduser(folder))
        if not os.path.isdir(folder):
            messages.error(self, "Cannot open the project", "%s is not a folder." % folder, "Choose a folder.")
            return False
        if not os.path.exists(os.path.join(folder, pj.MANIFEST_NAME)):
            name = assets or pj.DEFAULT_ASSETS
            if ask:
                if not messages.ask(
                        self, "Start a Toolkit project here?",
                        "%s\n\nThis folder is not a STOS-Toolkit project yet.\n\nStarting one adds %s, a folder %s/ for "
                        "your pictures and a folder %s/ for the built files. Your other files are not touched."
                        % (folder, pj.MANIFEST_NAME, pj.DEFAULT_ART, name), "Create project files"):
                    return False
            try:
                pj.init_project(folder, assets=name)
            except (pj.ProjectError, OSError) as exc:
                messages.error(self, "Cannot start the project", str(exc), "Check that you may write to this folder.")
                return False
            self.offer_gitignore(folder)
        return self.open_project(folder, remember=True)

    def offer_gitignore(self, folder):
        """The Toolkit keeps a small state folder in the project: offer to list it in an existing .gitignore."""
        if pj.gitignore_needs_state_folder(folder):
            if messages.ask(
                    self, "Add to .gitignore?",
                    "The Toolkit keeps notes about the last build in %s. They are not worth keeping in git.\n\n"
                    "Add that folder to this project's .gitignore?" % pj.STATE_IGNORE, "Add to .gitignore", "Not now"):
                try:
                    pj.add_state_folder_to_gitignore(folder)
                except OSError as exc:
                    messages.warn(self, "Cannot change .gitignore", str(exc), "Add the line yourself if you want it.")

    def open_project(self, path, remember=False):
        """Open the project in a folder. Returns True when it worked (problems are shown to the user)."""
        try:
            project = pj.Project.load(path)
        except pj.ProjectError as exc:
            messages.error(self, "Cannot open the project", str(exc), "Check that the folder has a valid stos-toolkit.json.")
            return False
        self.project = project
        self.panel.set_project(project)
        self.panel.log("opened %s" % project.root)
        messages.say(self, "Opened the project %s" % os.path.basename(project.root))
        self.setWindowTitle("STOS Toolkit - %s" % os.path.basename(project.root))
        self.refresh_statuses()
        self.update_converters()
        if remember:
            self.remember_project(project.root)
        self.add_recent("project", project.root)
        return True

    def close_project(self):
        self.project = None
        self.panel.set_project(None)
        self.setWindowTitle("STOS Toolkit")
        self.update_converters()
        self.forget_project()                        # the next start does not reopen it
        self.update_project_actions()

    @staticmethod
    def remember_project(path):
        QSettings("STOS-Toolkit", "Workbench").setValue("lastProject", path)

    @staticmethod
    def forget_project():
        QSettings("STOS-Toolkit", "Workbench").remove("lastProject")

    def update_converters(self):
        """The converter tabs show or hide their project buttons."""
        for i in range(self.tabs.count()):
            page = self.tabs.widget(i)
            if hasattr(page, "add_button"):
                page.update_buttons()
        self.update_project_actions()

    def reload_manifest(self):
        """Read the manifest again (it may have been edited by hand). On a problem the old one stays and the log says why."""
        if self.project is None:
            return False
        try:
            self.project = pj.Project.load(self.project.root)
            self._last_manifest_problem = None
            return True
        except pj.ProjectError as exc:
            if str(exc) != getattr(self, "_last_manifest_problem", None):      # say it once, not at every refresh
                self.panel.log("manifest problem: %s" % exc)
            self._last_manifest_problem = str(exc)
            return False

    def refresh_statuses(self):
        if self.project is None:
            self.panel.show_statuses([])
        else:
            self.reload_manifest()
            self.panel.show_statuses(pj.statuses(self.project))
        self.update_project_actions()

    def build_selected(self):
        name = self.panel.selected_name()
        if name is not None:
            self.build([name])

    def build(self, names=None, force=False):
        """Build the project (all items, or the named ones). Items that were changed by hand are only
        overwritten after asking."""
        if self.project is None:
            return
        self.reload_manifest()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            results = pj.build(self.project, names, force)
        except pj.ProjectError as exc:
            messages.error(self, "Cannot build the project", str(exc), "Fix stos-toolkit.json and build again.")
            return
        finally:
            QApplication.restoreOverrideCursor()
        for r in results:
            self.panel.log(("%s %-24s %s" % (MARKS.get(r.status, r.status), r.output, r.message)).rstrip())
        refused = [r for r in results if r.status in (pj.EDITED, pj.UNMANAGED)]
        if refused and not force:
            text = ("These files were changed by hand, or were not built by this project:\n\n%s\n\n"
                    "Building them again replaces your changes." % "\n".join(r.output for r in refused))
            if messages.ask(self, "Overwrite changed files?", text, "Overwrite files", "Keep my files"):
                self.build([r.name for r in refused], force=True)
                return
        self.refresh_statuses()
        built = sum(1 for r in results if r.status == pj.BUILT)
        failed = sum(1 for r in results if r.status == pj.FAILED)
        messages.say(self, "Built %d item(s)%s" % (built, ", %d failed (see the build log)" % failed if failed else ""))

    def edit_recipe(self, name=None):
        """Open the source picture of a project item in a Converter tab, with the settings saved for it."""
        name = name or self.panel.selected_name()
        if self.project is None or name is None:
            return
        try:
            item = self.project.item(name)
        except pj.ProjectError as exc:
            messages.error(self, "Cannot edit the recipe", str(exc))
            return
        for i in range(self.tabs.count()):                       # already being edited: show that tab
            if getattr(self.tabs.widget(i), "recipe", None) == name:
                self.tabs.setCurrentIndex(i)
                return
        if item.type == "copy":
            self.open_file(self.project.resolve(item.output))   # nothing to edit in a copy: open the file
            return
        page = self.new_converter_page()
        if not page.load_recipe(self.project, item):
            self.discard_page(page)

    def add_to_project(self, page):
        """Add the picture of a Converter tab, with its current settings, to the project and build it."""
        if self.project is None or page is None or not hasattr(page, "add_button"):
            return
        if page.result is None or not page.source_path:
            messages.inform(self, "Nothing to add yet", "There is no converted picture to add.",
                            "Open a picture first and check that the options give a result.")
            return
        kind = "sprites" if page.sprite_mode else "screen"
        stem = os.path.splitext(os.path.basename(page.source_path))[0]
        try:
            settings = pj.settings_for_manifest(self.project, page.current_settings())
        except pj.ProjectError as exc:
            messages.warn(self, "Cannot add to the project", str(exc))
            return
        name, output = pj.unique_item_name(self.project, stem), pj.default_output_path(self.project, stem, kind)
        while True:
            dialog = AddToProjectDialog(self, name, output, kind)
            if dialog.exec() != QDialog.Accepted:
                return
            name, output = dialog.name(), dialog.output()
            try:
                source = pj.import_source(self.project, page.source_path)
                item = pj.add_item(self.project, name, kind, [source], output, settings)
                break
            except pj.ProjectError as exc:
                messages.warn(self, "Cannot add to the project", str(exc), "Change the name or the output file and try again.")
        page.recipe = item.name
        page.source_path = self.project.resolve(source)
        page.title_changed.emit(page.tab_title())
        page.update_buttons()
        self.panel.log("added %s to the project" % item.name)
        self.build([item.name])

    def update_recipe(self, page):
        """Save the settings of a recipe tab in the manifest and rebuild that item."""
        if self.project is None or getattr(page, "recipe", None) is None:
            return
        try:
            item = self.project.item(page.recipe)
            if page.sprite_mode != (item.type == "sprites"):
                raise pj.ProjectError("item %r is a %s: switch to its options tab first" % (
                    item.name, "sprite bank" if item.type == "sprites" else "screen"))
            pj.set_item_settings(self.project, item.name, pj.settings_for_manifest(self.project, page.current_settings()))
        except pj.ProjectError as exc:
            messages.warn(self, "Cannot update the recipe", str(exc))
            return
        self.panel.log("updated the recipe of %s" % item.name)
        self.build([item.name])

    # ---- building the window ---------------------------------------------------------
    def action(self, text, slot, shortcut=None):
        act = QAction(text, self)
        if shortcut:
            act.setShortcut(shortcut)
        act.triggered.connect(lambda *_: slot())
        self.addAction(act)                           # works while the window is active, whichever menu is shown
        return act

    def make_welcome(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addStretch()
        title = QLabel("<h2>STOS Toolkit</h2>Open a file, drop one on this window, or start something new.")
        title.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)
        row = QHBoxLayout()
        row.addStretch()
        for text, slot in (("New sprite bank", self.new_sprite_bank), ("Convert a picture...", self.new_converter_dialog),
                           ("Open file...", self.open_dialog)):
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, f=slot: f())
            row.addWidget(button)
        row.addStretch()
        lay.addLayout(row)
        lay.addStretch()
        return page

    # ---- menus follow the active tab -----------------------------------------------------
    def current_page(self):
        return self.tabs.currentWidget() if self.tabs.count() else None

    def on_tab_changed(self, index):
        self.stack.setCurrentIndex(1 if self.tabs.count() else 0)
        self.update_strip()
        self.rebuild_menus()
        if self.project is not None:                  # (cheap) so the panel is right when you look at it again
            self.refresh_statuses()

    def update_strip(self):
        """Show the colours of the active tab under the tabs (hidden when there is no palette yet)."""
        page = self.current_page()
        palette = page.strip_palette() if page is not None and hasattr(page, "strip_palette") else None
        self.strip.setVisible(palette is not None)
        if palette is not None:
            self.strip.set_palette(palette)

    def rebuild_menus(self):
        page = self.current_page()
        for act in list(self.file_menu.actions()):
            self.file_menu.removeAction(act)
        for act in (self.act_new_sprites, self.act_new_converter, self.act_open):
            self.file_menu.addAction(act)
        self.file_menu.addMenu(self.recent_menu)
        extra = page.file_actions() if page is not None else []
        if extra:
            self.file_menu.addSeparator()
            for act in extra:
                self.file_menu.addAction(act)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.act_close)
        self.file_menu.addAction(self.act_quit)
        bar = self.menuBar()
        for menu in self.page_menu_objects:           # the menus of the tab we left
            bar.removeAction(menu.menuAction())
        self.page_menu_objects = list(page.page_menus()) if page is not None else []
        for menu in self.page_menu_objects:
            bar.addMenu(menu)
        for menu in (self.view_menu, self.help_menu):     # View, then Help: always last
            bar.removeAction(menu.menuAction())
            bar.addMenu(menu)
        self.act_close.setEnabled(page is not None)
        if hasattr(self, "panel"):
            self.update_project_actions()

    # ---- tabs -----------------------------------------------------------------------
    def add_page(self, page, title):
        page.host = self
        index = self.tabs.addTab(page, title)
        self.tabs.tabBar().setTabButton(index, QTabBar.RightSide, self.close_button(page))
        page.title_changed.connect(lambda text, p=page: self.tabs.setTabText(self.tabs.indexOf(p), text))
        page.palette_changed.connect(lambda p=page: self.update_strip() if p is self.current_page() else None)
        if hasattr(page, "saved"):                    # a file was saved in the tab: its project status may have changed
            page.saved.connect(lambda path: self.refresh_statuses())
        self.tabs.setCurrentIndex(index)
        self.stack.setCurrentIndex(1)
        return page

    def new_sprite_page(self, model=None):
        from .sprite_editor import MainWindow          # imported when needed: starting the workbench stays quick
        page = MainWindow(model, embedded=True)
        return self.add_page(page, page.tab_title())

    def new_converter_page(self):
        from .converter_window import ConverterWindow
        page = ConverterWindow(embedded=True)
        return self.add_page(page, page.tab_title())

    def new_sprite_bank(self):
        self.new_sprite_page()

    def new_converter(self):
        self.new_converter_page()

    def new_converter_dialog(self):
        """'Convert a picture...' on the welcome page: pick a picture, open it in a new converter tab."""
        path, _ = QFileDialog.getOpenFileName(self, "Open picture", "", OPEN_FILTER)
        if path:
            self.open_file(path)

    def page_path(self, page):
        return getattr(getattr(page, "model", None), "path", None) or getattr(page, "source_path", None)

    def open_file(self, path):
        """Open a file in the right tool (a new tab, or the tab that already has it). Returns True when it worked."""
        path = os.path.abspath(path)
        for i in range(self.tabs.count()):
            existing = self.page_path(self.tabs.widget(i))
            if existing and os.path.abspath(existing) == path:
                self.tabs.setCurrentIndex(i)
                return True
        kind = tool_for(path)
        if kind is None:
            messages.warn(self, "Cannot open %s" % os.path.basename(path), "The workbench does not open this kind of file.",
                          "It opens .MBK, .SPR, .PNG, .JPG, .BMP, .GIF, .NEO, .PI1 and .PAC files.")
            return False
        page = self.new_sprite_page() if kind == "sprites" else self.new_converter_page()
        if page.open_path(path):
            self.tabs.setTabText(self.tabs.indexOf(page), page.tab_title())
            self.add_recent("file", path)
            return True
        self.discard_page(page)                       # it could not be opened: no empty tab left behind
        return False

    # ---- File > Open recent -----------------------------------------------------------------
    def add_recent(self, kind, path):
        """Put a file or project at the top of the Open recent list (kind: "file" or "project")."""
        if not self.keep_recent:
            return
        entries = [e for e in read_recent() if e != [kind, path]]
        write_recent([[kind, path]] + entries[:RECENT_COUNT - 1])

    def fill_recent_menu(self):
        """Filled each time the menu opens; files and folders that are gone are left out."""
        self.recent_menu.clear()
        entries = [(kind, path) for kind, path in read_recent() if os.path.exists(path)]
        for kind, path in entries:
            name = os.path.basename(path.rstrip(os.sep))
            text = "%s (project)" % name if kind == "project" else name
            act = self.recent_menu.addAction("%s    %s" % (text, short_folder(path)))
            act.setToolTip(path)
            act.triggered.connect(lambda _=False, k=kind, p=path: self.open_recent(k, p))
        if not entries:
            self.recent_menu.addAction("No recent files").setEnabled(False)
        self.recent_menu.addSeparator()
        clear = self.recent_menu.addAction("Clear list", lambda: write_recent([]))
        clear.setEnabled(bool(entries))

    def open_recent(self, kind, path):
        if kind == "project":
            self.open_project(path, remember=True)
        else:
            self.open_file(path)

    def open_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Open", "", OPEN_FILTER)
        for path in paths:
            self.open_file(path)

    def open_bank(self, bank, name="sprites"):
        """Show a sprite bank (made by another tool, not saved yet) in a new Sprites tab."""
        model = EditorModel(bank)
        model.dirty = True                            # new work that has not been saved
        page = self.new_sprite_page(model)
        page.display_name = name
        page.update_title()
        return page

    def discard_page(self, page):
        index = self.tabs.indexOf(page)
        if index >= 0:
            self.tabs.removeTab(index)
        page.deleteLater()
        self.on_tab_changed(self.tabs.currentIndex())

    def close_button(self, page):
        """A plain x for a tab (Qt's own close button is drawn small and odd with the theme)."""
        button = QToolButton()
        button.setObjectName("tabClose")                  # styled in theme.py
        button.setText("\u00d7")
        button.setToolTip("Close tab")
        button.setFixedSize(22, 22)
        button.setFocusPolicy(Qt.NoFocus)
        button.clicked.connect(lambda: self.close_tab(self.tabs.indexOf(page)))
        holder = QWidget()                                # a little space between the x and the tab's edge
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(4, 0, 6, 0)
        layout.addWidget(button)
        return holder

    def close_tab(self, index):
        if index < 0:
            return
        page = self.tabs.widget(index)
        if page.confirm_discard():
            self.discard_page(page)

    # ---- window ---------------------------------------------------------------------------
    def event(self, event):
        if event.type() == QEvent.WindowActivate and self.project is not None:
            QTimer.singleShot(0, self.refresh_statuses)       # files may have changed while another program was active
        return super().event(event)

    def closeEvent(self, event):
        for i in range(self.tabs.count()):
            self.tabs.setCurrentIndex(i)              # show the tab that asks
            if not self.tabs.widget(i).confirm_discard():
                event.ignore()
                return
        layout_memory.save(self)
        event.accept()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            self.open_file(url.toLocalFile())


def parse_arguments(args):
    """['--project', DIR, '--assets-folder', NAME, 'a.mbk', ...] -> (project folder or None, assets folder or None, files).
    Raises ValueError for an option without its value."""
    args, options, files = list(args), {}, []
    while args:
        arg = args.pop(0)
        if arg in ("--project", "--assets-folder"):
            if not args:
                raise ValueError("%s needs a value" % arg)
            options[arg] = args.pop(0)
        else:
            files.append(arg)
    return options.get("--project"), options.get("--assets-folder"), files


RECENT_COUNT = 10


def recent_store():
    return QSettings("STOS-Toolkit", "Workbench")       # (tests replace this with a temporary file)


def read_recent():
    """The Open recent list: [[kind, path], ...], newest first."""
    try:
        entries = json.loads(str(recent_store().value("recent", "[]")))
        return [e for e in entries if isinstance(e, list) and len(e) == 2]
    except ValueError:
        return []                                       # a damaged setting: start again


def write_recent(entries):
    recent_store().setValue("recent", json.dumps(entries))


def short_folder(path):
    """The folder of a path, with the home folder as ~ (shown next to the name in the menu)."""
    folder = os.path.dirname(path.rstrip(os.sep))
    home = os.path.expanduser("~")
    return "~" + folder[len(home):] if folder.startswith(home) else folder


def main(argv=None):
    argv = sys.argv if argv is None else argv
    try:
        project, assets, files = parse_arguments(argv[1:])
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    app = QApplication(argv[:1])
    theme.apply(app)
    window = WorkbenchWindow()
    window.keep_recent = True
    layout_memory.remember(window, "workbench", with_panels=True)
    if project is not None:                          # e.g. STOS Studio: open this folder, start a project there if needed
        window.setup_project(project, assets, ask=True)
    else:
        remembered = QSettings("STOS-Toolkit", "Workbench").value("lastProject")
        if remembered and os.path.exists(os.path.join(str(remembered), pj.MANIFEST_NAME)):
            window.open_project(str(remembered), remember=True)
    for path in files:
        window.open_file(path)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
