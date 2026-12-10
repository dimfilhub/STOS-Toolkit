"""The Help menu: the user's manual, a list of keyboard shortcuts, and About.

The manual is an HTML copy of docs/manual.md made by `python scripts/build_manual.py --html` and shipped with the
program, so Help works on an installed Toolkit too. The shortcut list is read from the window's own actions,
so it can never disagree with the menus.
"""
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHeaderView, QLabel, QMenu, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from . import __version__, messages, theme

MANUAL = os.path.join(os.path.dirname(__file__), "help", "manual.html")
GITHUB = "https://github.com/dimfilhub/STOS-Toolkit"

LINKS = {
    "github": GITHUB,
    "licence": GITHUB + "/blob/main/LICENSE",
    "font": "https://brailleinstitute.org/freefont",
    "ofl": "https://openfontlicense.org/",
    "kofi": "https://ko-fi.com/dimfil",
}


def about_sections():
    """The About text as (heading, rich text) pairs. Links are <a href="name">: `manual` opens the local manual,
    the others are web addresses from LINKS."""
    return [
        ("", "Graphic tools for making games in STOS BASIC on the Atari ST: sprites, screens and the graphics of a whole project."),
        ("Help", '<a href="manual">Read the user\'s manual</a>'),
        ("Source code", '<a href="github">%s</a><br>Free software under the <a href="licence">MIT licence</a>, by Dimitris Filios.' % GITHUB),
        ("Font", 'Text is set in <a href="font">Atkinson Hyperlegible</a>, made by the Braille Institute of America, '
                 'under the <a href="ofl">SIL Open Font License 1.1</a>.'),
        ("Support", 'If the Toolkit is useful to you, you can <a href="kofi">support it on Ko-fi</a>.'),
    ]


def open_link(parent, name):
    """A link of the About window: the local manual, or a web address."""
    if name == "manual":
        open_manual(parent)
    elif name in LINKS:
        QDesktopServices.openUrl(QUrl(LINKS[name]))


def shortcut_rows(*widgets):
    """(action text, shortcut) for every action of these widgets that has a shortcut, sorted by name, no duplicates."""
    seen, rows = set(), []
    for widget in widgets:
        for act in widget.findChildren(QAction):
            key = act.shortcut().toString()
            text = act.text().replace("&", "")
            if key and text and (text, key) not in seen:
                seen.add((text, key))
                rows.append((text, key))
    return sorted(rows)


def open_manual(parent):
    if not os.path.exists(MANUAL):
        messages.error(parent, "Cannot open the manual", "The manual file is missing from this installation.",
                       "Read docs/manual.md in the project folder, or see %s." % GITHUB)
    elif not QDesktopServices.openUrl(QUrl.fromLocalFile(MANUAL)):
        messages.error(parent, "Cannot open the manual", "The browser did not start.", "Open %s yourself." % MANUAL)


def show_shortcuts(parent, *widgets):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Keyboard shortcuts")
    rows = shortcut_rows(*widgets)
    table = QTableWidget(len(rows), 2)
    table.setHorizontalHeaderLabels(["Action", "Shortcut"])
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.setSelectionMode(QTableWidget.NoSelection)
    table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    for r, (text, key) in enumerate(rows):
        table.setItem(r, 0, QTableWidgetItem(text))
        table.setItem(r, 1, QTableWidgetItem(key))
    buttons = QDialogButtonBox(QDialogButtonBox.Close)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    layout.addWidget(table)
    layout.addWidget(buttons)
    dialog.resize(480, 520)
    dialog.exec()


def show_about(parent):
    dialog = QDialog(parent)
    dialog.setWindowTitle("About STOS Toolkit")
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 20, 24, 16)
    layout.setSpacing(theme.SPACE)
    title = QLabel("STOS Toolkit")
    title.setProperty("role", "title")
    version = QLabel("Version %s" % __version__)
    version.setProperty("role", "muted")
    layout.addWidget(title)
    layout.addWidget(version)
    for heading, text in about_sections():
        layout.addSpacing(theme.SPACE)
        if heading:
            label = QLabel(heading)
            label.setStyleSheet("font-weight: bold;")
            layout.addWidget(label)
        body = QLabel(text)
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)
        body.setOpenExternalLinks(False)                         # we decide: the manual is a local file
        body.linkActivated.connect(lambda name: open_link(dialog, name))
        body.setMinimumWidth(380)
        layout.addWidget(body)
    layout.addSpacing(theme.SPACE)
    buttons = QDialogButtonBox(QDialogButtonBox.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()


def help_menu(window, shortcut_sources):
    """The Help menu of a window. `shortcut_sources()` returns the widgets whose actions the shortcut list shows."""
    menu = QMenu("&Help", window)
    menu.addAction("User's manual", lambda: open_manual(window))
    menu.addAction("Keyboard shortcuts...", lambda: show_shortcuts(window, *shortcut_sources()))
    about = menu.addAction("About STOS Toolkit", lambda: show_about(window))
    about.setMenuRole(QAction.AboutRole)               # on the Mac Qt moves it into the application menu
    return menu
