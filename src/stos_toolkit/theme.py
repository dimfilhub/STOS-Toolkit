"""One look for every Toolkit window: colours, font, light / dark theme.

Every tool calls `apply(app)` once, right after it makes its QApplication. The theme is set on the whole
application (not widget by widget), so a tool in its own window and the same tool as a workbench tab look the same.

Colours come only from what the Atari ST can show: 3 bits per channel, so each channel is 0, 36, 73, 109, 146, 182,
219 or 255 (tests/test_theme.py checks this).
Text colours are checked against their backgrounds in tests/test_theme.py (WCAG contrast, at least 4.5).

The chosen mode ("system", "light" or "dark") is saved under one shared setting, so all tools agree.
"""
import os

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QActionGroup, QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QMenu

from . import app_icon

FONT_FAMILY = "Atkinson Hyperlegible"
FONT_FILES = ("AtkinsonHyperlegible-Regular.ttf", "AtkinsonHyperlegible-Bold.ttf", "AtkinsonHyperlegible-Italic.ttf")
FONT_SIZE = 13            # points; the old default was 9

SPACE = 8              # pixels: the gap between controls and the margin of a panel, the same in every window

MODES = ("system", "light", "dark")
MODE_NAMES = {"system": "Same as system", "light": "Light", "dark": "Dark"}

# name -> colour for each theme.
#   paper    window background          panel    lists, inputs, tab pages
#   ink      text                       muted    secondary text (on paper only)
#   rule     lines and borders          surround the grey frame around sprite art
#   accent   focus ring, active tab     select   selected row background (white text on it)
#   good / warn / bad: status dots and backgrounds, always next to a word (never text colours on paper)
LIGHT = {"paper": "#DBDBDB", "panel": "#FFFFFF", "ink": "#242424", "muted": "#494949", "rule": "#929292",
         "surround": "#494949", "accent": "#2449DB", "select": "#2449DB", "select_text": "#FFFFFF",
         "good": "#24DB49", "warn": "#FFB600", "bad": "#FF4924"}
DARK = {"paper": "#242424", "panel": "#494949", "ink": "#DBDBDB", "muted": "#B6B6B6", "rule": "#6D6D6D",
        "surround": "#494949", "accent": "#6D92FF", "select": "#2449DB", "select_text": "#FFFFFF",
        "good": "#24DB49", "warn": "#FFB600", "bad": "#FF4924"}
THEMES = {"light": LIGHT, "dark": DARK}

_current = {"name": "light"}          # the theme in use now (light or dark), for colour()


# ---- contrast (used by the tests) -------------------------------------------------------------
def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """WCAG contrast ratio of two '#rrggbb' colours: 1 (none) to 21 (black on white)."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ---- the saved choice -------------------------------------------------------------------------
def saved_mode():
    value = str(QSettings("STOS-Toolkit", "Theme").value("mode", "system"))
    return value if value in MODES else "system"


def resolve(mode, app=None):
    """'system' becomes 'light' or 'dark' by asking Qt (6.5 and later); anything unknown counts as light."""
    if mode in THEMES:
        return mode
    app = app or QApplication.instance()
    hints = app.styleHints() if app is not None else None
    if hints is not None and hasattr(hints, "colorScheme") and hints.colorScheme() == Qt.ColorScheme.Dark:
        return "dark"
    return "light"


def colour(name):
    """A colour of the theme in use, as a QColor (for painting)."""
    return QColor(THEMES[_current["name"]][name])


# ---- font -------------------------------------------------------------------------------------
def load_font():
    """Load the bundled font; returns its family, or None if the files are missing (the system font is used)."""
    folder = os.path.join(os.path.dirname(__file__), "fonts")
    loaded = [QFontDatabase.addApplicationFont(os.path.join(folder, f)) for f in FONT_FILES]
    return FONT_FAMILY if all(i >= 0 for i in loaded) else None


# ---- applying ---------------------------------------------------------------------------------
def _palette(t):
    p = QPalette()
    for role, key in ((QPalette.Window, "paper"), (QPalette.Base, "panel"), (QPalette.AlternateBase, "paper"),
                      (QPalette.WindowText, "ink"), (QPalette.Text, "ink"), (QPalette.ButtonText, "ink"),
                      (QPalette.ToolTipText, "ink"), (QPalette.ToolTipBase, "panel"), (QPalette.Button, "paper"),
                      (QPalette.Highlight, "select"), (QPalette.HighlightedText, "select_text"),
                      (QPalette.Link, "accent"), (QPalette.PlaceholderText, "muted"), (QPalette.Mid, "rule")):
        p.setColor(role, QColor(t[key]))
    # greyed-out controls: keep the text readable but clearly dimmer than normal text
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(t["rule"]))
    p.setColor(QPalette.Disabled, QPalette.Highlight, QColor(t["rule"]))
    return p


def _stylesheet(t):
    """Small on purpose: size and spacing, the focus ring, and the few 'role' labels. Colours come from the palette."""
    return """
