# STOS `.MBK` / `.SPR` format notes

Derived by hex-dumping the real sample files that come with STOS
(`.../hatari/hd/STOS/COMPILER/*.SPR|*.MBK` and `.../hd/STOS/ACBS/OVER/*.MBK`).
All numbers are **big-endian** (68000). Status of each claim:
**VERIFIED** = checked by script against several real files, **OPEN** = not yet known.

An earlier description of this layout, written from memory, was **wrong in several ways**:
there is no per-sprite "bitplanes" field, the hotspot is stored in the table,
and the palette is *not* at the end of the file.

## 1. `.MBK` container (VERIFIED on SPRDEMO, ANIMALS1/2, DROID, MUSIC, FONT1, PICLOW, PICHI)

| Offset | Size | Meaning |
|-------:|-----:|---------|
| 0x00 | 10 | ASCII `Lionpoubnk` |
| 0x0A | 2 | `0000` (always 0 so far) |
| 0x0C | 2 | bank number (1 = sprites, 3 = music, 5 = fonts/data, 9 = packed screens ...) |
| 0x0E | 2 | flags: `8100` sprites, `0100` PICLOW, `8400` FONT1 (meaning OPEN) |
| 0x10 | 2 | length of the bank data. Equals `filesize - 0x12` in SPRDEMO, MUSIC, FONT1, PICLOW; in ANIMALS1/2 and DROID it is rounded **up** to the next 256 (OPEN: is it really a long with 0x0E?) |
| 0x12 | ... | bank data |

Only one bank per file in every sample so far. Multi-bank files are untested.

## 2. Sprite bank data (bank 1) (VERIFIED structure)

Starts with magic `19 86 19 87` (in a plain `.SPR`/`.MBK` file at 0x12 inside the MBK; at 0x00 in a standalone `.SPR`).
Offsets below are relative to the magic (call it `B`).

| Offset | Size | Meaning |
|-------:|-----:|---------|
| B+0 | 4 | magic `19861987` |
| B+4 | 4 | offset of sprite section, always `0x12` (so it begins at B+0x16) |
| B+8 | 4 | offset of 2nd section (icons) = end of sprite section; relative to B+4 |
| B+12 | 4 | offset of 3rd section (mouse pointers) = end of 2nd section; relative to B+4 |
| B+16 | 2 | number of sprites |
| B+18 | 2 | number of icons |
| B+20 | 2 | number of pointers |
| B+22 | 8 x n | **sprite table**, one entry per sprite (below) |
| after table | 36 | palette chunk: ASCII `PALT` + 16 words |
| after that | ... | sprite pixel data |

Table entry (8 bytes):

| Field | Size | Meaning |
|-------|-----:|---------|
| offset | 4 | start of this sprite's data, **relative to the start of the table** (B+22) |
| width | 1 | width in 16-pixel words (so pixels = width * 16) |
| height | 1 | height in rows |
| hotspot x | 1 | |
| hotspot y | 1 | (hotspots seen: 0,0 in all sprite banks; 5,0 and 8,9 in MOUSE.SPR) |

Verified facts:
- Data size of each sprite = `width * 2 * height * 5` bytes, i.e. **5 bit planes** (1 mask plane + 4 colour planes), checked on every consecutive pair of entries in SPRDEMO, ANIMALS1, ANIMALS2, DROID.
- The first sprite's data begins directly after the `PALT` chunk (table + 36 bytes).
- The end of the last sprite equals the offset of section 2 (B+4+offset2).
- Palette = 16 words `0000 0RGB`, 3 bits per colour, ST format (e.g. `0777` white). It sits **right after the table, not at the end**.
- Icon and pointer sections (counts 3/3 in SPRDEMO and MOUSE.SPR) use the same 8-byte table entry style; not decoded yet.

**Pixel data layout (VERIFIED by rendering to PNG: ANIMALS1, DROID look right; SPRDEMO/ANIMALS2 rendered without errors):**
Each sprite is `w` words wide and `h` rows tall (`w*16` pixels).
1. First a **mask block** of `h * w` words, row by row. Bit 1 = transparent, 0 = draw the pixel.
2. Then the **colour block** of `h * w * 4` words. For each row, for each 16-pixel column, 4 words = bit planes 0..3 (the normal ST interleaved layout). Colour index = bit from plane 0 + 2*plane 1 + 4*plane 2 + 8*plane 3, looked up in the PALT palette.
Word index of colour plane `p` at row `y`, column `c`: `h*w + (y*w + c)*4 + p`.
Total = `h*w + h*w*4 = 5*h*w` words, i.e. `w*2*h*5` bytes, matching the size check above.
Other orderings (6 loop orders x 5 mask positions) were rendered and rejected.
Renderer: `scripts/render_sprites.py BANK.MBK out.png`.

## 3. Standalone `.SPR` mouse files (NOMOUSE/LOMOUSE/MIMOUSE/HIMOUSE/MOUSE)

Same container as above (magic at 0x00, no `Lionpoubnk` header). They are
sprite banks whose **pointer** section holds the mouse shape: LOMOUSE has 1
pointer, MOUSE.SPR has all 3 resolutions (3 sprites + 3 icons + 3 pointers).
NOMOUSE (22 bytes) is the empty bank (three counts of 0). The files are padded
to 256 bytes. Pointer entry format = OPEN.

## 4. Other banks seen (not yet decoded)

- `PICLOW.MBK` / `PICHI.MBK` (bank 9): contain a packed screen with magic `06071963` at 0x2E (Squasher/compactor). Palette words (`0720 0740 ...`) visible after a short header. Needs separate decoding.
- `FONT1.MBK` (bank 5): magic `06071963` right after the MBK header, followed by data.
- `MUSIC.MBK` (bank 3): three words after the header (`1349 0157 0000 0188 ...` structure OPEN).

## 5. How this was found

Python probe scripts (kept out of the repo for now) parsed the headers and checked
that table offset differences equal `w*2*h*5` for every sprite in four real banks.

## 6. Tested in STOS (Hatari), by the author

- A bank edited by the toolkit (`testdata/DROIDEDT.MBK`) and a bank created from scratch (`testdata/NEWBANK.MBK`, header written by us, length field rounded to 256) both `LOAD` and display correctly. This confirms the container header, sprite table, mask-then-colour pixel layout and the length rule are accepted by STOS.
- `GET PALETTE (1)` fails (needs a screen bank); `GET SPRITE PALETTE` gave a syntax error. Palette was set with a manual `PALETTE $...` line. Whether STOS itself uses the `PALT` chunk is still untested.
