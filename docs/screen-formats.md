# Atari ST screens (.NEO / .PI1) and the PNG converter

Low resolution only: 320x200, 16 colours. Numbers are big-endian. Checked by reading and writing back
172 real low-res screens from the author's disks with identical bytes (`tests/test_screen.py`, skipped if the files
are not there).

## Screen memory (32000 bytes)
200 rows of 160 bytes. Each row = 20 groups of 16 pixels, each group = 4 words (bit plane 0..3). Bit 15 of a word is
the leftmost pixel; colour index = plane0 + 2*plane1 + 4*plane2 + 8*plane3. Same code as in the sprite format
(`planar.py`). Rendering real files with this layout gives clean pictures.

## .NEO (NEOchrome), 32128 bytes
| Offset | Size | Meaning |
|---:|---:|---|
| 0 | 2 | flag (0) |
| 2 | 2 | resolution (0 = low) |
| 4 | 32 | 16 palette words 0x0RGB |
| 36 | 12 | file name, normally `        .   ` |
| 48 | 14 | colour animation limits, speed, steps, x offset, y offset, width, height (320x200) |
| 62 | 66 | reserved |
| 128 | 32000 | screen memory |

## .PI1 (DEGAS), 32034 bytes
2 bytes resolution (0 = low), 32 bytes palette, 32000 bytes screen memory. Some files have 32 extra bytes of colour
animation data after the pixels (32066 bytes); we keep them. A few files from other tools have extra bits set in the
resolution word (e.g. `0x8800`); we keep that word too, so files are written back unchanged.

## Not supported (reported as an error, not guessed)
- medium / high resolution (resolution word 1 or 2), 5 of the 323 files tried
- DEGAS .PC1 packed pictures (a different format). STOS packed screens (`.PAC`) are supported: see `docs/packed-screens.md`

## PNG converter
`.venv/bin/python -m stos_toolkit.png_converter picture.png screen.neo [options]` (or `.pi1`; the extension decides).

| Option | Meaning |
|---|---|
| `--fit fit\|fill\|stretch\|center` | how to reach 320x200 (default fit: keep proportions, bars filled with `--background`) |
| `--dither none\|floyd\|ordered` | none = nearest colour, floyd = error diffusion (smooth), ordered = 4x4 pattern (default floyd) |
| `--colours N` | use at most N colours (1-16) |
| `--palette auto\|FILE` | auto = best colours for this picture (median cut, snapped to ST colours); or take the palette of a .neo / .pi1 / indexed PNG |
| `--include #rrggbb,...` | colours that must be in the palette (thin white lines or text are otherwise often lost) |
| `--background #rrggbb` | colour for bars and transparent areas |
| `--preview file.png` | also save the result as a PNG to look at it |

Colours are snapped to the ST's 9 bits (3 per channel). The STE's extra palette bit is not used.

## Known limits
- Automatic palettes can lose small areas of a colour (use `--include`).
- Checked in Hatari by the author: a converted `.PI1` opens correctly in DEGAS and a converted `.NEO` in
  NEOchrome Master 2.28; both also load and display correctly in STOS (see below).
- Sprites, backgrounds and STOS packed screens are not done here (see the other documents and the manual).

## Loading a converted screen in STOS (tested by the author, STOS in Hatari)
    10 MODE 0 : CURS OFF : FLASH OFF : HIDE
    20 RESERVE AS SCREEN 5
    30 LOAD "GRADIENT.PI1",5
    40 GET PALETTE (5)
    50 SCREEN COPY 5 TO PHYSIC
    60 WAIT KEY
`GRADIENT.NEO` works the same way. A screen is held in a screen bank; `GET PALETTE` only works on a screen bank
(not on the sprite bank 1).