QTabBar::tab { padding: 8px 18px; min-height: 22px; border: 1px solid %(rule)s; border-bottom: none; margin-right: 2px; }
QTabBar::tab:selected { background: %(panel)s; border-top: 3px solid %(accent)s; font-weight: bold; }
QTabBar::tab:!selected { background: %(paper)s; color: %(muted)s; }
QPushButton { padding: 6px 14px; min-height: 22px; }
QToolButton#tabClose { border: none; border-radius: 3px; padding: 0; font-size: 16pt; color: %(muted)s; }
QToolButton#tabClose:hover { background: %(rule)s; color: %(ink)s; }
QToolButton { padding: 6px 12px; }
QToolBar { spacing: 6px; padding: 4px; border: none; }
QToolBar QToolButton { min-width: 96px; border: 1px solid %(rule)s; border-radius: 3px; }
QToolBar QToolButton:checked { background: %(select)s; color: %(select_text)s; border-color: %(select)s; }
QMenu::item { padding: 6px 28px 6px 20px; }
QMenuBar::item { padding: 5px 10px; }
QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QToolButton:focus { border: 2px solid %(accent)s; }
QDockWidget::title { padding: 6px; font-weight: bold; }
QStatusBar { border-top: 1px solid %(rule)s; }
QLabel[role="muted"] { color: %(muted)s; }
QLabel[role="title"] { font-weight: bold; font-size: 15pt; }
QLabel[role="surround"] { background: %(surround)s; }
""" % t


def apply(app, mode=None):
    """Set font, palette and style sheet on the whole application. `mode` None = the saved choice."""
    mode = mode or saved_mode()
    # Fusion paints from the palette on every system; the native macOS style would ignore most of it
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon.qicon())                  # the Dock icon on macOS, and every window's icon
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):                 # Qt 6.8: also makes the title bar follow the choice
        hints.setColorScheme({"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(mode, Qt.ColorScheme.Unknown))
    name = resolve(mode, app)
    _current["name"] = name
    family = load_font()
    app.setFont(QFont(family or app.font().family(), FONT_SIZE))
    app.setPalette(_palette(THEMES[name]))
    app.setStyleSheet(_stylesheet(THEMES[name]))
    if not getattr(app, "_stos_theme_watching", False) and hasattr(hints, "colorSchemeChanged"):
        app._stos_theme_watching = True                  # follow the system while the mode is 'system'
        hints.colorSchemeChanged.connect(lambda *_: saved_mode() == "system" and apply(app))
    return name


def set_mode(app, mode):
    """Save the choice and apply it now."""
    if mode not in MODES:
        raise ValueError("unknown theme mode: %s" % mode)
    QSettings("STOS-Toolkit", "Theme").setValue("mode", mode)
    return apply(app, mode)


def theme_menu(parent):
    """A 'Theme' menu with the three choices (one is ticked); picking one applies and saves it."""
    menu = QMenu("Theme", parent)
    group = QActionGroup(menu)
    current = saved_mode()
    for mode in MODES:
        act = menu.addAction(MODE_NAMES[mode])
        act.setCheckable(True)
        act.setChecked(mode == current)
        group.addAction(act)
        act.triggered.connect(lambda checked=False, m=mode: set_mode(QApplication.instance(), m))
    return menu


def view_menu(parent):
    """The View menu every tool has (for now only the theme)."""
    menu = QMenu("&View", parent)
    menu.addMenu(theme_menu(menu))
    return menu
