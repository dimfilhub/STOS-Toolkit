# Converter window

`.venv/bin/stos-toolkit converter [picture.png]` (code: `src/stos_toolkit/converter_window.py`; the conversion itself is
`convert_job.py`, shared with the command line tools `png-to-screen` and `png-to-sprites`).

Open a picture with the button, File dialog, or by dropping it on the window. Everything you change is converted again
after a short pause (150 ms), so the result always matches the options.

## Layout
- **Left, tab "Screen"**: fit (fit / fill / stretch / center), dither (none / floyd / ordered), maximum colours,
  colour of the bars, palette (auto, or "From file..." to take the palette of a .MBK / .SPR / .NEO / .PI1 / indexed PNG),
  "Force colours" (e.g. `#ffffff,#000000`: colours that must be in the palette, such as thin white lines).
- **Left, tab "Sprites"**: "Cut a sheet into cells" with cell size, margin and spacing (the original is shown with the
  cell grid drawn over it), skip empty cells, **"Find sprites automatically"** (for sheets that are not on a grid:
  the sprites are found by the empty space between them; **Gap** = how many empty pixels separate two sprites,
  **Ignore specks under** = smallest sprite in visible pixels; the found sprites are boxed on the original;
  see `docs/png-to-sprites.md`; it excludes the grid: checking one unchecks the other), transparent colour (for
  pictures without alpha), trim, **Equal cells** (none / bottom / center / ...: all sprites get the size of the
  biggest, with "bottom" the feet on one line; use hotspot "bottom" with it), hotspot (topleft / center / bottom),
  dither, colours, colour 0, palette, force colours. "Edit recipe" and "Update recipe" in the workbench keep these
  settings (`auto`, `gap`, `min_pixels`, `align`) in the manifest.
  Colour 0 is the STOS screen background (black by default; right click the button for "none" = darkest colour first).
- **Middle**: the original and the result. "Zoom fit" fills the pane (screens start at fit, sprites at zoom 3).
  A screen is shown as the ST will show it; sprites are shown on colour 0, like STOS does.
- **Bottom**: what was done (sizes, colours used, or the error in red), the 16 palette colours of the result,
  **Open picture**, **Save** (screen: `.PI1` / `.NEO`; sprites: `.MBK` / `.SPR`, chosen by the file name) and
  **Copy PALETTE line**, which puts `PALETTE $000,$200,...` on the clipboard for a STOS program (STOS does not take the
  sprite palette from the bank by itself).

## Notes
- A wrong option (for example an unreadable palette file or a bad "Force colours" text) shows the message in red and
  disables Save until it is fixed; the window never shows a half-converted result.
- Checked by tests that drive the window without a screen (`tests/test_converter_window.py`) and by screenshots of both
  tabs. Not yet used by the author on the real screen.
