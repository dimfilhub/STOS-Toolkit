"""Tests for remembering the window layout (src/stos_toolkit/layout_memory.py)."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QSettings
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from stos_toolkit import layout_memory, workbench
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class LayoutMemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()                         # never touch the real settings
        file = os.path.join(self.folder.name, "layout.ini")
        patcher = mock.patch.object(layout_memory, "settings", lambda: QSettings(file, QSettings.IniFormat))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.folder.cleanup)

    def test_size_and_panels_come_back(self):
        first = workbench.WorkbenchWindow()
        first.show()
        layout_memory.remember(first, "test-workbench", with_panels=True)
        first.project_dock.hide()
        first.resize(700, 500)                                              # (hiding a panel changes the size, so resize last)
        self.app.processEvents()
        size = (first.width(), first.height())                              # (a window cannot get smaller than its content or bigger than the screen)
        layout_memory.save(first)
        second = workbench.WorkbenchWindow()
        layout_memory.remember(second, "test-workbench", with_panels=True)
        second.show()
        self.app.processEvents()
        QTest.qWait(50)
        self.assertEqual(second.height(), size[1])
        self.assertLess(second.width(), 1300)                               # the saved size, not the default 1300x820
        self.assertTrue(second.project_dock.isHidden())

    def test_a_window_that_did_not_ask_saves_nothing(self):
        window = workbench.WorkbenchWindow()
        layout_memory.save(window)                                           # no layout_name: nothing happens
        self.assertEqual(layout_memory.settings().allKeys(), [])


if __name__ == "__main__":
    unittest.main()
