"""Remember where a window was, how big, and (for the workbench) which panels were open, between runs.

Only the programs' main() call remember(); windows made by tests or by other code never read or write the settings.
"""
from PySide6.QtCore import QSettings, QTimer


def settings():
    return QSettings("STOS-Toolkit", "Layout")          # (tests replace this with a temporary file)


def remember(window, name, with_panels=False):
    """Restore the saved size and position of `window` and keep saving them when it closes (see save)."""
    window.layout_name = name
    window.layout_panels = with_panels
    store = settings()
    state = store.value(name + "/panels")
    if with_panels and state:
        window.restoreState(state)                      # a hidden panel makes the window narrower, so the size comes after
    geometry = store.value(name + "/geometry")
    if geometry:
        window.restoreGeometry(geometry)
        QTimer.singleShot(0, lambda: window.restoreGeometry(geometry))      # once more after the panels have settled


def save(window):
    """Called from closeEvent once the window really closes."""
    name = getattr(window, "layout_name", None)
    if name is None:
        return
    store = settings()
    store.setValue(name + "/geometry", window.saveGeometry())
    if window.layout_panels:
        store.setValue(name + "/panels", window.saveState())
