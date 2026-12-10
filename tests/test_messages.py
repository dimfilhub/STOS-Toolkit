"""Tests for the shared message helpers (src/stos_toolkit/messages.py)."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox
    from stos_toolkit import messages
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class MessageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_error_has_title_reason_and_fix(self):
        with mock.patch.object(QMessageBox, "critical") as critical:
            messages.error(None, "Cannot save the bank", "disk full", "Free some space.")
        critical.assert_called_once_with(None, "Cannot save the bank", "disk full\n\nFree some space.")
        with mock.patch.object(QMessageBox, "critical") as critical:
            messages.error(None, "Cannot build", "no manifest")
        critical.assert_called_once_with(None, "Cannot build", "no manifest")       # no fix: no empty paragraph

    def test_say_goes_to_the_status_bar_of_the_window(self):
        window = QMainWindow()
        messages.say(window, "Saved BALLS.MBK")
        self.assertEqual(window.statusBar().currentMessage(), "Saved BALLS.MBK")

    def test_ask_buttons_are_named_and_the_safe_one_is_default(self):
        seen = {}

        def fake_exec(box):
            seen["buttons"] = [b.text() for b in box.buttons()]
            seen["default"] = box.defaultButton().text()
            box.close()
            return 0
        with mock.patch.object(QMessageBox, "exec", fake_exec):
            self.assertFalse(messages.ask(None, "Unsaved changes", "Going on loses them.", "Discard changes", "Keep editing"))
        self.assertEqual(sorted(seen["buttons"]), ["Discard changes", "Keep editing"])
        self.assertEqual(seen["default"], "Keep editing")


if __name__ == "__main__":
    unittest.main()
