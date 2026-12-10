"""Tests of the workbench (all tools in tabs), run without a screen (offscreen platform)."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PIL import Image
    from PySide6.QtWidgets import QApplication, QMessageBox
    from stos_toolkit import messages, workbench
    from stos_toolkit.screen import Screen, write_screen
    from stos_toolkit.sprite_model import EditorModel
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def make_files(folder):
    """A sprite bank, a packed screen bank, a PNG sheet and a text file, in `folder`."""
    paths = {}
    model = EditorModel()
    model.begin_edit()
    model.set_pixel(1, 1, 3)
    paths["bank"] = os.path.join(folder, "a.MBK")
    model.save(paths["bank"])
    paths["screen"] = os.path.join(folder, "s.MBK")           # a packed picture bank: belongs to the converter
    write_screen(Screen([0x777] * 16, [[0] * 320 for _ in range(200)]), paths["screen"])
    paths["png"] = os.path.join(folder, "p.png")
    sheet = Image.new("RGB", (35, 18), (255, 0, 255))
    for x in list(range(2, 17)) + list(range(19, 34)):          # two cells of 16x16 with a transparent corner each
        for y in range(2, 17):
            sheet.putpixel((x, y), (200, 40, 40))
    sheet.save(paths["png"])
    paths["text"] = os.path.join(folder, "n.txt")
    open(paths["text"], "w").write("hello")
    return paths


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.files = make_files(self.dir.name)
        self.w = workbench.WorkbenchWindow()
        for name in ("remember_project", "forget_project"):               # tests must not touch the real settings
            patcher = mock.patch.object(workbench.WorkbenchWindow, name)
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.w.tabs.clear()
        self.dir.cleanup()

    def menu_names(self):
        return [a.text() for a in self.w.menuBar().actions()]

    def test_each_tab_has_a_plain_close_button_that_closes_it(self):
        from PySide6.QtWidgets import QTabBar, QToolButton
        self.w.new_converter()
        self.w.new_converter()
        holder = self.w.tabs.tabBar().tabButton(0, QTabBar.RightSide)
        button = holder.findChild(QToolButton)
        self.assertEqual(button.text(), "\u00d7")
        before = self.w.tabs.count()
        button.click()
        self.assertEqual(self.w.tabs.count(), before - 1)

    def test_files_go_to_the_right_tool(self):
        self.assertEqual(workbench.tool_for(self.files["bank"]), "sprites")
        self.assertEqual(workbench.tool_for(self.files["screen"]), "converter")     # packed picture, not sprites
        self.assertEqual(workbench.tool_for(self.files["png"]), "converter")
        self.assertEqual(workbench.tool_for("x.pi1"), "converter")
        self.assertEqual(workbench.tool_for("x.SPR"), "sprites")
        self.assertIsNone(workbench.tool_for(self.files["text"]))

    def test_open_creates_tabs_and_reuses_them(self):
        self.assertEqual(self.w.stack.currentIndex(), 0)                     # welcome page while empty
        self.assertTrue(self.w.open_file(self.files["bank"]))
        self.assertTrue(self.w.open_file(self.files["png"]))
        self.assertEqual([self.w.tabs.tabText(i) for i in range(2)], ["a.MBK", "p.png"])
        self.assertEqual(self.w.stack.currentIndex(), 1)
        self.w.open_file(self.files["bank"])                                 # already open: switch to it
        self.assertEqual(self.w.tabs.count(), 2)
        self.assertEqual(self.w.tabs.currentIndex(), 0)

    def test_screen_files_open_as_pictures_in_the_converter(self):
        self.assertTrue(self.w.open_file(self.files["screen"]))
        page = self.w.current_page()
        self.assertEqual(page.source.size, (320, 200))
        self.assertIsNotNone(page.result)

    def test_unknown_and_unreadable_files_leave_no_tab(self):
        with mock.patch.object(QMessageBox, "warning") as warning:
            self.assertFalse(self.w.open_file(self.files["text"]))
        warning.assert_called_once()
        broken = os.path.join(self.dir.name, "broken.MBK")
        open(broken, "wb").write(b"not a bank at all")
        with mock.patch.object(QMessageBox, "critical") as critical:
            self.assertFalse(self.w.open_file(broken))
        critical.assert_called_once()
        self.assertEqual(self.w.tabs.count(), 0)
        self.assertEqual(self.w.stack.currentIndex(), 0)

    def test_menus_follow_the_active_tab(self):
        self.w.open_file(self.files["bank"])
        self.w.open_file(self.files["png"])
        self.assertEqual(self.menu_names(), ["&File", "&Project", "&View", "&Help"])           # converter: File + Project + View
        self.w.tabs.setCurrentIndex(0)
        self.assertEqual(self.menu_names(), ["&File", "&Project", "&Edit", "&Sprite", "&View", "&Help"])  # sprites: File + Project + Edit + Sprite + View (last)
        file_items = [a.text() for a in self.w.file_menu.actions() if a.text()]
        for wanted in ("New sprite bank", "Open...", "Save", "Export sprite as PNG...", "Close tab", "Quit"):
            self.assertIn(wanted, file_items)
        self.assertEqual(file_items.count("Open..."), 1)                     # no second Open from the page
        self.w.tabs.setCurrentIndex(1)
        self.assertEqual(self.menu_names(), ["&File", "&Project", "&View", "&Help"])
        file_items = [a.text() for a in self.w.file_menu.actions() if a.text()]
        self.assertIn("Save...", file_items)
        self.assertNotIn("Export sprite as PNG...", file_items)

    def test_new_tabs(self):
        self.w.new_sprite_bank()
        self.w.new_converter()
        self.assertEqual([self.w.tabs.tabText(i) for i in range(2)], ["untitled", "picture"])

    def test_embedded_pages_do_not_steal_the_workbench_shortcuts(self):
        self.w.new_sprite_bank()
        page = self.w.current_page()
        self.assertTrue(page.new_action.shortcut().isEmpty())
        self.assertTrue(page.open_action.shortcut().isEmpty())

    def test_tab_title_shows_unsaved_changes(self):
        self.w.open_file(self.files["bank"])
        page = self.w.current_page()
        page.model.begin_edit()
        page.model.set_pixel(2, 2, 4)
        page.update_title()
        self.assertEqual(self.w.tabs.tabText(0), "a.MBK *")

    def test_closing_a_tab_asks_when_there_are_unsaved_changes(self):
        self.w.open_file(self.files["bank"])
        page = self.w.current_page()
        page.model.begin_edit()
        with mock.patch.object(messages, "ask", return_value=False):
            self.w.close_tab(0)
        self.assertEqual(self.w.tabs.count(), 1)                             # kept
        with mock.patch.object(messages, "ask", return_value=True):
            self.w.close_tab(0)
        self.assertEqual(self.w.tabs.count(), 0)
        self.assertEqual(self.w.stack.currentIndex(), 0)

    def test_closing_the_window_asks_about_every_dirty_tab(self):
        self.w.open_file(self.files["bank"])
        self.w.current_page().model.begin_edit()
        with mock.patch.object(messages, "ask", return_value=False):
            self.assertFalse(self.w.close())
        with mock.patch.object(messages, "ask", return_value=True):
            self.assertTrue(self.w.close())

    def test_converter_sends_sprites_to_a_new_sprites_tab(self):
        self.w.open_file(self.files["png"])
        conv = self.w.current_page()
        conv.tabs.setCurrentIndex(1)                                          # the Sprites options tab
        conv.p_grid.setChecked(True)
        conv.p_cw.setValue(16)
        conv.p_ch.setValue(16)
        conv.p_margin.setValue(1)
        conv.p_spacing.setValue(1)
        conv.p_transparent_on.setChecked(True)
        conv.refresh()
        self.assertEqual(len(conv.result.sprites), 2)
        self.assertFalse(conv.send_button.isHidden())                         # sprites + workbench: offered
        self.assertTrue(conv.send_button.isEnabled())
        conv.send_to_editor()
        self.assertEqual(self.w.tabs.count(), 2)
        editor = self.w.current_page()
        self.assertEqual(len(editor.model.sprites), 2)
        self.assertTrue(editor.model.dirty)                                   # new work, not saved
        self.assertEqual(self.w.tabs.tabText(1), "p *")

    def test_send_button_only_for_sprites_inside_the_workbench(self):
        stand_alone = __import__("stos_toolkit.converter_window", fromlist=["x"]).ConverterWindow()
        self.assertTrue(stand_alone.send_button.isHidden())
        self.w.open_file(self.files["png"])
        conv = self.w.current_page()
        self.assertTrue(conv.send_button.isHidden())                          # screen tab
        conv.tabs.setCurrentIndex(1)                                          # switch to the Sprites options
        conv.refresh()
        self.assertFalse(conv.send_button.isHidden())
        conv.tabs.setCurrentIndex(0)
        conv.refresh()                                                        # (switching schedules a refresh 150 ms later)
        self.assertTrue(conv.send_button.isHidden())


if __name__ == "__main__":
    unittest.main()
