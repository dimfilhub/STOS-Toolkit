# Projects and the manifest (`stos-toolkit.json`)

A **project** is a folder. It can be a STOS Studio project: STOS Studio copies the project's `assets` folder onto the
emulated drive on every Run, so the Toolkit's job is to put finished files into `assets`. The **manifest**
`stos-toolkit.json` in the project folder says how each of them is made, so you can rebuild everything with one command,
and change a picture or a setting later without redoing the work by hand.

Code: `src/stos_toolkit/project.py` (manifest and build engine), `build_tool.py` (the command).

## Commands
    stos-toolkit build --init MyGame      start a project: an empty manifest, art/ (sources) and assets/ (outputs)
    stos-toolkit build MyGame             build what is missing or out of date (default folder: the current one)
    stos-toolkit build --status           show every item and its status; builds nothing
    stos-toolkit build --only balls       build one item
    stos-toolkit build --force            rebuild everything, also files that were changed by hand

Exit codes: 0 fine (or nothing to do), 1 an item failed or was refused, 2 wrong usage or a manifest problem.

## The manifest
```json
{
  "version": 1,
  "items": [
    {"name": "balls", "type": "sprites", "source": "art/balls_sheet.png", "output": "assets/BALLS.MBK",
     "settings": {"grid": true, "cell": "32x32", "margin": 1, "spacing": 1, "transparent": "#ff00ff",
                  "hotspot": "bottom", "include": ["#ffffff"], "dither": "ordered"}},
    {"name": "title", "type": "screen", "source": "art/title.png", "output": "assets/TITLE.MBK",
     "settings": {"dither": "ordered", "include": ["#ffffff"]}},
    {"name": "tune", "type": "copy", "source": "music/tune.mbk", "output": "assets/TUNE.MBK"}
  ]
}
```
| Item type | Source | Output | Settings |
|---|---|---|---|
| `sprites` | one picture (a sheet, with `"grid": true` or `"auto": true`, or one sprite), or a **list** of pictures (one sprite each) | `.MBK` or `.SPR` | those of the sprite converter: `grid`, `cell`, `margin`, `spacing`, `skip_empty`, `auto`, `gap`, `min_pixels`, `align`, `transparent`, `trim`, `hotspot`, `dither`, `colours`, `palette_file`, `include`, `colour0` |
| `screen` | one picture | `.NEO`, `.PI1`, `.PAC` or `.MBK` (the screen packed in a bank), chosen by the name | `fit`, `dither`, `colours`, `palette_file`, `include`, `bars_colour` |
| `copy` | one file | any name | none: the file is copied as it is (music, data) |

- Only settings that differ from the default need to be written (see `docs/png-to-sprites.md`, `docs/converter-window.md`).
  Colours are `"#rrggbb"`; `cell` is `[32, 32]` or `"32x32"`; `null` is allowed for `transparent` and `colour0`.
- **Output names must be Atari names**: up to 8 letters, a dot, up to 3 letters (`BALLS.MBK`). An output of type `sprites` must end
  in `.MBK`/`.SPR`, a `screen` in `.NEO`/`.PI1`/`.PAC`/`.MBK`.
- All paths are relative to the project folder and must stay inside it. Names and outputs must be unique.
- Two optional top-level keys name the project's folders: `"art_folder"` (default `"art"`) and `"assets_folder"` (default `"assets"`).
  They are only used for defaults (where "Add to project" copies pictures and writes outputs); each item still has its own
  paths. They are only written when they differ from the defaults, so older manifests stay valid. `stos-toolkit build --init NAME
  --assets-folder resources` starts a project whose built files go to `resources/` (STOS Studio's `assetsFolder` setting).
- Typos are errors, not ignored: an unknown key or setting stops with a message that lists the valid ones.

## When something is rebuilt
For every item the build compares a hash of its **inputs** (type, settings, source files, palette file, converter version)
with what it remembered from the last build (`.stos-toolkit/state.json`, safe to delete). Status:

| Status | Meaning | Build |
|---|---|---|
| `missing` | the output file does not exist | builds |
| `up to date` | nothing changed since the last build | skips |
| `out of date` | a source, a palette file or a setting changed | builds |
| `edited by hand` | the output was changed after the last build (for example in the sprite editor) | **refuses**, unless `--force` |
| `not built by this project` | the output exists but no build made it | **refuses**, unless `--force` |
| `source missing` | a source or palette file is not there | reports it |

So work you did by hand in an editor is never overwritten by accident. Files are written safely (a temp file, then renamed), so a
failing item leaves its old output untouched, and one failing item does not stop the others.

If you use git, commit the manifest. Treat `.stos-toolkit/` the same way as the built files:
- If you commit the built files (so others can run the game without building it), commit `.stos-toolkit/` too. Without it a fresh
  clone finds every output `not built by this project` and refuses to rebuild it after an edit.
- If the built files are in `.gitignore`, add `.stos-toolkit/` there as well.

## Checked
Tried by the author on a real project: works fine. `tests/test_project.py`: manifest checking, every item type, the same bytes as a direct conversion (and as `testdata/BALLS.MBK`),
status changes, protection of hand-made files, failures, the command and its exit codes.

## In the workbench
The workbench opens a project in a side panel with the items and their status, Build buttons, "edit recipe" and "add picture to
project" (see `docs/workbench.md`).

## STOS Studio
With a Toolkit folder set in STOS Studio and a `stos-toolkit.json` in the project, Studio's **Run** builds the graphics first (setting
`stosStudio.buildToolkitGraphics`), then copies `assets` as before. Studio never passes `--force`: a built file you edited by hand is
never overwritten (Studio asks whether to run anyway). It also has the commands *Build graphics (STOS-Toolkit)* and *Show graphics
status (STOS-Toolkit)*. Tried by the author in VS Code. A Studio project needs its own `main.stos`: `stos-toolkit build --init` only adds
the Toolkit part (manifest, `art/`, `assets/`), so create the project with *STOS Studio: New STOS project...* first.

## Next
Other item types (music, maps, data) come with those tools.
