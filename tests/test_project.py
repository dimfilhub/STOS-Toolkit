"""Tests for projects: the manifest, the build engine and the `stos-toolkit build` command."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from PIL import Image

from stos_toolkit import build_tool
from stos_toolkit import project as pj
from stos_toolkit.convert_job import SpriteSettings, convert_sprites, sprite_bank_bytes
from stos_toolkit.mbk import read_bank
from stos_toolkit.screen import read_screen

HERE = os.path.dirname(os.path.abspath(__file__))
TESTDATA = os.path.join(os.path.dirname(HERE), "testdata")
RED, GREEN, MAGENTA = (200, 40, 40), (40, 200, 40), (255, 0, 255)


def sheet_image():
    """Two 16x16 cells on magenta, margin 1, spacing 1; each cell has a magenta corner row/column."""
    img = Image.new("RGB", (35, 18), MAGENTA)
    for x in list(range(2, 17)) + list(range(19, 34)):
        for y in range(2, 17):
            img.putpixel((x, y), RED if x < 18 else GREEN)
    return img


SPRITES_SETTINGS = {"grid": True, "cell": [16, 16], "margin": 1, "spacing": 1, "transparent": "#ff00ff", "hotspot": "bottom"}


class ProjectCase(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.root = self._dir.name
        os.makedirs(os.path.join(self.root, "art"))
        sheet_image().save(os.path.join(self.root, "art", "sheet.png"))
        Image.new("RGB", (64, 40), RED).save(os.path.join(self.root, "art", "title.png"))
        with open(os.path.join(self.root, "art", "tune.bin"), "wb") as f:
            f.write(b"music data")

    def tearDown(self):
        self._dir.cleanup()

    def write_manifest(self, items):
        with open(os.path.join(self.root, pj.MANIFEST_NAME), "w") as f:
            json.dump({"version": 1, "items": items}, f)
        return pj.Project.load(self.root)

    def sprites_item(self, **extra):
        item = {"name": "balls", "type": "sprites", "source": "art/sheet.png", "output": "assets/BALLS.MBK",
                "settings": dict(SPRITES_SETTINGS)}
        item.update(extra)
        return item

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = build_tool.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def path(self, rel):
        return os.path.join(self.root, rel)


class SettingsTests(unittest.TestCase):
    def test_settings_roundtrip(self):
        s = pj.settings_from_dict("sprites", {"grid": True, "cell": "32x24", "transparent": "#ff00ff",
                                              "include": ["#ffffff"], "colour0": None, "hotspot": "center"})
        self.assertEqual((s.grid, s.cell, s.transparent, s.include, s.colour0), (True, (32, 24), (255, 0, 255), [(255, 255, 255)], None))
        back = pj.settings_to_dict(s)
        self.assertEqual(back, {"grid": True, "cell": [32, 24], "transparent": "#ff00ff", "include": ["#ffffff"],
                                "colour0": None, "hotspot": "center"})
        self.assertEqual(pj.settings_from_dict("sprites", back), s)
        self.assertEqual(pj.settings_to_dict(SpriteSettings()), {})                 # defaults are not written

    def test_auto_slice_settings_roundtrip(self):
        s = pj.settings_from_dict("sprites", {"auto": True, "gap": 6, "min_pixels": 20, "align": "bottom",
                                              "hotspot": "bottom"})
        self.assertEqual((s.auto, s.gap, s.min_pixels, s.align), (True, 6, 20, "bottom"))
        self.assertEqual(pj.settings_to_dict(s), {"auto": True, "gap": 6, "min_pixels": 20, "align": "bottom",
                                                  "hotspot": "bottom"})
        self.assertEqual(pj.settings_to_dict(SpriteSettings(auto=True)), {"auto": True})     # defaults not written

    def test_bad_settings(self):
        for kind, data in (("screen", {"fitt": "fill"}), ("screen", {"bars_colour": "red"}),
                           ("sprites", {"cell": [0, 5]}), ("sprites", {"include": "#fff"}),
                           ("screen", "nope")):
            with self.assertRaises(pj.ProjectError, msg=str((kind, data))):
                pj.settings_from_dict(kind, data)
        with self.assertRaisesRegex(pj.ProjectError, "unknown setting"):
            pj.settings_from_dict("screen", {"fitt": "fill"})


class ManifestTests(ProjectCase):
    def test_load_valid(self):
        project = self.write_manifest([
            self.sprites_item(),
            {"name": "title", "type": "screen", "source": "art/title.png", "output": "assets/TITLE.PI1"},
            {"name": "tune", "type": "copy", "source": "art/tune.bin", "output": "assets/TUNE.BIN"}])
        self.assertEqual([i.name for i in project.items], ["balls", "title", "tune"])
        self.assertEqual(project.item("title").sources, ["art/title.png"])
        self.assertEqual(pj.Project.load(self.root).to_dict(), project.to_dict())        # saving and loading agree
        project.save()
        self.assertEqual(pj.Project.load(self.root).to_dict(), project.to_dict())

    def test_errors_say_what_is_wrong(self):
        base = self.sprites_item()
        cases = [
            ({"name": "a", "type": "music", "source": "x", "output": "A.MBK"}, "type must be one of"),
            ({"name": "a", "type": "copy", "source": "art/tune.bin"}, "missing 'output'"),
            ({**base, "colour": 1}, "unknown key"),
            ({**base, "settings": {"gridd": True}}, "unknown setting"),
            ({**base, "source": "../outside.png"}, "outside the project"),
            ({**base, "source": "/etc/hosts"}, "relative"),
            ({**base, "output": "assets/LONGNAME1.MBK"}, "not an Atari name"),
            ({**base, "output": "assets/bad name.MBK"}, "not an Atari name"),
            ({**base, "output": "assets/BALLS.PAC"}, "must end with"),
            ({"name": "t", "type": "screen", "source": "art/title.png", "output": "assets/T.SPR"}, "must end with"),
            ({"name": "t", "type": "screen", "source": ["a.png", "b.png"], "output": "assets/T.PI1"}, "exactly one source"),
            ({**base, "source": ["art/sheet.png", "art/title.png"]}, "sheet"),
            ({"name": "c", "type": "copy", "source": "art/tune.bin", "output": "assets/C.BIN", "settings": {"a": 1}}, "no settings"),
        ]
        for item, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(pj.ProjectError, message):
                    self.write_manifest([item])

    def test_duplicates_and_file_problems(self):
        with self.assertRaisesRegex(pj.ProjectError, "two items are named"):
            self.write_manifest([self.sprites_item(), self.sprites_item(output="assets/OTHER.MBK")])
        with self.assertRaisesRegex(pj.ProjectError, "same output"):
            self.write_manifest([self.sprites_item(), self.sprites_item(name="two")])
        with open(self.path(pj.MANIFEST_NAME), "w") as f:
            f.write("{ not json")
        with self.assertRaisesRegex(pj.ProjectError, "cannot read"):
            pj.Project.load(self.root)
        os.remove(self.path(pj.MANIFEST_NAME))
        with self.assertRaisesRegex(pj.ProjectError, "--init"):
            pj.Project.load(self.root)
        with self.assertRaisesRegex(pj.ProjectError, "version"):
            pj.Project.from_dict(self.root, {"version": 2, "items": []})
        with self.assertRaisesRegex(pj.ProjectError, "unknown key"):
            pj.Project.from_dict(self.root, {"items": [], "extra": 1})

    def test_atari_names(self):
        for good in ("BALLS.MBK", "A.PI1", "TITLE", "LEVEL_1.MBK", "ABCDEFGH.XYZ", "a.mbk"):
            self.assertTrue(pj.ATARI_NAME.match(good), good)
        for bad in ("LONGNAME1.MBK", "X.MBKK", "bad name.MBK", "a.b.c", ".MBK", ""):
            self.assertFalse(pj.ATARI_NAME.match(bad), bad)

    def test_init_project(self):
        target = os.path.join(self.root, "New")
        project = pj.init_project(target)
        self.assertEqual(project.items, [])
        self.assertTrue(os.path.isdir(os.path.join(target, "art")) and os.path.isdir(os.path.join(target, "assets")))
        self.assertEqual(pj.Project.load(target).items, [])
        with self.assertRaises(pj.ProjectError):
            pj.init_project(target)                                                  # already a project


class BuildTests(ProjectCase):
    def test_builds_every_type(self):
        project = self.write_manifest([
            self.sprites_item(),
            {"name": "title", "type": "screen", "source": "art/title.png", "output": "assets/TITLE.MBK"},
            {"name": "title2", "type": "screen", "source": "art/title.png", "output": "assets/TITLE.PI1"},
            {"name": "tune", "type": "copy", "source": "art/tune.bin", "output": "assets/TUNE.BIN"}])
        results = pj.build(project)
        self.assertEqual([r.status for r in results], [pj.BUILT] * 4)
        self.assertEqual(len(read_bank(self.path("assets/BALLS.MBK")).sprites), 2)
        self.assertEqual(len(read_screen(self.path("assets/TITLE.MBK")).pixels), 200)
        self.assertEqual(read_screen(self.path("assets/TITLE.PI1")).pixels, read_screen(self.path("assets/TITLE.MBK")).pixels)
        self.assertEqual(open(self.path("assets/TUNE.BIN"), "rb").read(), b"music data")

    def test_same_result_as_the_converter(self):
        """The manifest route gives exactly the bytes of a direct conversion with the same settings."""
        project = self.write_manifest([self.sprites_item()])
        pj.build(project)
        direct = sprite_bank_bytes(convert_sprites(Image.open(self.path("art/sheet.png")),
                                                   pj.settings_from_dict("sprites", SPRITES_SETTINGS)), "BALLS.MBK")
        self.assertEqual(open(self.path("assets/BALLS.MBK"), "rb").read(), direct)

    def test_matches_the_repo_test_bank(self):
        """testdata/BALLS.MBK was made with the sprite tool; the same settings in a manifest give the same file."""
        sheet, expected = os.path.join(TESTDATA, "balls_sheet.png"), os.path.join(TESTDATA, "BALLS.MBK")
        if not (os.path.exists(sheet) and os.path.exists(expected)):
            self.skipTest("testdata not found")
        Image.open(sheet).save(self.path("art/balls_sheet.png"))
        project = self.write_manifest([{"name": "balls", "type": "sprites", "source": "art/balls_sheet.png",
                                        "output": "assets/BALLS.MBK",
                                        "settings": {"grid": True, "cell": "32x32", "margin": 1, "spacing": 1,
                                                     "transparent": "#ff00ff", "hotspot": "bottom",
                                                     "include": ["#ffffff"], "dither": "ordered"}}])
        pj.build(project)
        self.assertEqual(open(self.path("assets/BALLS.MBK"), "rb").read(), open(expected, "rb").read())

    def test_several_pictures_make_one_bank(self):
        for i, colour in enumerate((RED, GREEN)):
            Image.new("RGB", (16, 16), colour).save(self.path("art/f%d.png" % i))
        project = self.write_manifest([{"name": "walk", "type": "sprites", "source": ["art/f0.png", "art/f1.png"],
                                        "output": "assets/WALK.SPR", "settings": {"colours": 3}}])
        self.assertEqual(pj.build(project)[0].status, pj.BUILT)
        self.assertEqual(len(read_bank(self.path("assets/WALK.SPR")).sprites), 2)
        self.assertEqual(open(self.path("assets/WALK.SPR"), "rb").read(4), bytes.fromhex("19861987"))   # .SPR: no header

    def test_auto_slice_item(self):
        # two sprites of different sizes, not on a grid, with a 6-pixel gap between them
        sheet = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
        for y in range(2, 22):
            for x in range(2, 14):
                sheet.putpixel((x, y), RED + (255,))
        for y in range(10, 20):
            for x in range(20, 40):
                sheet.putpixel((x, y), GREEN + (255,))
        sheet.save(self.path("art/auto.png"))
        project = self.write_manifest([{"name": "hero", "type": "sprites", "source": "art/auto.png",
                                        "output": "assets/HERO.MBK",
                                        "settings": {"auto": True, "align": "bottom", "hotspot": "bottom"}}])
        self.assertEqual(pj.build(project)[0].status, pj.BUILT)
        bank = read_bank(self.path("assets/HERO.MBK"))
        self.assertEqual([(s.width, s.height, s.hot_x, s.hot_y) for s in bank.sprites],
                         [(32, 20, 16, 19), (32, 20, 16, 19)])
        # a changed gap is a changed recipe: the item is out of date
        project = self.write_manifest([{"name": "hero", "type": "sprites", "source": "art/auto.png",
                                        "output": "assets/HERO.MBK",
                                        "settings": {"auto": True, "gap": 8, "align": "bottom", "hotspot": "bottom"}}])
        self.assertEqual(pj.item_status(project, project.item("hero"), pj.State(self.root))[0], pj.OUT_OF_DATE)
        pj.build(project)
        self.assertEqual(len(read_bank(self.path("assets/HERO.MBK")).sprites), 1)             # now one sprite

    def test_auto_and_grid_do_not_mix(self):
        with self.assertRaisesRegex(pj.ProjectError, "not both"):
            self.write_manifest([self.sprites_item(settings={"auto": True, "grid": True})])
        with self.assertRaisesRegex(pj.ProjectError, "exactly one source"):
            self.write_manifest([self.sprites_item(source=["art/sheet.png", "art/title.png"],
                                                   settings={"auto": True})])

    def test_status_transitions(self):
        project = self.write_manifest([self.sprites_item()])
        item = project.item("balls")

        def status():
            return pj.item_status(project, item, pj.State(self.root))[0]
        self.assertEqual(status(), pj.MISSING)
        pj.build(project)
        self.assertEqual(status(), pj.UP_TO_DATE)
        self.assertEqual(pj.build(project)[0].status, pj.UP_TO_DATE)                     # nothing to do
        # a changed source
        sheet_image().save(self.path("art/sheet.png"))                                    # saved again, same pixels
        self.assertEqual(status(), pj.UP_TO_DATE)
        img = sheet_image()
        img.putpixel((5, 5), GREEN)
        img.save(self.path("art/sheet.png"))
        self.assertEqual(status(), pj.OUT_OF_DATE)
        pj.build(project)
        self.assertEqual(status(), pj.UP_TO_DATE)
        # a changed setting
        project = self.write_manifest([self.sprites_item(settings={**SPRITES_SETTINGS, "hotspot": "center"})])
        item = project.item("balls")
        self.assertEqual(status(), pj.OUT_OF_DATE)
        # a missing source
        os.remove(self.path("art/sheet.png"))
        self.assertEqual(status(), pj.NO_SOURCE)
        self.assertEqual(pj.build(project)[0].status, pj.NO_SOURCE)

    def test_palette_file_is_part_of_the_inputs(self):
        pj.build(self.write_manifest([{"name": "t", "type": "screen", "source": "art/title.png", "output": "assets/PAL.NEO"}]))
        project = self.write_manifest([{"name": "t2", "type": "screen", "source": "art/title.png", "output": "assets/T2.NEO",
                                        "settings": {"palette_file": "assets/PAL.NEO"}}])
        self.assertEqual(pj.build(project)[0].status, pj.BUILT)
        self.assertEqual(read_screen(self.path("assets/T2.NEO")).palette, read_screen(self.path("assets/PAL.NEO")).palette)
        state = pj.State(self.root)
        self.assertEqual(pj.item_status(project, project.item("t2"), state)[0], pj.UP_TO_DATE)
        with open(self.path("assets/PAL.NEO"), "r+b") as f:                                # a different palette file
            f.seek(10)
            f.write(b"\x07\x77")
        self.assertEqual(pj.item_status(project, project.item("t2"), state)[0], pj.OUT_OF_DATE)

    def test_hand_edited_and_foreign_outputs_are_protected(self):
        project = self.write_manifest([self.sprites_item()])
        os.makedirs(self.path("assets"))
        with open(self.path("assets/BALLS.MBK"), "wb") as f:
            f.write(b"someone else made this")
        result = pj.build(project)[0]
        self.assertEqual(result.status, pj.UNMANAGED)                                      # exists, not built by us
        self.assertEqual(open(self.path("assets/BALLS.MBK"), "rb").read(), b"someone else made this")
        self.assertEqual(pj.build(project, force=True)[0].status, pj.BUILT)
        with open(self.path("assets/BALLS.MBK"), "ab") as f:                               # an edit by hand
            f.write(b"x")
        edited = open(self.path("assets/BALLS.MBK"), "rb").read()
        self.assertEqual(pj.build(project)[0].status, pj.EDITED)
        self.assertEqual(open(self.path("assets/BALLS.MBK"), "rb").read(), edited)         # left alone
        self.assertEqual(pj.build(project, force=True)[0].status, pj.BUILT)
        self.assertEqual(pj.build(project)[0].status, pj.UP_TO_DATE)

    def test_force_rebuilds_up_to_date_items(self):
        project = self.write_manifest([self.sprites_item()])
        pj.build(project)
        self.assertEqual(pj.build(project, force=True)[0].status, pj.BUILT)

    def test_one_failure_does_not_stop_the_others_and_keeps_the_old_file(self):
        project = self.write_manifest([
            self.sprites_item(),
            {"name": "bad", "type": "screen", "source": "art/title.png", "output": "assets/BAD.PI1",
             "settings": {"dither": "blur"}}])
        results = pj.build(project)
        self.assertEqual([r.status for r in results], [pj.BUILT, pj.FAILED])
        self.assertIn("dither", results[1].message)
        self.assertFalse(os.path.exists(self.path("assets/BAD.PI1")))
        # an existing good output is not damaged by a failing rebuild
        good = open(self.path("assets/BALLS.MBK"), "rb").read()
        project = self.write_manifest([self.sprites_item(settings={**SPRITES_SETTINGS, "dither": "blur"})])
        self.assertEqual(pj.build(project, force=True)[0].status, pj.FAILED)
        self.assertEqual(open(self.path("assets/BALLS.MBK"), "rb").read(), good)

    def test_only_and_unknown_names(self):
        project = self.write_manifest([self.sprites_item(),
                                       {"name": "tune", "type": "copy", "source": "art/tune.bin", "output": "assets/TUNE.BIN"}])
        results = pj.build(project, only=["tune"])
        self.assertEqual([r.name for r in results], ["tune"])
        self.assertFalse(os.path.exists(self.path("assets/BALLS.MBK")))
        with self.assertRaisesRegex(pj.ProjectError, "no item named"):
            pj.build(project, only=["nope"])

    def test_state_file(self):
        project = self.write_manifest([self.sprites_item()])
        pj.build(project)
        with open(self.path(".stos-toolkit/state.json")) as f:
            state = json.load(f)
        self.assertEqual(set(state["items"]["balls"]), {"inputs", "output"})
        # a damaged state file is not a crash: it just means "nothing was built by us"
        with open(self.path(".stos-toolkit/state.json"), "w") as f:
            f.write("garbage")
        self.assertEqual(pj.item_status(project, project.item("balls"), pj.State(self.root))[0], pj.UNMANAGED)

    def test_no_temp_files_are_left(self):
        pj.build(self.write_manifest([self.sprites_item()]))
        self.assertEqual(sorted(os.listdir(self.path("assets"))), ["BALLS.MBK"])


class CommandTests(ProjectCase):
    def test_init_status_build(self):
        target = os.path.join(self.root, "New")
        code, out, _ = self.run_cli("--init", target)
        self.assertEqual(code, 0)
        self.assertIn("art/", out)
        code, out, _ = self.run_cli(target, "--status")
        self.assertEqual(code, 0)
        self.assertIn("no items", out)

    def test_build_output_and_exit_codes(self):
        self.write_manifest([self.sprites_item()])
        code, out, _ = self.run_cli(self.root, "--status")
        self.assertIn("missing", out)
        code, out, _ = self.run_cli(self.root)
        self.assertEqual(code, 0)
        self.assertIn("built", out)
        self.assertIn("1 built, 0 up to date, 0 problem(s)", out)
        code, out, _ = self.run_cli(self.root)
        self.assertIn("0 built, 1 up to date", out)
        with open(self.path("assets/BALLS.MBK"), "ab") as f:
            f.write(b"x")
        code, out, _ = self.run_cli(self.root)
        self.assertEqual(code, 1)                                                          # refused: edited by hand
        self.assertIn("EDITED", out)
        self.assertIn("--force", out)
        code, out, _ = self.run_cli(self.root, "--force")
        self.assertEqual(code, 0)

    def test_usage_and_manifest_errors_are_code_2(self):
        code, _, err = self.run_cli(self.root)                                             # no manifest
        self.assertEqual(code, 2)
        self.assertIn("error:", err)
        self.write_manifest([self.sprites_item()])
        code, _, err = self.run_cli(self.root, "--only", "nope")
        self.assertEqual(code, 2)
        self.assertIn("no item named", err)

    def test_runs_through_the_main_command(self):
        from stos_toolkit import cli
        self.write_manifest([self.sprites_item()])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["build", self.root]), 0)
        self.assertTrue(os.path.exists(self.path("assets/BALLS.MBK")))


if __name__ == "__main__":
    unittest.main()


class ProjectChangeTests(ProjectCase):
    def test_default_names(self):
        self.assertEqual(pj.default_output_name("balls_sheet", "sprites"), "BALLS_SH.MBK")
        self.assertEqual(pj.default_output_name("my balls & more", "screen"), "MYBALLSM.MBK")
        self.assertEqual(pj.default_output_name("!!!", "screen"), "OUTPUT.MBK")
        for stem in ("balls_sheet", "a", "x y z", "äöü", "123456789012"):
            self.assertTrue(pj.ATARI_NAME.match(pj.default_output_name(stem, "sprites")), stem)

    def test_unique_item_name(self):
        project = self.write_manifest([self.sprites_item()])
        self.assertEqual(pj.unique_item_name(project, "title"), "title")
        self.assertEqual(pj.unique_item_name(project, "balls"), "balls2")

    def test_import_source_inside_and_outside(self):
        project = self.write_manifest([])
        self.assertEqual(pj.import_source(project, self.path("art/sheet.png")), "art/sheet.png")       # already inside
        with tempfile.TemporaryDirectory() as other:
            outside = os.path.join(other, "new.png")
            Image.new("RGB", (8, 8), RED).save(outside)
            rel = pj.import_source(project, outside)
            self.assertEqual(rel, "art/new.png")
            self.assertTrue(os.path.exists(self.path("art/new.png")))
            self.assertEqual(pj.import_source(project, outside), "art/new.png")                           # same file again
            other_pic = os.path.join(other, "sub", "new.png")                                              # same name, other picture
            os.makedirs(os.path.dirname(other_pic))
            Image.new("RGB", (8, 8), GREEN).save(other_pic)
            self.assertEqual(pj.import_source(project, other_pic), "art/new2.png")
        with self.assertRaises(pj.ProjectError):
            pj.import_source(project, self.path("art/missing.png"))

    def test_add_item_saves_and_validates(self):
        project = self.write_manifest([])
        item = pj.add_item(project, "balls", "sprites", ["art/sheet.png"], "assets/BALLS.MBK", dict(SPRITES_SETTINGS))
        self.assertEqual(pj.Project.load(self.root).item("balls").settings, item.settings)            # saved to disk
        before = open(self.path(pj.MANIFEST_NAME)).read()
        for args in (("balls", "sprites", ["art/sheet.png"], "assets/OTHER.MBK", {}),               # same name
                     ("two", "sprites", ["art/sheet.png"], "assets/BALLS.MBK", {}),                  # same output
                     ("bad", "sprites", ["art/sheet.png"], "assets/WAYTOOLONG.MBK", {}),             # not an Atari name
                     ("bad", "screen", ["../x.png"], "assets/X.PI1", {}),                            # outside the project
                     ("bad", "screen", ["art/title.png"], "assets/X.PI1", {"nope": 1})):             # unknown setting
            with self.assertRaises(pj.ProjectError, msg=str(args)):
                pj.add_item(project, *args)
        self.assertEqual(open(self.path(pj.MANIFEST_NAME)).read(), before)                          # nothing half-added
        self.assertEqual(len(project.items), 1)

    def test_settings_for_manifest_keeps_palette_files_inside_the_project(self):
        project = self.write_manifest([])
        s = pj.ScreenSettings(dither="ordered", palette_file=self.path("art/title.png"))
        self.assertEqual(pj.settings_for_manifest(project, s), {"dither": "ordered", "palette_file": "art/title.png"})
        with tempfile.TemporaryDirectory() as other:
            with self.assertRaisesRegex(pj.ProjectError, "outside the project"):
                pj.settings_for_manifest(project, pj.ScreenSettings(palette_file=os.path.join(other, "p.pi1")))

    def test_set_item_settings(self):
        project = self.write_manifest([self.sprites_item()])
        pj.set_item_settings(project, "balls", {"hotspot": "center"})
        self.assertEqual(pj.Project.load(self.root).item("balls").settings, {"hotspot": "center"})
        with self.assertRaises(pj.ProjectError):
            pj.set_item_settings(project, "balls", {"hotspot": "center", "typo": 1})
        self.assertEqual(project.item("balls").settings, {"hotspot": "center"})                      # unchanged after the error
        self.assertEqual(pj.Project.load(self.root).item("balls").settings, {"hotspot": "center"})
        with self.assertRaises(pj.ProjectError):
            pj.set_item_settings(project, "nope", {})


class FolderNameTests(ProjectCase):
    def test_check_folder_name(self):
        self.assertEqual(pj.check_folder_name(self.root, "resources", "x"), "resources")
        self.assertEqual(pj.check_folder_name(self.root, "res\\data/", "x"), "res/data")
        for bad in ("", " ", ".", "..", "../x", "/abs", "a/../..", None, 3):
            with self.assertRaises(pj.ProjectError, msg=repr(bad)):
                pj.check_folder_name(self.root, bad, "folder")

    def test_init_with_another_assets_folder(self):
        target = os.path.join(self.root, "New")
        project = pj.init_project(target, assets="resources")
        self.assertEqual((project.art_folder, project.assets_folder), ("art", "resources"))
        self.assertTrue(os.path.isdir(os.path.join(target, "resources")))
        self.assertFalse(os.path.isdir(os.path.join(target, "assets")))
        again = pj.Project.load(target)
        self.assertEqual(again.assets_folder, "resources")
        self.assertEqual(json.load(open(os.path.join(target, pj.MANIFEST_NAME)))["assets_folder"], "resources")
        self.assertEqual(pj.default_output_path(again, "balls_sheet", "sprites"), "resources/BALLS_SH.MBK")
        with self.assertRaises(pj.ProjectError):
            pj.init_project(os.path.join(self.root, "Same"), assets="art")                   # same as the art folder
        with self.assertRaises(pj.ProjectError):
            pj.init_project(os.path.join(self.root, "Out"), assets="../elsewhere")

    def test_defaults_are_not_written_and_old_manifests_still_load(self):
        project = self.write_manifest([self.sprites_item()])
        self.assertEqual((project.art_folder, project.assets_folder), ("art", "assets"))
        self.assertNotIn("assets_folder", json.load(open(self.path(pj.MANIFEST_NAME))))
        project.save()
        self.assertNotIn("art_folder", json.load(open(self.path(pj.MANIFEST_NAME))))

    def test_bad_folder_in_manifest(self):
        with open(self.path(pj.MANIFEST_NAME), "w") as f:
            json.dump({"version": 1, "assets_folder": "../out", "items": []}, f)
        with self.assertRaisesRegex(pj.ProjectError, "assets_folder"):
            pj.Project.load(self.root)

    def test_import_source_uses_the_art_folder(self):
        project = pj.Project(self.root, art_folder="pictures")
        with tempfile.TemporaryDirectory() as other:
            outside = os.path.join(other, "x.png")
            Image.new("RGB", (4, 4), RED).save(outside)
            self.assertEqual(pj.import_source(project, outside), "pictures/x.png")

    def test_gitignore_helpers(self):
        self.assertFalse(pj.gitignore_needs_state_folder(self.root))                        # no .gitignore: nothing to offer
        ignore = self.path(".gitignore")
        for text in ("node_modules/\n", "node_modules/", ""):
            open(ignore, "w").write(text)
            self.assertTrue(pj.gitignore_needs_state_folder(self.root), repr(text))
            pj.add_state_folder_to_gitignore(self.root)
            content = open(ignore).read()
            self.assertTrue(content.endswith(".stos-toolkit/\n"), repr(content))
            self.assertFalse(pj.gitignore_needs_state_folder(self.root))
            self.assertEqual(content.count(".stos-toolkit"), 1)
        for already in (".stos-toolkit\n", "/.stos-toolkit/\n", "  .stos-toolkit/  \n", "a\n.stos-toolkit/*\n"):
            open(ignore, "w").write(already)
            self.assertFalse(pj.gitignore_needs_state_folder(self.root), repr(already))
        open(ignore, "w").write("keep\n")
        pj.add_state_folder_to_gitignore(self.root)
        self.assertEqual(open(ignore).read(), "keep\n.stos-toolkit/\n")                     # the rest is untouched

    def test_init_command_with_assets_folder(self):
        target = os.path.join(self.root, "Cmd")
        code, out, _ = self.run_cli("--init", target, "--assets-folder", "resources")
        self.assertEqual(code, 0)
        self.assertIn("resources/", out)
        self.assertTrue(os.path.isdir(os.path.join(target, "resources")))
        code, _, err = self.run_cli("--init", os.path.join(self.root, "Bad"), "--assets-folder", "../x")
        self.assertEqual(code, 2)
        self.assertIn("error:", err)
