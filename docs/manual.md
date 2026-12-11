# STOS-Toolkit user's manual

This manual explains every tool, option, menu and shortcut of STOS-Toolkit in one place. It covers the command line and
the windows (the GUI). The topic pages in `docs/` go deeper into single subjects (file formats, the manifest, ...); this
manual links to them instead of repeating them.

**Keep this manual up to date:** when a tool, option, menu or shortcut changes, change this file in the same commit.

## Contents
1. [What the Toolkit is](#1-what-the-toolkit-is)
2. [Installing and starting](#2-installing-and-starting)
3. [The command line](#3-the-command-line)
4. [The workbench](#4-the-workbench)
5. [The project panel and the Project menu](#5-the-project-panel-and-the-project-menu)
6. [The sprite editor](#6-the-sprite-editor)
7. [The picture converter](#7-the-picture-converter)
8. [A STOS project: folders and files](#8-a-stos-project-folders-and-files)
9. [Working with STOS Studio](#9-working-with-stos-studio)
10. [Using the results in STOS](#10-using-the-results-in-stos)
11. [What is not finished yet](#11-what-is-not-finished-yet)
12. [Troubleshooting and FAQ](#12-troubleshooting-and-faq)

---

## 1. What the Toolkit is
STOS-Toolkit is a set of graphic tools for making games in STOS BASIC on the Atari ST. It runs on your Mac (it is
written in Python with PySide6 and Pillow) and writes ordinary Atari files that STOS can load:

| Tool | What it does | Window? |
|---|---|---|
| **Workbench** | all the tools in one window, one tab per file, with a project panel | yes |
| **Sprite editor** | draw sprites pixel by pixel; palette, hotspots, animation preview; `.MBK` / `.SPR` banks | yes |
| **Converter** (picture converter) | turn a picture into an ST screen or a sprite bank, with a live preview | yes |
| **png-to-screen** | the same screen conversion from the command line | no |
| **png-to-sprites** | the same sprite conversion from the command line, including auto-slice | no |
| **bank-info** | print a sprite bank as JSON (sizes, hot spots, palette) and write a PNG per sprite; made for STOS Studio | no |
| **screen-to-png** | turn an ST screen or a packed picture back into a PNG | no |
| **build** | rebuild all the graphics of a project from its manifest `stos-toolkit.json` | no |

Words used in this manual:
- **Sprite bank**: a STOS file (`.MBK`, or `.SPR` without the bank header) that holds sprites and one 16-colour palette.
  Details: [mbk-format.md](mbk-format.md).
- **ST screen**: a 320x200, 16-colour picture: `.NEO` (NEOchrome), `.PI1` (DEGAS), `.PAC` (STOS packed screen) or a
  `.MBK` bank that holds a packed screen. Details: [screen-formats.md](screen-formats.md),
  [packed-screens.md](packed-screens.md).
- **ST colours**: the ST has 512 colours (3 bits each for red, green, blue). Every colour you pick or convert is
  "snapped" to the nearest one of them.
- **Colour 0**: the first palette colour. In STOS it is the screen background, and it is transparent in sprites.
- **Hotspot**: the point of a sprite that STOS puts at the x, y you give in `SPRITE`. Often the feet, or the centre.
- **Project**: a folder with a `stos-toolkit.json` manifest that says how every graphic is made (see sections 5 and 8).

The Toolkit is free (MIT licence). If it is useful to you, you can support its development on
[Ko-fi](https://ko-fi.com/dimfil).

## 2. Installing and starting

### Installing
You need Python 3.10 or newer. The Toolkit is tested on macOS.

```bash
git clone https://github.com/dimfilhub/STOS-Toolkit.git
```

```bash
cd STOS-Toolkit
```

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -e ".[dev]"
```

This makes a private Python folder `.venv` inside the project, installs PySide6 and Pillow into it, and creates the
command `.venv/bin/stos-toolkit`. The `-e` means "editable": when the code changes (for example after `git pull`) you
do not have to install again. `[dev]` also installs `pytest` for the tests.

### Starting
Every tool starts from one command, run from the `STOS-Toolkit` folder:

```bash
.venv/bin/stos-toolkit workbench
```

`.venv/bin/stos-toolkit <tool> [arguments]` starts any tool (section 3 lists them all). If the command is not
installed, `.venv/bin/python -m stos_toolkit <tool> [arguments]` does the same.

**Planned, not available yet:** a double-click app for macOS, Windows and Linux that needs no terminal and no Python.
How to build it is still being decided. For now, start the Toolkit from the terminal, or from
STOS Studio (section 9).

### Running the tests
```bash
.venv/bin/python -m pytest
```
Some tests read real STOS banks from your own STOS folder (`$STOS_SAMPLES`, default `~/Retro/Atari_ST/hdd/stos/STOS`).
They are skipped when that folder is not there.

## 3. The command line
Short summary: [command-line.md](command-line.md). This section lists every option.

### 3.1 The `stos-toolkit` command itself
```
stos-toolkit <tool> [arguments]
```

| Command | What it does | Exit code |
|---|---|---|
| `stos-toolkit` (nothing) | shows the usage and the tool list | 2 |
| `stos-toolkit help`, `-h`, `--help` | shows the usage and the tool list | 0 |
| `stos-toolkit version`, `-V`, `--version` | shows the version, e.g. `stos-toolkit 0.1.0` | 0 |
| `stos-toolkit list` | one line per tool: name and description | 0 |
| `stos-toolkit list --json` | the tools as JSON, for other programs (STOS Studio) | 0 |
| `stos-toolkit <tool> --help` | the options of one command line tool (see the note below) | 0 |
| `stos-toolkit <unknown>` | "unknown tool" and the usage, on stderr | 2 |

`list --json` prints a list like this:
```json
[{"name": "sprite-editor", "description": "Sprite editor for STOS sprite banks", "opens": [".mbk", ".spr"], "gui": true}, ...]
```
- `opens` = the file types the tool can open when you give a file on the command line.
- `gui` = `true` if the tool opens a window; `false` if it just runs and exits.

**Exit codes** of the tools: 0 = it worked, 1 = the tool failed (the message is on stderr), 2 = wrong usage (a bad or
missing option). A window tool returns the code of the window when you close it (normally 0).

**Note:** `--help` works for the five tools that do not open a window (`build`, `png-to-screen`, `png-to-sprites`,
`screen-to-png`, `bank-info`). The window tools (`workbench`, `sprite-editor`, `converter`) do not have a `--help`: they take
`--help` as a file name. Their arguments are all listed below.

The old module commands still work too: `python -m stos_toolkit.sprite_editor`, `python -m stos_toolkit.png_converter`,
`python -m stos_toolkit.png_to_sprites`.

### 3.2 `workbench`: all tools in one window
```
stos-toolkit workbench [--project FOLDER [--assets-folder NAME]] [file ...]
```

| Argument | Meaning |
|---|---|
| `file ...` | files to open, each in its own tab. The tool is chosen by the file type (section 4.3). |
| `--project FOLDER` | open the project in this folder. If the folder has no `stos-toolkit.json`, the workbench asks once whether to create the Toolkit files there (section 5.2). |
| `--assets-folder NAME` | only used when that question creates a new project: the name of the folder for the built files (default `assets`). STOS Studio passes its own `assetsFolder` setting here. |

Without `--project`, the workbench opens the project you had open last time (if it is still there).

Examples:
```bash
.venv/bin/stos-toolkit workbench
```
```bash
.venv/bin/stos-toolkit workbench testdata/BALLS.MBK testdata/balls_sheet.png
```
```bash
.venv/bin/stos-toolkit workbench --project ~/STOS/MyGame --assets-folder resources
```

### 3.3 `sprite-editor`: the sprite editor in its own window
```
stos-toolkit sprite-editor [bank.MBK | bank.SPR]
```
Opens the sprite editor; with a file name it opens that bank. Only the first file name is used.

```bash
.venv/bin/stos-toolkit sprite-editor testdata/BALLS.MBK
```

### 3.4 `converter`: the picture converter in its own window
```
stos-toolkit converter [picture]
```
Opens the converter; with a file name it opens that picture (PNG, JPEG, BMP, GIF, TIFF, or an ST screen `.NEO`, `.PI1`,
`.PAC`, or a packed-screen `.MBK`). Only the first file name is used.

```bash
.venv/bin/stos-toolkit converter testdata/balls_sheet.png
```

### 3.5 `png-to-screen`: a picture to an ST screen
```
stos-toolkit png-to-screen INPUT OUTPUT [options]
```
- `INPUT`: the picture (PNG, JPEG, ... anything Pillow reads). An ST screen cannot be the input here; open it in the
  converter window instead.
- `OUTPUT`: the screen to write. **The extension decides the format:** `.neo`, `.pi1`, `.pac` (STOS packed screen) or
  `.mbk` (a STOS bank that holds a packed screen).

| Option | Default | Meaning |
|---|---|---|
| `--fit fit\|fill\|stretch\|center` | `fit` | how the picture becomes 320x200. `fit`: keep the proportions, add bars; `fill`: keep the proportions, crop; `stretch`: ignore the proportions; `center`: no scaling. |
| `--dither none\|floyd\|ordered` | `floyd` | `none`: nearest colour; `floyd`: smooth (Floyd-Steinberg); `ordered`: a regular 4x4 pattern |
| `--colours N` | `16` | use at most N colours (1 to 16) |
| `--palette auto\|FILE` | `auto` | `auto` picks the best colours for this picture. Or take the palette of a file: `.neo`, `.pi1`, `.pac`, `.mbk` / `.spr`, or an indexed (palette) PNG. |
| `--background #RRGGBB` | `#000000` | the colour of the bars and of transparent areas |
| `--include #RRGGBB,...` | none | colours that must be in the palette (for example `#ffffff` for thin white lines that would otherwise get lost) |
| `--preview FILE.png` | none | also save the result as a PNG, to look at it |

It prints the palette and a `PALETTE $...` line for your STOS program (section 10).

```bash
.venv/bin/stos-toolkit png-to-screen title.png TITLE.PI1 --dither ordered --include '#ffffff'
```
```bash
.venv/bin/stos-toolkit png-to-screen title.png TITLE.MBK --fit fill --preview check.png
```

### 3.6 `png-to-sprites`: pictures to a sprite bank
```
stos-toolkit png-to-sprites INPUT... OUTPUT [options]
```
The **last** name is always the output, and it must end in `.MBK` (with the STOS bank header) or `.SPR` (without it).
There are three ways to give the pictures:
- **one sheet cut into a grid**: `sheet.png BANK.MBK --cell 32x32`
- **one sheet with sprites anywhere**: `sheet.png BANK.MBK --auto` (auto-slice)
- **one picture per sprite**: `a.png b.png c.png BANK.MBK`

Cutting a sheet:

| Option | Default | Meaning |
|---|---|---|
| `--cell WxH` | none | cut one sheet into cells of this size, e.g. `32x32` |
| `--margin N` | `0` | with `--cell`: empty space around the edge of the sheet |
| `--spacing N` | `0` | with `--cell`: empty space between the cells |
| `--keep-empty` | off | with `--cell`: keep cells with nothing visible (normally they are skipped) |
| `--auto` | off | find the sprites on one sheet by the empty space between them (instead of `--cell`) |
| `--gap N` | `4` | with `--auto`: two parts need at least N empty pixels between them to be two sprites |
| `--min-pixels N` | `1` | with `--auto`: ignore specks with fewer than N visible pixels |
| `--align WHERE` | keep each size | put all sprites in cells of the same size: `center`, `top`, `bottom`, `left`, `right`, `top-left`, `top-right`, `bottom-left`, `bottom-right` |

Transparency, size and hotspot:

| Option | Default | Meaning |
|---|---|---|
| `--transparent #RRGGBB` | none | this exact colour becomes transparent (for pictures without an alpha channel, e.g. a magenta background) |
| `--trim` | off | cut the empty space around the sprites; all frames get the same cut, so animations stay lined up |
| `--hotspot SPEC` | `topleft` | `topleft`, `center`, `bottom` (bottom centre, good for feet) or `x,y` |

Colours:

| Option | Default | Meaning |
|---|---|---|
| `--colours N` | `16` | use at most N colours (1 to 16) |
| `--palette auto\|FILE` | `auto` | `auto` = the best colours; or the palette of a `.MBK` / `.SPR` / `.neo` / `.pi1` / `.pac` / indexed PNG (to match graphics you already have) |
| `--include #RRGGBB,...` | none | colours that must be in the palette |
| `--background #RRGGBB` | `#000000` | colour 0 of an automatic palette (= the STOS screen background) |
| `--no-background` | off | do not reserve colour 0; the darkest colour comes first instead |
| `--dither none\|floyd\|ordered` | `none` | small sprites usually look better without dithering |
| `--preview FILE.png` | none | also save all sprites as one PNG sheet |

Rules the command checks (exit code 2 if broken): give at least one picture and the output; use `--cell` **or**
`--auto`, not both; `--cell` and `--auto` work on exactly one sheet; `--gap` and `--min-pixels` are at least 1;
`--colours` is 1 to 16.

STOS sprites are a multiple of 16 pixels wide: narrower pictures get transparent pixels added on the right. The
biggest sprite is 255 rows high and 255 x 16 pixels wide. Like `png-to-screen`, the command prints a `PALETTE $...`
line. More about each step, and about auto-slice: [png-to-sprites.md](png-to-sprites.md).

```bash
.venv/bin/stos-toolkit png-to-sprites balls_sheet.png BALLS.MBK --cell 32x32 --margin 1 --spacing 1 --transparent '#ff00ff' --hotspot bottom
```
```bash
.venv/bin/stos-toolkit png-to-sprites ripped.png HERO.MBK --auto --min-pixels 40 --align bottom --hotspot bottom --preview check.png
```
```bash
.venv/bin/stos-toolkit png-to-sprites walk1.png walk2.png walk3.png WALK.MBK --trim --palette HERO.MBK
```

### 3.7 `screen-to-png`: look at an ST screen
```
stos-toolkit screen-to-png INPUT OUTPUT.png [--scale N]
```
- `INPUT`: `.neo`, `.pi1`, `.pac`, or a `.mbk` that holds a packed picture. Packed pictures may be any size and any of
  the three ST resolutions; high-resolution (monochrome) pictures come out black on white.
- `--scale N` (default 1): make the PNG N times bigger, with sharp pixels.

```bash
.venv/bin/stos-toolkit screen-to-png INTRO.PAC intro.png --scale 2
```

### 3.8 `build`: build a project's graphics
```
stos-toolkit build [PROJECT] [--status] [--only NAME ...] [--force] [--init [--assets-folder NAME]]
```

| Argument | Meaning |
|---|---|
| `PROJECT` | the project folder (default: the current folder) |
| (no option) | build every item that is missing or out of date |
| `--status` | show every item and its status; builds nothing |
| `--only NAME [NAME ...]` | build only these items |
| `--force` | rebuild everything, **and** overwrite files that were changed by hand or not built by this project |
| `--init` | start a project in the folder: an empty `stos-toolkit.json`, an `art/` folder (your pictures) and an `assets/` folder (the built files). Existing files are not touched. |
| `--assets-folder NAME` | with `--init`: another name for the folder of built files (default `assets`) |

It prints one line per item, starting with `built`, `ok` (up to date), `FAILED`, `EDITED` (changed by hand: refused),
`EXISTS` (not built by this project: refused) or `NOSOURCE`, and then a summary such as `1 built, 2 up to date, 0 problem(s)`.

Exit codes: 0 = fine (or nothing to do), 1 = an item failed or was refused, 2 = wrong usage or a problem in the manifest.
The manifest and the statuses are explained in [project-manifest.md](project-manifest.md).

```bash
.venv/bin/stos-toolkit build --init ~/STOS/MyGame
```
```bash
.venv/bin/stos-toolkit build ~/STOS/MyGame --status
```
```bash
.venv/bin/stos-toolkit build ~/STOS/MyGame --only balls title
```

### 3.9 `bank-info`: describe a sprite bank
```
stos-toolkit bank-info BANK.MBK [--preview FOLDER]
```
Prints the bank as JSON: for every sprite its `number` (from 1, like STOS), `width`, `height`, `hot_x`, `hot_y`, and the
16 palette colours as `#rrggbb`. With `--preview FOLDER` it also writes `1.png`, `2.png`, ... (transparent background) and
adds their full paths as `preview`. A file that is not a sprite bank gives an error and exit code 1. STOS Studio uses this
for sprite hints; you can use it to check a bank without opening the editor.


## 4. The workbench

**Look and theme (all tools).** Every window uses the same font (Atkinson Hyperlegible, a typeface made to be easy to read;
it is free under the SIL Open Font License, see `src/stos_toolkit/fonts/OFL.txt`) and the same colours, which are all Atari ST
colours. **View, Theme** chooses *Same as system* (the default), *Light* or *Dark*. The choice is remembered and is the same
for the workbench, the sprite editor and the converter. The colours of your artwork are never changed by the theme.

**Palette strip (workbench).** Under the tabs, one bar shows the 16 colours of the open file, each with its number. It follows the
active tab (sprite bank, or the last converted result) and is hidden while there is no palette. Hover a swatch to see its colour
(`$742`); click it to copy that colour for your STOS program.

**Messages (all tools).** Routine news (Saved, Opened, Copied, Built) appears in the status bar at the bottom of the window and goes
away by itself. A dialog appears only for a problem or a question. A problem says what could not be done, why, and what to try.
A question has buttons named for what they do (for example **Discard changes** / **Keep editing**); the safe button is the default.
Start it with `.venv/bin/stos-toolkit workbench` (all arguments: section 3.2). Topic page: [workbench.md](workbench.md).

The workbench is one window that holds the sprite editor and the converter as **tabs**, one tab per file, plus the
**Project** panel on the left. The tools inside the tabs are exactly the same as when they run in their own window
(sections 6 and 7); only the menus differ a little (section 4.2).

### 4.1 The window
- **No tab open:** the middle shows a welcome page with three buttons: **New sprite bank**, **Convert a picture...**
  (pick a picture, it opens in a Converter tab) and **Open file...**.
- **Tabs:** each tab shows the file name, with ` *` at the end when it has unsaved changes. A converter tab that edits a
  project item is called `name (recipe)`. You can drag tabs to reorder them, and close one with its close button.
- **Title bar:** `STOS Toolkit`, or `STOS Toolkit - FOLDER` when a project is open.
- The **Project** panel can be moved to another side, or closed; bring it back with **View > Show project panel**.
- The workbench remembers its size, its position and whether the Project panel is open, and starts the same way next time. The standalone Sprite editor and Picture converter remember their size and position.

### 4.2 Menus
The menu bar **follows the tab** you are looking at: the File menu always has the workbench's own items, and the active
tab adds its own items in the middle. The Sprites tab also adds its **Edit** and **Sprite** menus. **View** and **Help** are always last. Order in every tool: File, (Project), Edit, Sprite, View, Help.

Shortcuts in this manual are written as on the Mac. On Windows and Linux use **Ctrl** instead of **Cmd**; there
Close tab, Quit and Redo use the system's own keys (for example Ctrl+F4 for Close tab and Ctrl+Y for Redo).

**File** menu:

| Item | Shortcut | What it does |
|---|---|---|
| New sprite bank | Cmd+N | a new Sprites tab with an empty bank |
| New converter | Cmd+Shift+N | a new, empty Converter tab |
| Open... | Cmd+O | open one or more files, each in the right kind of tab |
| Open recent | | the last 10 files and projects you opened, newest first, with their folder; files that are gone are left out. **Clear list** empties it. A project opens as with **Project > Open project...** |
| *(Sprites tab)* Save, Save as..., Import..., Export... | | see section 6.2 |
| *(Converter tab)* Save... | Cmd+S | see section 7.6 |
| Close tab | Cmd+W | close the active tab (asks first if it has unsaved changes) |
| Quit | Cmd+Q | close the workbench (asks about every tab with unsaved changes) |

**Edit** and **Sprite** menus (only while a Sprites tab is active): see section 6.2. **View** menu: *Show project panel*, and *Theme* (section 4).

**Help** menu (every tool):

| Item | What it does |
|---|---|
| User's manual | opens this manual as a web page in your browser |
| Keyboard shortcuts... | lists every shortcut of the window you are in |
| About STOS Toolkit | the version and a short description, with links to the manual, the source code on GitHub, the MIT licence, the font and its licence, and Ko-fi (on the Mac this item is in the application menu) |

**Project** menu: see section 5.4.

Shortcuts of a tool (the drawing tools B, G, S, ... of the sprite editor) only work in the tab you see. Cmd+B
(Build all) and F5 (Refresh status) work in every tab.

### 4.3 Open by file type
**Open...**, the welcome page, a double-click in the project's file list, dropping files and file names on the command
line all choose the tool by the file type:

| File | Opens in |
|---|---|
| `.mbk`, `.spr` sprite banks | a **Sprites** tab (sprite editor) |
| `.mbk` that holds a packed picture (not sprites) | a **Converter** tab |
| `.png`, `.jpg`, `.jpeg`, `.bmp`, `.gif`, `.tif`, `.tiff` | a **Converter** tab |
| ST screens `.neo`, `.pi1`, `.pac` | a **Converter** tab: the screen opens as an ordinary picture, so you can convert it again, change its palette or pack it |

- A file that is already open is not opened twice: the workbench switches to its tab.
- A file type the workbench does not know shows "The workbench does not know this file type".
- If a file cannot be read, an error is shown and no empty tab is left behind.
- The Open dialog lists the supported types and lets you pick several files at once.

### 4.4 Drag and drop
Drop one or more files anywhere on the workbench window: each opens as in section 4.3.

### 4.5 Unsaved changes
- A Sprites tab with unsaved changes shows ` *` in its tab title.
- **Close tab** or the tab's close button asks "This bank has changes that are not saved". **Discard changes** closes it, **Keep editing** (the default) keeps the tab open.
- **Quit** (or closing the window) goes through the tabs one by one, shows each tab that has unsaved changes and asks;
  one **No** cancels quitting.
- Converter tabs never ask: the converter keeps no unsaved work (your picture is not changed; you save a result when you
  want one).

### 4.6 Between the tools
- **Send to Sprite editor** (a button in a Converter tab, on the **Sprites** options): opens the converted sprites as a
  new, unsaved bank in a new Sprites tab, named after the picture. There you can touch them up and save them.

## 5. The project panel and the Project menu
A project is a folder with a `stos-toolkit.json` manifest. The manifest lists the **items** of the project (the
graphics), and for each one its **recipe**: the source picture(s), the output file and the converter settings. The
format: [project-manifest.md](project-manifest.md).

### 5.1 Opening a project
- **Project > Open project...** (or the **Open...** button at the top of the panel): pick a folder that contains
  `stos-toolkit.json`.
- **Project > New project...** (or **New...**): pick or create a folder. If it has no manifest yet, the Toolkit files are
  created at once (`stos-toolkit.json`, `art/`, `assets/`), without a question, because you asked for it.
- `stos-toolkit workbench --project FOLDER`: see section 5.2.
- The last project you opened is opened again at the next start. **Project > Close project** closes it and forgets it,
  so the next start opens no project.

### 5.2 Starting on a folder that is not a project yet
`stos-toolkit workbench --project FOLDER [--assets-folder NAME]` (this is what STOS Studio's "Open workbench" command
runs):
- If the folder is a Toolkit project, it opens at once.
- If the folder has no `stos-toolkit.json`, the workbench asks **once**: "Create the Toolkit files here?". Only **Yes**
  writes anything: the manifest, an `art/` folder for your pictures and an assets folder for the built files (`assets/`,
  or the `--assets-folder` name). Your other files (such as `main.stos`) are not touched. **No** opens the workbench
  without a project.
- If the project has a `.gitignore` that does not list `.stos-toolkit/` (the Toolkit's small state folder), a second
  question offers to add that line. Say **Yes** only if your built files are not committed either (section 8). The
  Toolkit never creates a `.gitignore` itself.
- **New project...** asks the same `.gitignore` question.

### 5.3 The panel
From top to bottom:
- The **project name** (hover over it to see the full path) and the **Open...** / **New...** buttons.
- **Items (stos-toolkit.json)**: a table with the columns **Item** (its name), **Output** (the file it makes) and
  **Status**. Hover over an item to see its type, sources and output; hover over a status to see the details.
  The status has a coloured dot (the dot stays visible on the selected row):

  | Status | Colour | Meaning |
  |---|---|---|
  | `up to date` | green | nothing changed since the last build |
  | `out of date` | orange | a source picture, palette file or setting changed: build it again |
  | `missing` | grey | the output file does not exist yet |
  | `edited by hand` | red | the output was changed after the last build (for example in the sprite editor) |
  | `not built by this project` | red | the output exists, but this project did not make it |
  | `source missing` | red | a source picture or palette file is not there |

  **Double-click an item** to edit its recipe (section 5.6).
- Buttons **Build all**, **Build selected** and **Refresh**.
- **Files**: the project's banks, screens, pictures, the manifest and `.stos` / `.asc` files (other files and hidden
  folders are not shown). Double-click a file to open it in the right tab (section 4.3).
- **Build log**: what happened, with the same lines as `stos-toolkit build`, and messages such as
  `added balls to the project` or `manifest problem: ...`.

The statuses refresh by themselves: after you save in any tab, when you switch tabs, and when you come back to the
window from another program. So a hand edit in a Sprites tab, or a picture you changed in another paint program,
shows up at once. If you edit `stos-toolkit.json` by hand and make a mistake, the log says `manifest problem: ...` (once)
and the panel keeps using the last good manifest.

### 5.4 The Project menu

| Item | Shortcut | Enabled when | What it does |
|---|---|---|---|
| Open project... | | always | open a project folder |
| New project... | | always | start a project in a folder (or open it if it is one already) |
| Close project | | a project is open | close it; the next start opens no project |
| Build all | Cmd+B | a project is open | build every item that needs it |
| Build selected item | | an item is selected | build only that item |
| Refresh status | F5 | a project is open | check all statuses again |
| Add picture to project... | | a project is open and the active tab is a Converter tab that is not already a recipe | section 5.5 |
| Edit recipe of selected item | | an item is selected | section 5.6 |

### 5.5 Building, and how hand-edited files are protected
**Build all** / **Build selected** only make what is missing or out of date; items that are up to date are skipped.

If a built file was **changed by hand** (for example you drew in a Sprites tab and saved), or a file with that name
exists that this project did not make, the build does **not** overwrite it. Instead it lists those files and asks
"Overwrite changed files?":
- **Overwrite files**: those items are rebuilt, and your hand edits in them are lost.
- **Keep my files** (the default): they are left alone and stay `edited by hand` / `not built by this project`.

Files are written safely (first to a temporary file, then renamed), so a failing item keeps its old output, and one
failing item does not stop the others. On the command line the same protection applies; there `--force` is the "Yes".

Tip: if you want to keep hand edits for good, make the edited bank the source of a `copy` item, or give the hand-made
bank another output name.

### 5.6 Add to project, Edit recipe and Update recipe
**Add to project...** (a button in a Converter tab, also **Project > Add picture to project...**): adds the picture of
the tab, with the options you set, as a new item.
1. Open a picture in a Converter tab and set the options (Screen or Sprites tab) until the result looks right.
2. Press **Add to project...**. A dialog asks for:
   - **Item name**: the picture's name; a number is added if the name is taken (`balls2`).
   - **Output file**: default `assets/NAME.MBK` (the picture name in capitals, without spaces or other signs, cut to 8
     characters; for example `balls_sheet.png` gives `assets/BALLS_SH.MBK`). It must be an Atari
     name: up to 8 letters, a dot, up to 3 letters. Sprites end in `.MBK` or `.SPR`; screens in `.MBK`, `.PI1`, `.PAC` or
     `.NEO`.
3. **OK**: the picture is copied into the project's `art/` folder if it is not in the project yet (a number is added to
   the name if a different file with that name is there). The settings are saved in `stos-toolkit.json`, and the item is
   built at once. The tab now becomes that item's recipe tab (`name (recipe)`).

If something is wrong (a bad name, a name that is already used), a message says why and the dialog comes back. A
palette file used in the options must be inside the project folder, because the manifest only holds paths inside it.

**Edit recipe** (double-click an item, or **Project > Edit recipe of selected item**): opens the item's source picture in
a Converter tab called `name (recipe)`, with the settings from the manifest and on the right options tab (Screen or
Sprites). If the recipe is already open, the workbench switches to its tab.
- A `copy` item has no recipe: its output file is opened instead.
- An item made of several pictures can only be edited in `stos-toolkit.json` (a message says so).

**Update recipe** (a button that replaces **Add to project...** in a recipe tab): saves the current options in the
manifest and rebuilds the item. You must be on the same options tab as the item (Screen for a screen, Sprites for a
sprite bank); otherwise a message tells you to switch.

An ST screen (`.pi1`, `.neo`, `.pac`) can be a source too, for example to pack an old picture into a STOS bank.

## 6. The sprite editor
Start it on its own with `.venv/bin/stos-toolkit sprite-editor [bank.MBK]`, or in the workbench (**New sprite bank**, or
open a `.MBK` / `.SPR`).

### 6.1 The window
- **Middle:** the zoomed **pixel grid** of the current sprite. Transparent pixels show a grey checkerboard. Thin grid lines show the pixels (only at zoom 6 and more); stronger blue
  lines show every 16 pixels (one "word", the unit STOS sprite widths are counted in). The **hotspot** is a red square
  with a diagonal line.
  - **Zoom:** hold **Cmd** (Ctrl on Windows and Linux) and turn the mouse wheel, or pinch on the trackpad. The pixel
    under the mouse stays where it is.
  - **Move around:** scroll as usual, or hold **Space** and drag with the left button (the pointer becomes a hand);
    dragging with the middle button does the same. Nothing is drawn while you move the view.
- **Tools** (top, two rows of five buttons): the drawing tools (section 6.3). The active tool is filled blue; hover a tool to see its key.
- **Sprites** panel (left): the list of sprites with small pictures and `number  (width x height)`, and the buttons
  **New sprite...**, **Duplicate**, **Move up**, **Move down**, **Delete** (section 6.5).
- **Palette and preview** panel (right): the palette (section 6.4), **Zoom** (1 to 40; opening a bank picks the largest zoom that shows the whole sprite), the **Grid** check box,
  an info line (`Sprite 1: 16x16 px   hotspot (0, 0)   colour 1`), the reminder that the left button draws and the right button erases, and the animation preview (section 6.6).

The side panels can be moved, not closed. The window title is `STOS Sprite Editor - NAME`, with ` *` when there are
unsaved changes.

### 6.2 Menus
Shortcuts are written as on the Mac (Cmd); on Windows and Linux use Ctrl (see section 4.2).

**File** menu (in the workbench, New and Open are the workbench's own; the rest is the same):

| Item | Shortcut | What it does |
|---|---|---|
| New bank | Cmd+N | a new bank with one empty 16x16 sprite and the default palette (asks first if there are unsaved changes) |
| Open... | Cmd+O | open a `.MBK` / `.SPR` bank (asks first if there are unsaved changes) |
| Save | Cmd+S | save to the same file; a new bank asks for a name (Save as) |
| Save as... | Cmd+Shift+S | save under a new name. **The extension decides:** `.MBK` is written with the STOS bank header, `.SPR` without it |
| Import PNG as new sprite... | | add one PNG as a new sprite at the end of the list |
| Import PNG sheet as sprites... | | cut a PNG sheet into equal cells and add each cell as a sprite (section 6.7) |
| Export sprite as PNG... | | save the current sprite as a PNG (transparent where the sprite is transparent) |
| Export all sprites as PNG sheet... | | save all sprites as one PNG; asks how many sprites per row (default up to 8) |
| Copy PALETTE line | | copies `PALETTE $000,$777,...` of this bank, to paste into your STOS program (STOS does not read the bank's palette) |
| Copy load and PALETTE lines | | copies `load "C:\CODE\NAME.MBK"` and the PALETTE line; `C:\CODE` is where STOS Studio puts the files when you Run (change it by hand if you changed its `codeFolder` setting) |

When importing, every colour is snapped to the nearest colour of the bank's **current palette**, and pixels that are
mostly transparent (alpha below 128) stay transparent. The width is padded to a multiple of 16 with transparent pixels.
To import with a palette made for the picture, convert it in the converter first (section 7) and use **Send to Sprite
editor**.

The exported sheet has 1 pixel of space around and between the sprites, so you can import it again with margin 1 and
spacing 1.

**Edit** menu:

| Item | Shortcut | What it does |
|---|---|---|
| Undo | Cmd+Z | undo the last change (up to 100 steps). The menu says what it takes back, for example *Undo flip*, *Undo rectangle* or *Undo colour 5*; it is greyed out when there is nothing to undo |
| Redo | Cmd+Shift+Z | redo what you undid; named the same way (*Redo flip*) |
| Select all | Cmd+A | select the whole sprite |
| Deselect | Esc | remove the selection box |
| Copy | Cmd+C | copy the selected pixels |
| Cut | Cmd+X | copy the selected pixels and make them transparent |
| Paste | Cmd+V | paste (section 6.3, Select) |
| Delete selection | Backspace | make the selected pixels transparent |

**Sprite** menu (changes the whole sprite):

| Item | Shortcut | What it does |
|---|---|---|
| Flip horizontally | | mirror the sprite left to right |
| Flip vertically | | mirror the sprite top to bottom |
| Shift left / right / up / down (wraps around) | Cmd+Left / Right / Up / Down | move all pixels by one; what falls off one edge comes back at the other |
| Resize... | | one dialog for the width in 16-pixel words (1 to 20) and the height in rows (1 to 255), with the size in pixels shown under the fields. The top-left part is kept; new space is transparent. |
| Clear | | make the whole sprite transparent |

Undo covers drawing, the palette, the hotspot and the sprite list (add, duplicate, delete, move, import).

### 6.3 Tools
Pick a tool in the toolbar or with its key. One tool is active at a time. With most tools the **left** mouse button draws
in the selected colour and the **right** button erases (makes pixels transparent).

| Tool | Key | Left button | Right button |
|---|---|---|---|
| Pencil | B | draw pixels; dragging draws a connected line | erase pixels |
| Line | L | drag from start to end; you see the line while dragging | erase along a line |
| Rectangle | R | drag a rectangle outline | erase an outline |
| Filled rectangle | Shift+R | drag a filled rectangle | erase a filled area |
| Ellipse | E | drag an ellipse outline inside the box | erase an outline |
| Filled ellipse | Shift+E | drag a filled ellipse | erase a filled area |
| Fill | G | flood fill the area of the same colour (transparent counts as its own colour) | fill with transparency |
| Pick colour | I | take the colour of the clicked pixel as the drawing colour | (same) |
| Select | S | drag a box to select; drag **inside** the box to move those pixels | (same) |
| Hotspot | H | click to put the hotspot on that pixel | (same) |

More about **Select**:
- Moving a selection leaves transparency where the pixels were, and the box always stays inside the sprite.
- **Paste** puts the copied pixels at the top-left corner of the current selection (or at the top-left of the sprite),
  selects them and switches to the Select tool, so you can drag them where you want. Transparent pixels of what you
  paste leave the pixels underneath alone. Anything that does not fit is cut off.
- You can paste into another sprite of the bank, and into another bank opened in the same window (the stand-alone
  editor's File > Open). Each Sprites tab of the workbench has its own clipboard, and it is not the Mac clipboard.
- Choosing another sprite in the list removes the selection.

### 6.4 The palette
16 colours in a 4 x 4 grid, numbered 0 to 15; the selected one has a yellow frame.
- **Click** a colour to draw with it.
- **Double-click** a colour to change it: the ST colour picker opens with three sliders (Red, Green, Blue), each from
  0 to 7 like the ST's 3 bits per channel, a big swatch and the colour as STOS writes it (`$742`). Every colour you can
  pick is a colour the ST can show. **Set colour** applies it; this can be undone.
- Colour 0 is the STOS screen background. Transparent pixels are not colour 0 in the editor; they are their own thing,
  drawn with the checkerboard (and erased with the right button).

A `.SPR` mouse file without a palette opens with the default palette.

### 6.5 The sprite list
- Click a sprite to edit it.
- **New sprite...**: one dialog asks for the width in 16-pixel words (1 to 20, start 1) and the height in rows
  (1 to 255, start 16), and shows the size in pixels; the new, empty sprite is added at the end.
- **Duplicate**: a copy right after the current sprite.
- **Delete**: removes the current sprite.
- **Move up** / **Move down**: changes the order. The order gives the image numbers in STOS; the list counts from 1, like
  STOS (list number 1 is `SPRITE n,x,y,1`).

All of these can be undone.

### 6.6 Animation preview
Plays a range of sprites as an animation.
- **From** / **to**: the first and last sprite of the range (list numbers, from 1).
- **fps**: frames per second, 1 to 60 (start 8).
- **Play** / **Stop**.

Every frame is drawn with its **hotspot on the same point** (a red dot), like STOS draws a sprite at one x, y. The
preview zooms (1 to 4 times) and places the frames so that all frames of the range fit, also when the hotspot is at the
feet. So you can check that the hotspots of an animation line up.

### 6.7 The "Import PNG sheet" dialog
Shows the size of the picture and asks:

| Field | Range | Start value | Meaning |
|---|---|---|---|
| Cell width | 1 to 4080 | 16 | width of one cell in pixels |
| Cell height | 1 to 255 | 16 (or the picture height if smaller) | height of one cell |
| Margin (edge) | 0 to 64 | 0 | empty space around the edge of the sheet |
| Spacing (between) | 0 to 64 | 0 | empty space between the cells |
| Skip empty (fully transparent) cells | on / off | on | do not add cells with nothing visible |

The line **Grid: N cells** shows how many whole cells fit. Only whole cells are used, row by row. If no cell has visible
pixels, a message says so. The new sprites are added at the end of the list, and the first of them is selected.

For sheets that are not on a grid, use the converter's **Find sprites automatically** (section 7.3) and then **Send to
Sprite editor**.

## 7. The picture converter
Start it on its own with `.venv/bin/stos-toolkit converter [picture]`, or in the workbench (**New converter**,
**Convert a picture...**, or open a picture or ST screen). Topic page: [converter-window.md](converter-window.md).

It turns a picture into an **ST screen** (tab **Screen**) or a **sprite bank** (tab **Sprites**). Every change of an
option converts again after a short pause, so the result always matches the options.

### 7.1 The window
- **Left:** the options, in two tabs: **Screen** and **Sprites**. The tab you choose decides what you make.
- **Middle:** the **Original** (always fitted to its pane) and the **Result**. **Zoom** sets the zoom of the result:
  `fit` or 1 to 8. Screens start at `fit`, sprites at 3. A screen is shown as the ST will show it; sprites are shown on
  colour 0, like STOS shows them.
- **Below:** an info line (sizes, colours used, or an error in red), then the buttons **Open picture...**, **Save...**,
  **Copy PALETTE line**, **Send to Sprite editor** (workbench, Sprites tab only), **Add to project...** or **Update
  recipe** (workbench, with a project open), and the 16 colours of the result.

Open a picture with **Open picture...**, File > Open picture..., or by dropping it on the window (the stand-alone window
uses only the first dropped file; the workbench opens each in its own tab). Pictures: PNG, JPEG, BMP, GIF, TIFF, and
also ST screens (`.neo`, `.pi1`, `.pac`, packed `.mbk`) when given on the command line, dropped, or opened in the
workbench.

### 7.2 Screen options

The window shows plain words; the command line uses the short names in the *Choices* column (the same ones the manifest uses).

| Option | Choices | Start value | Meaning |
|---|---|---|---|
| Size (`--fit`) | fit, fill, stretch, center | fit | *Keep proportions, bars at the sides* (fit); *Keep proportions, crop the edges* (fill); *Stretch to the whole screen* (stretch); *No scaling, centre it* (center) |
| Dithering | none, floyd, ordered | floyd | *No dithering*, *Floyd-Steinberg*, *Ordered (a fixed pattern)*: how missing colours are mixed (see section 7.5) |
| Most colours | 1 to 16 | 16 | the most colours the palette may have |
| Bar colour | a colour button (opens the ST colour picker) | #000000 | the colour of the bars (and of transparent parts) |
| Palette from | auto, or **From file...** | auto | auto picks the best colours; **From file...** takes the palette of a `.mbk`, `.spr`, `.neo`, `.pi1` or indexed `.png`; **Auto** goes back |
| Always include | text, e.g. `#ffffff, #000000` | empty | colours that must be in the palette (`--include`) |

The result is always a low-resolution screen, 320x200 with 16 colours.

### 7.3 Sprites options

| Option | Choices | Start value | Meaning |
|---|---|---|---|
| Cut a sheet into cells | on / off | off | cut the picture into a grid of equal cells |
| Cell width / Cell height | 1 to 2000 / 1 to 255 | 32 / 32 | size of one cell (only with the grid) |
| Margin / Spacing | 0 to 64 | 0 / 0 | space around the edge / between cells (only with the grid) |
| Skip empty cells | on / off | on | leave out cells with nothing visible (only with the grid) |
| Find sprites automatically | on / off | off | **auto-slice**: find the sprites by the empty space between them (section 7.4) |
| Gap (pixels) | 1 to 64 | 4 | only with auto-slice: the empty space that separates two sprites |
| Ignore specks under | 1 to 100000 | 1 | only with auto-slice: the smallest sprite, in visible pixels |
| Transparent colour | on / off, and a colour button | off, #ff00ff | that exact colour becomes transparent (for pictures without alpha) |
| Trim empty space | on / off | off | cut empty space around the sprites, the same cut for all |
| Same size for all (`--align`) | none, center, top, bottom, left, right, top-left, top-right, bottom-left, bottom-right | none | *No: keep each size*, or give all sprites the size of the biggest, placed as chosen; `bottom` = the feet on one line |
| Hotspot | topleft, center, bottom | topleft | the hotspot of every sprite: *Top left*, *Centre*, *Bottom centre (the feet)*. A recipe from the manifest can also have `x,y`; it then shows in the list. |
| Dithering | none, floyd, ordered | none | as for screens; small sprites usually look better without |
| Most colours | 1 to 16 | 16 | the most colours |
| Background (colour 0) | a colour button | #000000 | colour 0 = the STOS screen background. **Right-click** the button for **none**: no colour is reserved, the darkest colour comes first |
| Palette from | auto, or **From file...** | auto | as for screens; also a `.mbk` / `.spr` sprite bank, to match sprites you already have |
| Always include | text | empty | colours that must be in the palette |

How the picture is cut:
- **Cut a sheet into cells** and **Find sprites automatically** exclude each other: checking one unchecks the other. The
  fields that do not belong to the chosen way are greyed out.
- With **neither** checked, the whole picture becomes **one** sprite.
- With the grid, the cells are drawn over the original; with auto-slice, the sprites that were found are boxed on the
  original (light blue lines).

### 7.4 Auto-slice: Find sprites automatically
For sprite sheets that are not on a grid, such as sheets ripped from a game, where the sprites have different sizes.
The sheet is cut into rows at the empty horizontal lines, and each row into sprites at the empty vertical lines. The
sprites come out in reading order: top to bottom, left to right.
- The sheet needs **transparency**: an alpha channel, or **Transparent colour** set to the background colour.
- **Gap**: raise it if one sprite is cut in two (a thin arm, a flying hat or a spark closer than the gap stays with its
  sprite); lower it if two sprites are joined.
- **Ignore specks under**: raise it to drop stray dots or a credit line.
- **Same size for all** `Yes, on the bottom edge` together with **Hotspot** `Bottom centre` makes all frames the same size with the feet on one line,
  so an animation does not jump.
- Limits: a sprite whose parts are further apart than the gap is split. *Same size for all* only looks at the edges of the
  pictures, so in a frame with an arm reaching out the body may shift; fix those hotspots in the sprite editor.

The same on the command line: `--auto`, `--gap`, `--min-pixels`, `--align` (section 3.6). Recipes keep these settings as
`auto`, `gap`, `min_pixels` and `align`. More: [png-to-sprites.md](png-to-sprites.md).

**Status:** auto-slice works and is tested, but it has not been tried in STOS/Hatari yet.

### 7.5 Palette snapping and dithering
- **Palette snapping:** the ST shows 16 colours at a time out of 512. The converter picks up to 16 colours (or takes
  them from a file), snaps every colour to the ST's 3 bits per channel, and maps every pixel to one of them.
- **Always include** makes sure some colours are in the palette. Without it, small details (thin white lines, text) can
  lose their colour because there are few pixels of it.
- **Dithering** mixes two colours in a pattern to fake a colour that is not in the palette:
  - `none`: every pixel gets the nearest colour (clean, but gradients get bands);
  - `floyd` (Floyd-Steinberg): spreads the error to the neighbours (smooth, a bit noisy);
  - `ordered`: a regular 4x4 pattern (the classic look).
- The STE's extra colour bit is not used yet: colours are ST colours.

### 7.6 Saving and output formats
**Save...** (also File > Save..., Cmd+S) writes the result. **The extension you type decides the format.**

| Options tab | Formats | Default name |
|---|---|---|
| Screen | `.PI1` (DEGAS), `.NEO` (NEOchrome), `.PAC` (STOS packed screen), `.MBK` (STOS bank 5 with the packed screen) | the picture's name with `.PI1` |
| Sprites | `.MBK` (sprite bank with the STOS bank header), `.SPR` (without it) | the picture's name with `.MBK` |

- **Copy PALETTE line** puts a line like `PALETTE $000,$200,...` on the clipboard, ready to paste into a STOS program
  (section 10).
- When an option is wrong (an unreadable palette file, a bad Always include text), the message shows in red and **Save**
  and **Copy PALETTE line** are disabled until it is fixed. The window never shows a half-converted result.
- The stand-alone window has a File menu with **Open picture...** (Cmd+O) and **Save...** (Cmd+S).

Formats in detail: [screen-formats.md](screen-formats.md), [packed-screens.md](packed-screens.md),
[mbk-format.md](mbk-format.md).

## 8. A STOS project: folders and files
A typical project, made by STOS Studio and the Toolkit together:

```
MyGame/
  main.stos             your program (STOS Studio; the Toolkit never touches it)
  stos-toolkit.json     the manifest: the items and their recipes (commit it to git)
  art/                  source pictures (PNG sheets, title pictures, ...)
  assets/               the built Atari files: BALLS.MBK, TITLE.MBK, ... (STOS Studio copies them to the ST drive)
  .stos-toolkit/        the Toolkit's notes about the last build (state.json; safe to delete)
  .gitignore            if you use git: see below for .stos-toolkit/
```

- `stos-toolkit build --init`, **Project > New project...** and the "Create the Toolkit files here?" question make
  `stos-toolkit.json`, `art/` and `assets/` (or another assets folder name).
- The folder names are remembered in the manifest (`"art_folder"`, `"assets_folder"`) only when they differ from `art`
  and `assets`.
- Item types: `sprites` (a picture or pictures to a `.MBK` / `.SPR`), `screen` (a picture to `.NEO` / `.PI1` / `.PAC` /
  `.MBK`) and `copy` (a file copied as it is, for example music).
- Output names must be Atari names (8 letters, a dot, 3 letters), and all paths stay inside the project folder.
- If you delete `.stos-toolkit/`, the next build cannot tell what it made before, so existing outputs show as `not built
  by this project` until you rebuild them (with `--force`, or **Yes** in the workbench).
- With git, treat `.stos-toolkit/` the same way as the built files. If you commit `assets/` (so others can run the game
  without building it), commit `.stos-toolkit/` too: without it a fresh clone shows every output as `not built by this
  project` and refuses to rebuild it after an edit. If `assets/` is in `.gitignore`, add `.stos-toolkit/` there as well.

All the manifest keys and settings, with an example: [project-manifest.md](project-manifest.md).

## 9. Working with STOS Studio
[STOS Studio](https://github.com/dimfilhub/STOS-Studio) is the VS Code extension that writes, builds and runs STOS
programs (in Hatari). The Toolkit makes the graphics. Each works without the other; together:
- In STOS Studio, set the Toolkit folder. STOS Studio then starts the Toolkit through `stos-toolkit`, and uses
  `stos-toolkit list --json` to know the tools.
- **Open workbench (STOS-Toolkit)** (a command, also in the Explorer menu) runs `stos-toolkit workbench --project
  <your project> --assets-folder <its assets folder>` (section 5.2).
- **Run** in STOS Studio first runs `stos-toolkit build` when the project has a `stos-toolkit.json` (setting
  `stosStudio.buildToolkitGraphics`), then copies the assets folder onto the emulated drive. STOS Studio never uses
  `--force`: a file you edited by hand is never overwritten; Studio asks whether to run anyway.
- STOS Studio also has the commands **Build graphics (STOS-Toolkit)** and **Show graphics status (STOS-Toolkit)**.
- A STOS Studio project needs its own `main.stos`: create the project with *STOS Studio: New STOS project...* first,
  then add the Toolkit part.

What the Toolkit does **not** do: convert `.stos` files or run Hatari. That is STOS Studio's job.

Still to do on the STOS Studio side (see its TODO): an "Open sprite editor" command and an Explorer right-click on
`.mbk` / `.spr` files.

## 10. Using the results in STOS
**STOS does not take a sprite palette from the bank by itself.** `GET SPRITE PALETTE` / `GET PALETTE (1)` do not read
it. Put the printed (or copied) `PALETTE $...` line in your program instead:

```
10 MODE 0 : CURS OFF : FLASH OFF : HIDE
20 LOAD "BALLS.MBK"
30 PALETTE $000,$200,$300,$400,$411,$511,$611,$622,$777,$000,$000,$000,$000,$000,$000,$000
40 FOR I=1 TO 4 : SPRITE 1,160,150,I : WAIT 8 : NEXT I
50 GOTO 40
```
(This is the tested program for `testdata/BALLS.MBK`; your own bank gets its own `PALETTE` line. The sprite editor's list
uses the same image numbers as STOS, from 1.)

A screen in `.PI1` / `.NEO` loads into a screen bank, and there `GET PALETTE` works:

```
10 MODE 0 : CURS OFF : FLASH OFF : HIDE
20 RESERVE AS SCREEN 5
30 LOAD "TITLE.PI1",5
40 GET PALETTE (5)
50 SCREEN COPY 5 TO PHYSIC
60 WAIT KEY
```

A packed screen in a `.MBK` bank is shown with `LOAD "TITLE.MBK"` and `UNPACK 5,PHYSIC`; set its colours with a
`PALETTE $...` line. Tested programs: [screen-formats.md](screen-formats.md), [packed-screens.md](packed-screens.md),
`testdata/README.md`.

## 11. What is not finished yet
- **Not built yet:** tile / map editor (with export to a bank or `DATA` lines, and Tiled TMX import), font editor, data
  generators (sine tables and other `DATA` lines), WAV sample converter, a build-and-run script, tracker music import.
- **Double-click app** for macOS, Windows and Linux: planned, still being decided (section 2).
- **Formats:** medium and high resolution screens cannot be written (only read by `screen-to-png` from packed
  pictures); converters only make full 320x200 screens; STE colours are not used; the icon and mouse pointer sections
  of banks, music and font banks are kept as raw bytes only; the compiler's picture banks (PICLOW/PICHI) are not
  understood.
- **Projects:** no item types for music, data or maps yet (use `copy`); one bank cannot be merged from several banks;
  items cannot be removed or renamed from the panel (edit `stos-toolkit.json`); items made of several pictures can only
  be edited in the manifest.
- **Workbench:** no shared palette across tabs; only one hand-off (converter sprites to the sprite editor).
- **Sprite editor ideas:** STE palette, trim-to-content when importing.
- **Converter ideas:** several pictures as sprite frames in the window, a before/after slider, remembering the last
  folder and options.
- **Not tried by the author yet:** auto-slice in STOS/Hatari and on screen.

## 12. Troubleshooting and FAQ

**`stos-toolkit: command not found`.**
Use the full path `.venv/bin/stos-toolkit` from the Toolkit folder, or install first (section 2). Without the command,
`.venv/bin/python -m stos_toolkit <tool>` works too.

**`stos-toolkit workbench --help` tries to open a file called `--help`.**
The window tools have no `--help`; their arguments are in sections 3.2 to 3.4.

**My sprites have the wrong colours in STOS.**
STOS does not read the sprite palette from the bank. Put the `PALETTE $...` line in your program (section 10). Get it
from the converter (**Copy PALETTE line**) or from the output of `png-to-sprites`.

**The whole STOS screen turned red (or another colour) when my sprites appeared.**
Colour 0 is the screen background. Keep colour 0 black (the default **Colour 0** / `--background`), or choose the
background colour you want.

**The build says `EDITED` / the panel says `edited by hand`, and nothing is rebuilt.**
You (or another program) changed the built file after the last build. The Toolkit protects that work. To throw the
edits away, choose **Overwrite files** in the "Overwrite changed files?" question of the workbench, or run `stos-toolkit build --force`. To keep them,
leave it, or give the item another output name.

**The build says `EXISTS` / `not built by this project`.**
A file with the output name is there, but this project did not make it (or `.stos-toolkit/` was deleted). Rebuild with
**Yes** / `--force` if you want the Toolkit's version.

**"manifest problem" or "unknown key" when the project opens.**
`stos-toolkit.json` has a mistake. Typos are errors, not ignored; the message lists the valid keys. Fix the file and
press **Refresh** (F5). See [project-manifest.md](project-manifest.md).

**The output name is refused.**
Use an Atari name: up to 8 letters, a dot, up to 3 letters (`BALLS.MBK`), with the right extension for the item type.

**Auto-slice cuts one sprite in two / joins two sprites.**
Raise / lower **Gap** (`--gap`). Check the boxes on the original in the converter, or use `--preview`.

**Auto-slice finds one big sprite (the whole sheet).**
The sheet has no transparency. Turn on **Transparent colour** (`--transparent '#rrggbb'`) with the background colour.

**My sprite is wider than my picture.**
STOS sprite widths are multiples of 16 pixels; the extra pixels on the right are transparent.

**Thin lines or small text lost their colour.**
Add the colour to **Always include** (`--include`).

**The workbench opens a project I do not want at start.**
Use **Project > Close project**; then it is forgotten.

**Converted screen looks squashed or has bars.**
Change **Size** (`--fit`): `fill` (*Keep proportions, crop the edges*) crops instead of adding bars, `stretch` fills the screen and ignores the proportions.

**Can I convert to medium or high resolution?**
Not yet (section 11).

**Some tests are skipped.**
They need real STOS files from your STOS folder; set `STOS_SAMPLES` to it (section 2).
