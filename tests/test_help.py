"""Tests for the Help menu: the shipped manual is current, the shortcut list and About text are right."""
import os
import re
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
    from stos_toolkit import help_menu
    from stos_toolkit.sprite_editor import MainWindow
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ManualTests(unittest.TestCase):
    def test_shipped_html_matches_the_markdown(self):
        """Fails when docs/manual.md changed and `python scripts/build_manual.py --html` was not run."""
        try:
            import markdown  # noqa: F401
        except ImportError:
            self.skipTest("the markdown package is not installed")
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_manual", os.path.join(ROOT, "scripts", "build_manual.py"))
        build_manual = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build_manual)
        with open(os.path.join(ROOT, "src", "stos_toolkit", "help", "manual.html"), encoding="utf-8") as f:
            shipped = f.read()
        self.assertEqual(shipped, build_manual.build_html(build_manual.read_version(), dated=False),
                         "run: python scripts/build_manual.py --html")


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class HelpMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_shortcut_list_comes_from_the_actions(self):
        rows = dict(help_menu.shortcut_rows(MainWindow()))
        self.assertIn("Undo", rows)
        self.assertEqual(rows["Pencil"], "B")

    def test_about_has_the_links_and_the_font_credit(self):
        text = " ".join(body for _heading, body in help_menu.about_sections())
        self.assertIn("Atkinson Hyperlegible", text)
        self.assertIn("SIL Open Font License", text)
        names = set(re.findall(r'href="(\w+)"', text))
        self.assertEqual(names, {"manual", "github", "licence", "font", "ofl", "kofi"})
        self.assertTrue(names - {"manual"} <= set(help_menu.LINKS))        # every web link has an address

    def test_links_open_the_manual_or_the_web(self):
        with mock.patch.object(help_menu, "open_manual") as manual, mock.patch.object(help_menu.QDesktopServices, "openUrl") as web:
            help_menu.open_link(None, "manual")
            help_menu.open_link(None, "github")
            help_menu.open_link(None, "nonsense")
        manual.assert_called_once()
        web.assert_called_once()
        self.assertEqual(web.call_args[0][0].toString(), help_menu.GITHUB)

    def test_help_menu_has_three_items(self):
        menu = help_menu.help_menu(MainWindow(), lambda: [])
        self.assertEqual([a.text() for a in menu.actions()],
                         ["User's manual", "Keyboard shortcuts...", "About STOS Toolkit"])


if __name__ == "__main__":
    unittest.main()
