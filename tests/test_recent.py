"""Tests for File > Open recent in the workbench."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from stos_toolkit import workbench
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

HERE = os.path.dirname(os.path.abspath(__file__))
SHEET = os.path.join(HERE, "..", "testdata", "balls_sheet.png")


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class RecentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = tempfile.mkdtemp()                                   # never touch the real settings
        file = os.path.join(self.folder, "workbench.ini")
        patcher = mock.patch.object(workbench, "recent_store", lambda: QSettings(file, QSettings.IniFormat))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.folder)
        self.w = workbench.WorkbenchWindow()
        self.w.keep_recent = True

    def menu_texts(self):
        self.w.fill_recent_menu()
        return [a.text() for a in self.w.recent_menu.actions() if not a.isSeparator()]

    def test_opened_files_come_first_and_only_once(self):
        picture = os.path.abspath(SHEET)
        copy = os.path.join(self.folder, "second.png")
        shutil.copy(picture, copy)
        self.w.open_file(picture)
        self.w.open_file(copy)
        self.w.add_recent("file", picture)                                 # opened again: moves to the top
        self.assertEqual([p for _k, p in workbench.read_recent()], [picture, copy])
        texts = self.menu_texts()
        self.assertTrue(texts[0].startswith("balls_sheet.png"))
        self.assertTrue(texts[1].startswith("second.png"))
        self.assertEqual(texts[-1], "Clear list")

    def test_missing_files_are_left_out_and_the_list_can_be_cleared(self):
        self.w.add_recent("file", os.path.join(self.folder, "gone.png"))
        self.assertEqual(self.menu_texts(), ["No recent files", "Clear list"])
        self.w.add_recent("project", self.folder)
        self.assertIn("(project)", self.menu_texts()[0])
        workbench.write_recent([])
        self.assertEqual(workbench.read_recent(), [])

    def test_the_list_is_kept_short(self):
        for n in range(15):
            self.w.add_recent("file", "/x/%d.png" % n)
        self.assertEqual(len(workbench.read_recent()), workbench.RECENT_COUNT)

    def test_a_window_without_keep_recent_writes_nothing(self):
        other = workbench.WorkbenchWindow()
        other.open_file(os.path.abspath(SHEET))
        self.assertEqual(workbench.read_recent(), [])


if __name__ == "__main__":
    unittest.main()
