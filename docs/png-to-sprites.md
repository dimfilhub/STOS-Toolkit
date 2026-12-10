# PNG to sprites

`.venv/bin/python -m stos_toolkit.png_to_sprites INPUT... OUTPUT.MBK [options]` (code: `src/stos_toolkit/png_sprites.py`).
The output file type decides the header: `.MBK` gets the `Lionpoubnk` header (bank 1), `.SPR` is written without it.

## Three ways to give pictures
- **One sheet** cut into a grid: `sheet.png bank.MBK --cell 32x32 [--margin 1 --spacing 1]`. Cells with nothing visible are
  skipped (`--keep-empty` keeps them). This matches the sheets the sprite editor exports (margin 1, spacing 1).
- **One sheet with sprites anywhere** (ripped sheets, hand-placed pictures): `sheet.png bank.MBK --auto` finds the sprites by
  the empty space between them, see "Auto-slice" below.
- **One picture per sprite**: `a.png b.png c.png bank.MBK`. The last name is always the output.

## Auto-slice (`--auto`)
Ripped sprite sheets are rarely on a grid: the sprites have different sizes, and a stretched arm makes one frame twice as wide.
`--auto` cuts the sheet into rows at the empty horizontal lines and each row into sprites at the empty vertical lines
(`find_sprites` / `cut_auto` in `png_sprites.py`). The sprites come out in reading order: top to bottom, left to right.
The sheet needs transparency (alpha, or `--transparent '#ff00ff'` for a background colour).
- `--gap N` (default 4): two parts need at least N empty pixels between them to count as two sprites. A thin arm, a flying hat or a
  spark closer than that stay with their sprite. Raise it if one sprite is cut in two; lower it if two sprites are joined.
- `--min-pixels N` (default 1): ignore specks with fewer than N visible pixels (ripped sheets often have stray dots or a credit line).
- `--align WHERE` (default: none): put all sprites into cells of the same size (the biggest sprite, width up to a multiple of 16)
  with the smaller ones at `center`, `top`, `bottom` (bottom centre), `left`, `right` or a corner (`bottom-left`, ...). Without
  it every sprite keeps its own size, which is allowed in a STOS bank but makes animations jump. Combine `--align bottom` with
  `--hotspot bottom` so the feet of every frame land on the same point.
- Check the result with `--preview sheet.png`, or in the converter window / workbench (Sprites tab, "Find sprites automatically"):
  the found sprites are boxed on the original, and the result updates as you change the gap (`docs/converter-window.md`).
- Limits: a sprite with parts further apart than `--gap` is split (raise the gap). `--align` only looks at the edges of
  the pictures: a frame with an arm reaching out is placed by its whole box, so the body can shift between frames. For those,
  cut with `--auto`, then fix the hotspots in the sprite editor (or place the frames yourself and give one picture per sprite).
- Not with `--cell`, and only one sheet at a time.

Example (all sprites of a ripped sheet, feet on one line):

    .venv/bin/stos-toolkit png-to-sprites ripped.png hero.MBK --auto --min-pixels 40 --align bottom --hotspot bottom --preview check.png

In a manifest (`docs/project-manifest.md`): `"settings": {"auto": true, "min_pixels": 40, "align": "bottom", "hotspot": "bottom"}`.

## What happens
1. **Transparency:** from the PNG's alpha channel (alpha below 128 = transparent), or `--transparent '#ff00ff'`
   for pictures without alpha: that exact colour becomes transparent.
2. **`--trim`:** cut empty space around the sprites. All frames get the same cut (the box that holds the visible pixels of
   any frame), so animation frames stay lined up.
3. **Width:** STOS sprites are a multiple of 16 pixels wide; narrower frames are padded on the right with transparency.
   Largest size: 255 rows, 255 x 16 pixels.
4. **One palette for all sprites** (up to 16 ST colours, 3 bits per channel): `--palette auto` picks the best colours from
   the visible pixels of all frames; or `--palette FILE` takes the palette of a `.MBK` / `.SPR` bank, `.neo`, `.pi1` or an
   indexed PNG (to match existing graphics). `--include '#ffffff,...'` forces colours in, `--colours N` limits the number.
   With an automatic palette, colour 0 is black (`--background '#rrggbb'` to choose another, `--no-background` to turn
   it off): in STOS colour 0 is the screen background, so a dark red ball would otherwise turn the whole screen dark red.
5. **`--dither none|floyd|ordered`** (default none: small sprites usually look better without it).
6. **`--hotspot topleft|center|bottom|x,y`** sets the hotspot of every sprite (`bottom` = bottom centre, good for feet).
7. **`--preview sheet.png`** saves all sprites as one PNG (transparent background) to check them.

The command prints a `PALETTE $...` line you can paste into a STOS program (STOS does not take the palette from the bank
automatically; see `docs/mbk-format.md`).

## Checked
- Round trip with a real bank: DROID.MBK -> PNG sheet -> sprites with the same palette gives identical sprites
  (`tests/test_png_sprites.py`, skipped if the STOS folder is missing).
- Transparency, trimming, padding, hotspots, shared palette, errors: unit tests.
- STOS (author, Hatari): `testdata/BALLS.MBK` loads, the sprite shows with correct shading and highlight and no
  magenta border (transparency works), and the 4 frames animate correctly with a black background.

## Backgrounds
A STOS background is a screen: use the PNG converter (`docs/screen-formats.md`). Tile sets for maps come with the tile editor.
