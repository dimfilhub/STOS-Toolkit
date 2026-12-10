"""Tests for the `stos-toolkit <tool>` command."""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from PIL import Image

from stos_toolkit import __version__, cli
from stos_toolkit.mbk import read_bank


def run(args):
    """Run cli.main with output captured: returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(args)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_list_and_json(self):
        code, out, _ = run(["list"])
        self.assertEqual(code, 0)
        for name in cli.TOOLS:
            self.assertIn(name, out)
        code, out, _ = run(["list", "--json"])
        tools = json.loads(out)
        self.assertEqual([t["name"] for t in tools], list(cli.TOOLS))
        bench = next(t for t in tools if t["name"] == "workbench")
        self.assertTrue(bench["gui"])
        self.assertIn(".png", bench["opens"])
        self.assertIn(".mbk", bench["opens"])
        editor = next(t for t in tools if t["name"] == "sprite-editor")
        self.assertEqual(editor["name"], "sprite-editor")
        self.assertTrue(editor["gui"])
        self.assertEqual(editor["opens"], [".mbk", ".spr"])
        self.assertEqual(run(["list", "--bogus"])[0], 2)

    def test_version_and_help(self):
        self.assertEqual(run(["--version"]), (0, "stos-toolkit %s\n" % __version__, ""))
        code, out, _ = run(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("sprite-editor", out)

    def test_no_arguments_and_unknown_tool_are_errors(self):
        code, out, _ = run([])
        self.assertEqual(code, 2)
        self.assertIn("usage", out)
        code, out, err = run(["nope"])
        self.assertEqual(code, 2)
        self.assertIn("unknown tool 'nope'", err)

    def test_every_tool_module_has_main(self):
        """Catches a typo in TOOLS: every module must import and have a main()."""
        import importlib
        for name, (module, *_rest) in cli.TOOLS.items():
            with self.subTest(tool=name):
                self.assertTrue(callable(importlib.import_module(module).main))

    def test_converters_run_through_the_command(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.png")
            Image.new("RGB", (64, 64), (200, 30, 30)).save(src)
            screen = os.path.join(d, "out.pi1")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["png-to-screen", src, screen, "--dither", "none"]), 0)
            self.assertEqual(os.path.getsize(screen), 32034)
            bank = os.path.join(d, "out.MBK")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["png-to-sprites", src, bank]), 0)
            self.assertEqual(len(read_bank(bank).sprites), 1)
            # a tool's own error code is passed on
            with redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["png-to-screen", os.path.join(d, "missing.png"), screen]), 1)

    def test_gui_tool_gets_a_full_argv(self):
        """The sprite editor wants argv with the program name first; the file name must arrive as argv[1]."""
        with mock.patch("stos_toolkit.sprite_editor.main", return_value=0) as fake:
            self.assertEqual(cli.main(["sprite-editor", "bank.MBK"]), 0)
        fake.assert_called_once_with(["stos-toolkit sprite-editor", "bank.MBK"])

    def test_converters_do_not_load_the_gui_library(self):
        """`list` and the converters must work without importing PySide6 (faster, and no window system needed)."""
        code = ("import sys; from stos_toolkit import cli; cli.main(['list']); "
                "import stos_toolkit.png_converter, stos_toolkit.png_to_sprites; "
                "sys.exit(1 if any(m.startswith('PySide6') for m in sys.modules) else 0)")
        done = subprocess.run([sys.executable, "-c", code], capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr.decode())

    def test_python_dash_m_works(self):
        done = subprocess.run([sys.executable, "-m", "stos_toolkit", "list", "--json"], capture_output=True)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(len(json.loads(done.stdout)), len(cli.TOOLS))


class BankInfoTests(unittest.TestCase):
    def test_bank_info_json_and_previews(self):
        bank = os.path.join(os.path.dirname(__file__), "..", "testdata", "BALLS.MBK")
        with tempfile.TemporaryDirectory() as folder:
            code, out, _ = run(["bank-info", bank, "--preview", folder])
            self.assertEqual(code, 0)
            info = json.loads(out)
            count = len(read_bank(bank).sprites)
            self.assertEqual([s["number"] for s in info["sprites"]], list(range(1, count + 1)))
            self.assertEqual(len(info["palette"]), 16)
            first = info["sprites"][0]
            self.assertEqual(Image.open(first["preview"]).size, (first["width"], first["height"]))

    def test_bank_info_rejects_a_file_that_is_not_a_bank(self):
        with tempfile.NamedTemporaryFile(suffix=".mbk") as f:
            f.write(b"not a bank at all")
            f.flush()
            code, _, err = run(["bank-info", f.name])
        self.assertEqual(code, 1)
        self.assertIn("error", err)


if __name__ == "__main__":
    unittest.main()
