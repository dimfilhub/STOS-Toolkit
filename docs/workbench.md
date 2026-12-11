# The workbench (all tools in one window)

`.venv/bin/stos-toolkit workbench [--project FOLDER] [file ...]` (code: `src/stos_toolkit/workbench.py`, `project_panel.py`).

One window, one tab per document. The tools also still run as windows of their own (`stos-toolkit sprite-editor`,
`stos-toolkit converter`, ...): the workbench just hosts the same tool windows as tabs.

## Using it
- **Open** (Ctrl+O, or drop files on the window) picks the tool by file type and opens a new tab; a file that is already open
  just switches to its tab.
  - `.mbk` / `.spr` sprite banks -> **Sprites** tab (the sprite editor).
  - `.png` `.jpg` `.gif` `.bmp`, ST screens `.neo` `.pi1` `.pac`, and `.mbk` files that hold a packed picture -> **Converter** tab
    (an ST screen opens as an ordinary picture, so you can re-convert it, change the palette, or pack it).
- **New sprite bank** (Ctrl+N), **New converter** (Ctrl+Shift+N), **Close tab** (Ctrl+W), **Quit** (Ctrl+Q).
- **One menu bar that follows the tab:** File always has New / Open / Close / Quit; below them the active tab adds its own items
  (Save, Save as, Import, Export...); the Sprites tab also adds its Edit menu. Tool shortcuts (B, G, S, ...) work only in the tab you see.
- **Tab titles** show the file name, with ` *` when there are unsaved changes. Closing a tab or the window asks about unsaved work.
- **Between tools:** in a Converter tab on the Sprites options, **Send to Sprite editor** opens the converted sprites as a new,
  unsaved bank in a new Sprites tab, where you can touch them up and save.

## Projects in the workbench (the Project panel and the Project menu)
A project is a folder with a `stos-toolkit.json` manifest (see `docs/project-manifest.md`): the graphics it contains, and how each
one is made. Open one with **Project > Open project...** (or **New project...**, which also creates `art/` and `assets/`), or start with
`--project FOLDER`; the last project you opened is opened again at the next start (closing a project forgets it).

**Starting the workbench on a folder** (`stos-toolkit workbench --project FOLDER [--assets-folder NAME]`, which is what STOS Studio's
"Open workbench" command does): if the folder is already a Toolkit project it opens at once. If it has no `stos-toolkit.json`, the
workbench asks **once**: "Create the Toolkit files here?". Only **Yes** writes anything: the manifest, an `art/` folder for pictures and
an assets folder for the built files (`assets/`, or the name given with `--assets-folder`, which STOS Studio takes from its own
setting). Your other files, such as `main.stos`, are not touched. **No** opens the workbench with no project. If the project has a
`.gitignore` that does not list `.stos-toolkit/` (the Toolkit's small state folder), a second question offers to add that line. Say **Yes** only if your built files are not committed either (see
[project-manifest.md](project-manifest.md)). The
menu **Project > New project...** does the same without the first question, because you chose it.

The **Project panel** on the left has:
- **Items** with a status shown as a coloured dot and coloured text (the dot stays visible on a selected row, where Qt turns the text white): `up to date` (green), `out of date` (orange), `missing` (grey), and the problems in red:
  `edited by hand`, `not built by this project`, `source missing`. Double-click an item to **edit its recipe**.
- **Build all** (Ctrl+B), **Build selected**, **Refresh** (F5). The status also refreshes after you save in any tab, when you switch tabs, and when you come back to the window, so a
  hand edit in the Sprites tab, or a picture changed in another program, shows up at once (an edit shows as `edited by hand`).
- **Files** of the project (banks, screens, pictures, the manifest); double-click opens the file in the right tab.
- A **Build log** with the same lines as `stos-toolkit build`.

**Building** only makes what is missing or out of date. If a built file was changed by hand (for example you drew in the Sprites tab
and saved), the workbench lists it and asks before overwriting it; if you say no, it is left alone.

**Edit recipe:** opens the item's source picture in a Converter tab with the settings saved in the manifest (the tab is called
"name (recipe)"). Change the options and press **Update recipe**: the manifest is updated and the item is rebuilt.
**Add to project:** in a Converter tab with a picture, **Add to project...** (also in the Project menu) asks for an item name and an
Atari output name (default `assets/BALLS.MBK`), copies the picture into `art/` if it is elsewhere, saves the current options as the
recipe, writes the manifest and builds the file. After that the tab is that item's recipe tab. A palette file used in the options must be
inside the project (the manifest only holds paths inside it). Ctrl+B and F5 work in any tab.

An ST screen (`.pi1`, `.neo`, `.pac`) can be a source too, for example to pack an old picture into a STOS bank.

## For the next tool
A page is any widget with `tab_title()`, a `title_changed` signal, `file_actions()`, `page_menus()`, `open_path(path)` and
`confirm_discard()` (the list is at the top of `workbench.py`). To add a tool: make its window embeddable the way the sprite
editor and converter are (`embedded=True`: no menu bar of its own, no New/Open shortcuts), add a `new_...` method and a file
type rule (`tool_for`) to the workbench, and one line to `TOOLS` in `cli.py` if it also runs alone.

## Checked
Offscreen tests (`tests/test_workbench.py`, `tests/test_workbench_project.py`) cover routing, tabs, menus following the tab, titles, closing with unsaved work,
the converter-to-editor hand-off and the shortcut handling; screenshots of the window were looked at. Tried by the
author on the Mac (native menu bar, shortcuts, tabs, hand-off): works fine.

## Ideas, in this order
1. One shared palette across tabs.
2. More hand-offs: open a bank's sprite sheet in the converter, "Send screen to ..." etc.
3. Remove or rename an item from the panel (today: edit `stos-toolkit.json`), and items made of several pictures.
