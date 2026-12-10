# The `stos-toolkit` command

One entry point for all tools, also for other programs such as STOS Studio. Every option of every tool is in the
[user's manual](manual.md), section 3.

    .venv/bin/stos-toolkit <tool> [arguments]
    .venv/bin/python -m stos_toolkit <tool> [arguments]      (same thing, works without the installed command)

| Tool | What it does | Example |
|---|---|---|
| `build` | build a project's graphics from its manifest (see `docs/project-manifest.md`) | `stos-toolkit build MyGame` |
| `workbench` | all tools in one window, one tab per file (see `docs/workbench.md`) | `stos-toolkit workbench [--project FOLDER [--assets-folder NAME]] [file ...]` |
| `sprite-editor` | sprite editor (a window) | `stos-toolkit sprite-editor [bank.MBK]` |
| `converter` | both converters in one window with live preview | `stos-toolkit converter [picture.png]` |
| `screen-to-png` | look at an ST screen or packed picture as a PNG | `stos-toolkit screen-to-png in.pac out.png` |
| `png-to-screen` | picture to ST screen `.neo` / `.pi1` / packed `.pac` | `stos-toolkit png-to-screen in.png out.pi1 --dither ordered` |
| `bank-info` | a sprite bank as JSON: sizes, hot spots, palette, optional PNG per sprite | `stos-toolkit bank-info BALLS.MBK --preview /tmp/balls` |
| `png-to-sprites` | pictures to a sprite bank `.MBK` | `stos-toolkit png-to-sprites sheet.png out.MBK --cell 32x32` |

- `stos-toolkit list` shows the tools; `stos-toolkit list --json` prints them for programs:
  `[{"name": "sprite-editor", "description": "...", "opens": [".mbk", ".spr"], "gui": true}, ...]`.
  `opens` are the file types a tool can open from the command line (STOS Studio can use this for "Open with" entries);
  `gui` says whether it opens a window (the other tools just run and exit).
- `stos-toolkit <tool> --help` shows the options of a tool. `stos-toolkit --version` shows the version.
- Exit codes: 0 = ok, 1 = the tool failed (message on stderr), 2 = wrong usage. For a GUI tool the code is the one
  the window returns when it is closed.
- Tools are imported only when used: `list` and the converters do not load the GUI library.
- The old module commands still work: `python -m stos_toolkit.sprite_editor`, `.png_converter`, `.png_to_sprites`.

## Adding a tool
Write a module with `main(args)` that returns an exit code (a GUI tool takes a full `argv`, program name first, like the
sprite editor), and add one line to `TOOLS` in `src/stos_toolkit/cli.py`. `tests/test_cli.py` checks that every entry
imports and has a `main`.
