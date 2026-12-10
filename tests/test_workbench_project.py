"""Tests of the project panel and project actions of the workbench (offscreen, no real settings touched)."""
import json
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PIL import Image
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    from stos_toolkit import project as pj
    from stos_toolkit import messages, theme, workbench
    from stos_toolkit.mbk import read_bank
    from stos_toolkit.palette import st_to_rgb
    from stos_toolkit.screen import Screen, read_screen, write_screen
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

RED, GREEN, MAGENTA = (200, 40, 40), (40, 200, 40), (255, 0, 255)
SPRITE_SETTINGS = {"grid": True, "cell": [16, 16], "margin": 1, "spacing": 1, "transparent": "#ff00ff", "hotspot": "bottom"}


def sheet_image():
    img = Image.new("RGB", (35, 18), MAGENTA)
    for x in list(range(2, 17)) + list(range(19, 34)):
        for y in range(2, 17):
            img.putpixel((x, y), RED if x < 18 else GREEN)
    return img


class FakeDialog:
    """Stands in for AddToProjectDialog: returns the next prepared (name, output) or cancels (None)."""
    answers = []

    def __init__(self, parent, name, output, kind):
        self.kind, self._answer = kind, FakeDialog.answers.pop(0)

    def exec(self):
        return QDialog.Rejected if self._answer is None else QDialog.Accepted

    def name(self):
        return self._answer[0]

    def output(self):
        return self._answer[1]


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ProjectPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._dir.name, "Game")
        os.makedirs(os.path.join(self.root, "art"))
        sheet_image().save(os.path.join(self.root, "art", "sheet.png"))
        Image.new("RGB", (64, 40), RED).save(os.path.join(self.root, "art", "title.png"))
        self.write_manifest([
            {"name": "balls", "type": "sprites", "source": "art/sheet.png", "output": "assets/BALLS.MBK",
             "settings": dict(SPRITE_SETTINGS)},
            {"name": "title", "type": "screen", "source": "art/title.png", "output": "assets/TITLE.PI1"}])
        for name in ("remember_project", "forget_project"):
            patcher = mock.patch.object(workbench.WorkbenchWindow, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.w = workbench.WorkbenchWindow()
        self.addCleanup(self._dir.cleanup)
        self.addCleanup(self.w.tabs.clear)

    def write_manifest(self, items):
        with open(os.path.join(self.root, pj.MANIFEST_NAME), "w") as f:
            json.dump({"version": 1, "items": items}, f)

    def path(self, rel):
        return os.path.join(self.root, rel)

    def rows(self):
        tree = self.w.panel.items
        return [(tree.topLevelItem(i).text(0), tree.topLevelItem(i).text(2)) for i in range(tree.topLevelItemCount())]

    def log_text(self):
        return self.w.panel.log_view.toPlainText()

    # ---- opening, building, refreshing -------------------------------------------------------
    def test_open_project_shows_items_and_status(self):
        self.assertTrue(self.w.open_project(self.root))
        self.assertEqual(self.rows(), [("balls", "missing"), ("title", "missing")])
        self.assertEqual(self.w.windowTitle(), "STOS Toolkit - Game")
        self.assertEqual(self.w.panel.title.text(), "Game")
        self.assertTrue(self.w.act_build_all.isEnabled())

    def test_open_bad_project_leaves_nothing_open(self):
        with mock.patch.object(QMessageBox, "critical") as critical:
            self.assertFalse(self.w.open_project(os.path.join(self._dir.name, "nothing")))
        critical.assert_called_once()
        self.assertIsNone(self.w.project)
        self.assertFalse(self.w.act_build_all.isEnabled())

    def test_status_has_a_coloured_dot(self):
        """The colour must show even on a selected row, so it is an icon as well as the text colour."""
        self.w.open_project(self.root)
        self.w.build(["balls"])                                                              # balls up to date, title missing
        tree = self.w.panel.items
        icons = {tree.topLevelItem(i).text(0): tree.topLevelItem(i).icon(2) for i in range(2)}
        for icon in icons.values():
            self.assertFalse(icon.isNull())
        pixel = lambda name: icons[name].pixmap(14, 14).toImage().pixelColor(7, 7).name()
        self.assertEqual(pixel("balls"), theme.colour("good").name())                        # green dot: up to date
        self.assertEqual(pixel("title"), theme.colour("rule").name())                        # grey dot: missing

    def test_empty_states_say_what_to_do(self):
        panel = self.w.panel
        self.assertEqual(panel.body.currentWidget(), panel.empty)                            # no project: a note, no empty lists
        self.assertIn("Open a folder", panel.empty.text())
        self.w.open_project(self.root)
        self.assertNotEqual(panel.body.currentWidget(), panel.empty)
        panel.show_statuses([])
        self.assertEqual(panel.items_stack.currentWidget(), panel.no_items)                  # a project without items
        self.assertIn("Add picture to project", panel.no_items.text())

    def test_build_all_and_log(self):
        self.w.open_project(self.root)
        self.w.build(None)
        self.assertEqual(self.rows(), [("balls", "up to date"), ("title", "up to date")])
        self.assertEqual(len(read_bank(self.path("assets/BALLS.MBK")).sprites), 2)
        self.assertEqual(len(read_screen(self.path("assets/TITLE.PI1")).pixels), 200)
        self.assertIn("built", self.log_text())
        self.assertIn("BALLS.MBK", self.log_text())

    def test_build_selected_only(self):
        self.w.open_project(self.root)
        self.w.panel.items.setCurrentItem(self.w.panel.items.topLevelItem(1))                 # title
        self.assertTrue(self.w.act_build_selected.isEnabled())
        self.w.build_selected()
        self.assertEqual(self.rows(), [("balls", "missing"), ("title", "up to date")])

    def test_hand_edited_file_is_only_overwritten_after_asking(self):
        self.w.open_project(self.root)
        self.w.build(None)
        with open(self.path("assets/BALLS.MBK"), "ab") as f:
            f.write(b"x")
        edited = open(self.path("assets/BALLS.MBK"), "rb").read()
        with mock.patch.object(messages, "ask", return_value=False) as ask:
            self.w.build(None)
        ask.assert_called_once()
        self.assertEqual(open(self.path("assets/BALLS.MBK"), "rb").read(), edited)           # kept
        self.assertEqual(self.rows()[0], ("balls", "edited by hand"))
        with mock.patch.object(messages, "ask", return_value=True):
            self.w.build(None)
        self.assertNotEqual(open(self.path("assets/BALLS.MBK"), "rb").read(), edited)         # overwritten
        self.assertEqual(self.rows()[0], ("balls", "up to date"))

    def test_saving_a_built_bank_in_a_tab_updates_the_status_at_once(self):
        self.w.open_project(self.root)
        self.w.build(None)
        self.assertEqual(self.rows()[0], ("balls", "up to date"))
        self.w.open_file(self.path("assets/BALLS.MBK"))                                       # open the built bank by hand
        page = self.w.current_page()
        page.model.begin_edit()
        page.model.set_pixel(1, 1, 7)
        page.file_save()                                                                      # save: no build, no refresh button
        self.assertEqual(self.rows()[0], ("balls", "edited by hand"))

    def test_switching_tabs_refreshes_the_status(self):
        self.w.open_project(self.root)
        self.w.build(None)
        self.w.new_sprite_bank()
        with open(self.path("assets/BALLS.MBK"), "ab") as f:                                  # changed behind the panel's back
            f.write(b"x")
        self.assertEqual(self.rows()[0], ("balls", "up to date"))                             # (not noticed yet)
        self.w.new_converter()                                                                 # a tab change
        self.assertEqual(self.rows()[0], ("balls", "edited by hand"))

    def test_a_broken_manifest_is_reported_once(self):
        self.w.open_project(self.root)
        open(self.path(pj.MANIFEST_NAME), "w").write("{ broken")
        for _ in range(3):
            self.w.refresh_statuses()
        self.assertEqual(self.log_text().count("manifest problem"), 1)

    def test_refresh_picks_up_changes_made_outside(self):
        self.w.open_project(self.root)
        self.w.build(None)
        img = sheet_image()
        img.putpixel((5, 5), GREEN)
        img.save(self.path("art/sheet.png"))                                                   # the picture changed
        self.w.refresh_statuses()
        self.assertEqual(self.rows()[0], ("balls", "out of date"))
        items = json.load(open(self.path(pj.MANIFEST_NAME)))["items"]                          # the manifest was edited by hand
        items.append({"name": "tune", "type": "copy", "source": "art/title.png", "output": "assets/T.PNG"})
        self.write_manifest(items)
        self.w.refresh_statuses()
        self.assertEqual([r[0] for r in self.rows()], ["balls", "title", "tune"])

    def test_broken_manifest_keeps_the_old_one_and_says_so(self):
        self.w.open_project(self.root)
        open(self.path(pj.MANIFEST_NAME), "w").write("{ broken")
        self.w.refresh_statuses()
        self.assertEqual([r[0] for r in self.rows()], ["balls", "title"])
        self.assertIn("manifest problem", self.log_text())

    def test_close_project(self):
        self.w.open_project(self.root)
        self.w.close_project()
        self.assertIsNone(self.w.project)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.w.panel.title.text(), "No project open")
        self.assertEqual(self.w.windowTitle(), "STOS Toolkit")

    def test_file_list_opens_files(self):
        self.w.open_project(self.root)
        self.w.panel.open_file_requested.emit(self.path("art/sheet.png"))
        self.assertEqual(self.w.tabs.tabText(0), "sheet.png")

    # ---- recipes ------------------------------------------------------------------------------------
    def test_edit_recipe_opens_the_source_with_its_settings(self):
        self.w.open_project(self.root)
        self.w.edit_recipe("balls")
        page = self.w.current_page()
        self.assertEqual(self.w.tabs.tabText(0), "balls (recipe)")
        self.assertEqual(page.recipe, "balls")
        self.assertTrue(page.sprite_mode)
        self.assertTrue(page.p_grid.isChecked())
        self.assertEqual((page.p_cw.value(), page.p_ch.value(), page.p_margin.value(), page.p_spacing.value()), (16, 16, 1, 1))
        self.assertTrue(page.p_transparent_on.isChecked())
        self.assertEqual(page.p_hotspot.value(), "bottom")
        self.assertEqual(len(page.result.sprites), 2)
        self.assertFalse(page.update_button.isHidden())                                       # editing: update, not add
        self.assertTrue(page.add_button.isHidden())
        self.w.edit_recipe("balls")                                                           # again: same tab
        self.assertEqual(self.w.tabs.count(), 1)
        self.w.edit_recipe("title")                                                           # a screen item
        screen_page = self.w.current_page()
        self.assertFalse(screen_page.sprite_mode)
        self.assertEqual(self.w.tabs.count(), 2)

    def test_custom_hotspot_and_other_settings_survive_the_round_trip(self):
        self.write_manifest([{"name": "balls", "type": "sprites", "source": "art/sheet.png", "output": "assets/BALLS.MBK",
                              "settings": {**SPRITE_SETTINGS, "hotspot": "3,4", "include": ["#ffffff"], "colour0": None,
                                           "dither": "ordered", "trim": True}}])
        self.w.open_project(self.root)
        self.w.edit_recipe("balls")
        page = self.w.current_page()
        self.assertEqual(page.p_hotspot.value(), "3,4")
        self.assertEqual(pj.settings_to_dict(page.sprite_settings()),
                         {**SPRITE_SETTINGS, "hotspot": "3,4", "include": ["#ffffff"], "colour0": None,
                          "dither": "ordered", "trim": True})

    def test_update_recipe_saves_the_settings_and_rebuilds(self):
        self.w.open_project(self.root)
        self.w.build(None)
        self.w.edit_recipe("balls")
        page = self.w.current_page()
        page.p_hotspot.set_value("center")
        page.refresh()
        self.w.update_recipe(page)
        self.assertEqual(pj.Project.load(self.root).item("balls").settings["hotspot"], "center")
        bank = read_bank(self.path("assets/BALLS.MBK"))
        self.assertEqual((bank.sprites[0].hot_x, bank.sprites[0].hot_y), (8, 8))              # rebuilt with the new hotspot
        self.assertEqual(self.rows()[0], ("balls", "up to date"))

    def test_auto_slice_recipe_survives_update_recipe(self):
        sheet = Image.new("RGBA", (60, 30), (0, 0, 0, 0))                                      # two sprites, 8 pixels apart
        for x0, x1, y1, colour in ((2, 12, 22, RED), (20, 40, 20, GREEN)):
            for y in range(2, y1):
                for x in range(x0, x1):
                    sheet.putpixel((x, y), colour + (255,))
        sheet.save(self.path("art/auto.png"))
        settings = {"auto": True, "align": "bottom", "hotspot": "bottom"}
        self.write_manifest([{"name": "hero", "type": "sprites", "source": "art/auto.png", "output": "assets/HERO.MBK",
                              "settings": dict(settings)}])
        self.w.open_project(self.root)
        self.w.build(None)
        self.assertEqual(len(read_bank(self.path("assets/HERO.MBK")).sprites), 2)
        self.w.edit_recipe("hero")
        page = self.w.current_page()
        self.assertTrue(page.p_auto.isChecked() and not page.p_grid.isChecked())
        self.assertEqual(len(page.result.sprites), 2)
        self.assertEqual(len(page.original.overlay_boxes), 2)
        page.p_gap.setValue(12)                                                               # the 8 pixels now join them
        page.refresh()
        self.w.update_recipe(page)
        self.assertEqual(pj.Project.load(self.root).item("hero").settings, {**settings, "gap": 12})   # "auto" is kept
        self.assertEqual(len(read_bank(self.path("assets/HERO.MBK")).sprites), 1)

    def test_update_recipe_refuses_the_wrong_options_tab(self):
        self.w.open_project(self.root)
        self.w.edit_recipe("balls")
        page = self.w.current_page()
        page.tabs.setCurrentIndex(0)                                                          # the Screen options
        before = open(self.path(pj.MANIFEST_NAME)).read()
        with mock.patch.object(QMessageBox, "warning") as warn:
            self.w.update_recipe(page)
        warn.assert_called_once()
        self.assertEqual(open(self.path(pj.MANIFEST_NAME)).read(), before)

    def test_screen_recipe_from_an_st_screen_file(self):
        write_screen(Screen([0x777] * 16, [[1] * 320 for _ in range(200)]), self.path("art/old.pi1"))
        self.write_manifest([{"name": "old", "type": "screen", "source": "art/old.pi1", "output": "assets/OLD.PAC"}])
        self.w.open_project(self.root)
        self.w.build(None)                                                                    # an ST screen is a valid source
        built = read_screen(self.path("assets/OLD.PAC"))                                       # white stays white (the index may differ)
        self.assertEqual(st_to_rgb(built.palette[built.pixels[0][0]]), (255, 255, 255))
        self.w.edit_recipe("old")
        self.assertEqual(self.w.current_page().source.size, (320, 200))

    # ---- adding a picture ---------------------------------------------------------------------------
    def new_picture_page(self, other_dir):
        picture = os.path.join(other_dir, "new_sheet.png")
        sheet_image().save(picture)
        self.w.open_file(picture)
        page = self.w.current_page()
        page.tabs.setCurrentIndex(1)
        page.p_grid.setChecked(True)
        page.p_cw.setValue(16)
        page.p_ch.setValue(16)
        page.p_margin.setValue(1)
        page.p_spacing.setValue(1)
        page.p_transparent_on.setChecked(True)
        page.refresh()
        return page, picture

    def test_add_to_project_copies_the_picture_records_the_recipe_and_builds(self):
        self.w.open_project(self.root)
        with tempfile.TemporaryDirectory() as other:
            page, picture = self.new_picture_page(other)
            self.assertFalse(page.add_button.isHidden())                                      # a new picture: "Add to project"
            FakeDialog.answers = [("newbank", "assets/NEWBANK.MBK")]
            with mock.patch.object(workbench, "AddToProjectDialog", FakeDialog):
                self.w.add_to_project(page)
        self.assertTrue(os.path.exists(self.path("art/new_sheet.png")))                       # copied into the project
        item = pj.Project.load(self.root).item("newbank")
        self.assertEqual(item.sources, ["art/new_sheet.png"])
        self.assertEqual(item.settings["cell"], [16, 16])
        self.assertEqual(len(read_bank(self.path("assets/NEWBANK.MBK")).sprites), 2)           # built
        self.assertEqual(page.recipe, "newbank")
        self.assertEqual(self.w.tabs.tabText(self.w.tabs.indexOf(page)), "newbank (recipe)")
        self.assertTrue(page.add_button.isHidden() and not page.update_button.isHidden())
        self.assertIn(("newbank", "up to date"), self.rows())

    def test_add_to_project_asks_again_after_a_bad_name_and_can_be_cancelled(self):
        self.w.open_project(self.root)
        with tempfile.TemporaryDirectory() as other:
            page, _ = self.new_picture_page(other)
            FakeDialog.answers = [("x", "assets/WAYTOOLONGNAME.MBK"), ("x", "assets/X.MBK")]     # first one is not an Atari name
            with mock.patch.object(workbench, "AddToProjectDialog", FakeDialog), \
                    mock.patch.object(QMessageBox, "warning") as warn:
                self.w.add_to_project(page)
            warn.assert_called_once()
            self.assertEqual(pj.Project.load(self.root).item("x").output, "assets/X.MBK")
            page2, _ = self.new_picture_page(other)
            before = open(self.path(pj.MANIFEST_NAME)).read()
            FakeDialog.answers = [None]
            with mock.patch.object(workbench, "AddToProjectDialog", FakeDialog):
                self.w.add_to_project(page2)                                                  # cancelled
            self.assertEqual(open(self.path(pj.MANIFEST_NAME)).read(), before)
            self.assertIsNone(page2.recipe)

    def test_project_buttons_follow_the_project(self):
        self.w.open_file(os.path.join(self.root, "art", "title.png"))
        page = self.w.current_page()
        self.assertTrue(page.add_button.isHidden() and page.update_button.isHidden())          # no project open
        self.assertFalse(self.w.act_add.isEnabled())
        self.w.open_project(self.root)
        self.assertFalse(page.add_button.isHidden())
        self.assertTrue(self.w.act_add.isEnabled())
        self.w.close_project()
        self.assertTrue(page.add_button.isHidden())

    def test_a_new_picture_outside_a_closed_project_cannot_be_added(self):
        self.w.new_converter()
        with mock.patch.object(QMessageBox, "information") as info:
            self.w.add_to_project(self.w.current_page())                                      # no project: nothing happens
        self.assertFalse(info.called)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class SetupProjectTests(unittest.TestCase):
    """Starting the workbench on a folder (for example from STOS Studio): one question before anything is written."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.folder = os.path.join(self._dir.name, "Studio project")
        os.makedirs(self.folder)
        open(os.path.join(self.folder, "main.stos"), "w").write("PRINT 1\n")
        self.remember = mock.patch.object(workbench.WorkbenchWindow, "remember_project")
        self.remember.start()
        self.addCleanup(self.remember.stop)
        forget = mock.patch.object(workbench.WorkbenchWindow, "forget_project")
        forget.start()
        self.addCleanup(forget.stop)
        self.w = workbench.WorkbenchWindow()

    def exists(self, rel):
        return os.path.exists(os.path.join(self.folder, rel))

    def test_yes_creates_the_toolkit_files_and_opens_the_project(self):
        with mock.patch.object(messages, "ask", return_value=True) as ask:
            self.assertTrue(self.w.setup_project(self.folder))
        self.assertEqual(ask.call_count, 1)                                                   # no .gitignore: no second question
        for rel in ("stos-toolkit.json", "art", "assets"):
            self.assertTrue(self.exists(rel), rel)
        self.assertEqual(open(os.path.join(self.folder, "main.stos")).read(), "PRINT 1\n")      # other files untouched
        self.assertEqual(self.w.project.root, self.folder)
        self.assertEqual(self.w.panel.title.text(), "Studio project")

    def test_no_writes_nothing_and_opens_nothing(self):
        with mock.patch.object(messages, "ask", return_value=False):
            self.assertFalse(self.w.setup_project(self.folder))
        self.assertEqual(sorted(os.listdir(self.folder)), ["main.stos"])
        self.assertIsNone(self.w.project)

    def test_an_existing_project_opens_without_a_question(self):
        pj.init_project(self.folder)
        with mock.patch.object(messages, "ask", return_value=False) as ask:
            self.assertTrue(self.w.setup_project(self.folder))
        ask.assert_not_called()
        self.assertIsNotNone(self.w.project)

    def test_a_missing_folder_is_an_error(self):
        with mock.patch.object(QMessageBox, "critical") as critical, mock.patch.object(messages, "ask", return_value=False) as ask:
            self.assertFalse(self.w.setup_project(os.path.join(self._dir.name, "nothing")))
        critical.assert_called_once()
        ask.assert_not_called()

    def test_the_studio_assets_folder_name_is_used(self):
        with mock.patch.object(messages, "ask", return_value=True):
            self.assertTrue(self.w.setup_project(self.folder, assets="resources"))
        self.assertTrue(self.exists("resources"))
        self.assertFalse(self.exists("assets"))
        self.assertEqual(self.w.project.assets_folder, "resources")
        self.assertEqual(pj.default_output_path(self.w.project, "balls", "sprites"), "resources/BALLS.MBK")

    def test_gitignore_is_only_asked_about_when_there_is_one_and_only_changed_on_yes(self):
        ignore = os.path.join(self.folder, ".gitignore")
        open(ignore, "w").write("node_modules/\n")
        with mock.patch.object(messages, "ask",
                               side_effect=[True, False]) as ask:              # create: yes, .gitignore: no
            self.assertTrue(self.w.setup_project(self.folder))
        self.assertEqual(ask.call_count, 2)
        self.assertEqual(open(ignore).read(), "node_modules/\n")
        pj_folder2 = os.path.join(self._dir.name, "Second")
        os.makedirs(pj_folder2)
        open(os.path.join(pj_folder2, ".gitignore"), "w").write("out/\n")
        with mock.patch.object(messages, "ask", side_effect=[True, True]):
            self.assertTrue(self.w.setup_project(pj_folder2))
        self.assertEqual(open(os.path.join(pj_folder2, ".gitignore")).read(), "out/\n.stos-toolkit/\n")

    def test_new_project_menu_does_not_ask_the_creation_question_again(self):
        with mock.patch.object(workbench.QFileDialog, "getExistingDirectory", return_value=self.folder), \
                mock.patch.object(messages, "ask", return_value=False) as ask:
            self.w.new_project()
        ask.assert_not_called()                                                                    # (no .gitignore either)
        self.assertTrue(self.exists("stos-toolkit.json"))
        self.assertIsNotNone(self.w.project)

    def test_command_line_arguments(self):
        parse = workbench.parse_arguments
        self.assertEqual(parse([]), (None, None, []))
        self.assertEqual(parse(["a.mbk", "b.png"]), (None, None, ["a.mbk", "b.png"]))
        self.assertEqual(parse(["--project", "P", "--assets-folder", "res", "x.png"]), ("P", "res", ["x.png"]))
        self.assertEqual(parse(["x.png", "--project", "P"]), ("P", None, ["x.png"]))
        with self.assertRaises(ValueError):
            parse(["--project"])
        with self.assertRaises(ValueError):
            parse(["--assets-folder"])


if __name__ == "__main__":
    unittest.main()
