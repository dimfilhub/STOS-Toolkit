# STOS-Toolkit

Graphic tools for making games in STOS BASIC on the Atari ST, written in Python (PySide6 + Pillow).

Works on its own, and together with [STOS Studio](https://github.com/dimfilhub/STOS-Studio), the VS Code extension
that writes, builds and runs STOS programs: STOS Studio can open the Toolkit's tools on your project.

No STOS files, TOS images or other copyrighted Atari software are included. The test files in `testdata/` were all
made by the Toolkit itself.

## Tools
- **Workbench**: all tools in one window, one tab per file, with a project panel.
- **Sprite editor**: draw sprites pixel by pixel, edit the palette and hotspots, animate, read and write STOS sprite
  banks (`.MBK`, `.SPR`), import and export PNG sheets.
- **PNG converter**: pictures to ST screens (`.NEO`, `.PI1`, packed `.PAC` / `.MBK`) or to sprite banks, with
  colour snapping to the ST palette and dithering; live preview window.
- **Screen to PNG**: look at an ST screen or packed picture as a PNG.
- **Build**: rebuild all of a project's graphics from its manifest (`stos-toolkit.json`).

Planned: tile/map editor, font editor, data generators, sample converter.

## Example project
[MYTH INVADERS](https://github.com/dimfilhub/MythInvaders) is a small game whose sprites and title screen are built by the Toolkit from PNG files,
through a `stos-toolkit.json` manifest. It comes with a step-by-step tutorial on the whole graphics pipeline.

[![MYTH INVADERS running in Hatari](https://raw.githubusercontent.com/dimfilhub/MythInvaders/main/docs/img/gameplay.png)](https://github.com/dimfilhub/MythInvaders)

## Install
Needs Python 3.10 or newer. Tested on macOS.

    git clone https://github.com/dimfilhub/STOS-Toolkit.git
    cd STOS-Toolkit
    python3 -m venv .venv
    .venv/bin/pip install -e ".[dev]"

## Use
Every tool starts from one command:

    .venv/bin/stos-toolkit list
    .venv/bin/stos-toolkit workbench
    .venv/bin/stos-toolkit sprite-editor SPRITES.MBK
    .venv/bin/stos-toolkit png-to-screen picture.png TITLE.PI1 --dither ordered
    .venv/bin/stos-toolkit png-to-sprites sheet.png SPRITES.MBK --cell 32x32

`stos-toolkit <tool> --help` shows the options of a command line tool. Everything (command line, workbench, sprite
editor, converter, projects) is explained in the **[user's manual](docs/manual.md)**.

## Documentation
- **[User's manual](docs/manual.md)**: every tool, option, menu and shortcut in one place
  (as a PDF: `python scripts/build_manual.py`, needs `pip install markdown` and Google Chrome)
- [Command line](docs/command-line.md)
- [Workbench](docs/workbench.md)
- [Projects and the manifest](docs/project-manifest.md)
- [PNG to sprites](docs/png-to-sprites.md), [converter window](docs/converter-window.md)
- File formats: [sprite banks](docs/mbk-format.md), [screens](docs/screen-formats.md),
  [packed screens](docs/packed-screens.md)

## Tests

    .venv/bin/python -m pytest

Some tests read real STOS banks from your own STOS folder (`$STOS_SAMPLES`, default `~/Retro/Atari_ST/hdd/stos/STOS`);
they are skipped when it is not there.

## License
MIT, see [LICENSE](LICENSE).

If STOS-Toolkit is useful to you, you can support its development on [Ko-fi](https://ko-fi.com/dimfil).
