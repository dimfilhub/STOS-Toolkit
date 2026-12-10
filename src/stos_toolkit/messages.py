"""Messages to the user, worded the same way in every tool.

Rules:  a routine result ("Saved BALLS.MBK") goes to the status bar with `say`, with no dialog and no click.
        A problem uses `error` / `warn`: the title says what could not be done, the text says what happened,
        and (when we know it) a second paragraph says what to do about it.
        A question uses `ask`: the buttons say what will happen ("Discard changes"), not Yes / No,
        and the safe answer is the default.
The dialogs are the ordinary QMessageBox ones, so a window never needs its own copy of this wording.
"""
from PySide6.QtWidgets import QMessageBox

STATUS_MS = 8000          # how long a status bar message stays


def _text(what, fix):
    return what if not fix else "%s\n\n%s" % (what, fix)


def error(parent, title, what, fix=None):
    """Something failed. title: 'Cannot save the bank'. what: the reason. fix: what to try."""
    QMessageBox.critical(parent, title, _text(what, fix))


def warn(parent, title, what, fix=None):
    """Something did not work out, but nothing is lost."""
    QMessageBox.warning(parent, title, _text(what, fix))


def inform(parent, title, what, fix=None):
    """Nothing went wrong, but there is nothing to do yet."""
    QMessageBox.information(parent, title, _text(what, fix))


def ask(parent, title, text, yes, no="Cancel"):
    """A question with two buttons named for their effect. Returns True for `yes`; `no` is the default."""
    box = QMessageBox(QMessageBox.Question, title, text, QMessageBox.NoButton, parent)
    yes_button = box.addButton(yes, QMessageBox.AcceptRole)
    no_button = box.addButton(no, QMessageBox.RejectRole)
    box.setDefaultButton(no_button)
    box.exec()
    return box.clickedButton() is yes_button


def say(widget, text):
    """Show a routine result in the status bar of the widget's window (a workbench tab shows it in the workbench)."""
    window = widget.window()
    if hasattr(window, "statusBar"):
        window.statusBar().showMessage(text, STATUS_MS)
