# STOS packed screens (.PAC, packed pictures in banks)

`src/stos_toolkit/packed.py`. The format with the magic number `06071963` is a run-length coder by the author of STOS and
AMOS (François Lionet): the same format as the AMOS "Pac.Pic." pictures. STOS uses it for compacted screens (`.PAC`
files and packed screen banks).

## Checked against real files
Real pictures from the author's disks: all 87 readable `.PAC` files and 166 of 173 `.MBK` banks with the magic number
unpack with all streams used exactly. Re-packing each real `.PAC` with its own lump height gives the **same bytes**
(31 files identical, 56 identical except the last byte, which is unused and different in every file). The
pictures look right (the STOS Compiler dialog, game screens, button strips). Not decoded: the `.CR*` and `FONT*.MBK`
files (character sets: they only share the magic number).
Test: `tests/test_packed.py` (the real-file tests skip when the files are missing; set `STOS_PACS` to a folder of `.PAC` files).

## Header (offsets from the magic; big-endian)
| Offset | Size | Meaning |
|---:|---:|---|
| 0 | 4 | `06071963` |
| 4 | 2 | resolution: 0 low (4 planes), 1 medium (2), 2 high (1) |
| 6, 8 | 2+2 | unknown (kept as they are; non-zero in a few files, e.g. 5 and 154) |
| 10 | 2 | width in 16-pixel words |
| 12 | 2 | number of lump rows |
| 14 | 2 | unknown (kept) |
| 16 | 2 | lines per lump (height = lump rows x lines per lump) |
| 18 | 2 | unknown (0 or 2; kept) |
| 20 | 4 | offset of the RLE stream |
| 24 | 4 | offset of the POINTS stream |
| 28 | 10 | reserved (zeros; kept) |
| 38 | 32 | 16 palette words |
| 70 | | PICDATA, then the RLE stream, then the POINTS stream (the end of the file) |

## Packed screens in bank files (`.MBK`)
162 real picture banks were checked. A plain picture bank is: `Lionpoubnk`, the bank number as a long (5 for the usual
screen bank), the flag byte `0x81`, the length of the body (3 bytes), and the body = the packed picture padded with
leftover memory to a multiple of 256 bytes (the padding is meaningless: it contains pieces of old memory, we write zeros).
The length field is the padded length. Our `build_bank_file()` gives the same header, picture and total length for all 162.
(Two compiler pictures, PICLOW/PICHI, use a different layout: bank 9, a 20-byte preamble of 5 offsets before the picture; their
meaning is not known and we do not write them.)

## How the streams give the picture
A "picture byte" is 8 pixels of one bit plane.
- **RLE stream:** one bit per picture byte, most significant bit first. 1 = take the next byte of PICDATA, 0 = repeat
  the previous picture byte. (PICDATA starts with a "seed" byte; the compactor starts from an imaginary previous byte 0,
  so a first byte that is not 0 is flagged as changed.)
- **POINTS stream:** the RLE stream is itself stored compressed. It is cut into bytes; the POINTS stream has one bit per
  RLE byte (most significant bit first): 1 = take the next stored byte, 0 = same as the previous RLE byte. The first
  POINTS bit belongs to the first RLE byte (which starts from an imaginary previous byte 0). The first stored RLE byte is
  that imaginary 0.
- **Order of the picture bytes** (this is the "re-ordering" that makes vertical runs long): for each bit plane (plane 0
  first), for each lump row from top to bottom, for each byte column from left to right, the bytes of that column inside
  the lump from top to bottom.
- **Compactor details copied by `pack()`:** after the picture one imaginary all-zero RLE byte is processed (the decoder
  looks one step ahead), and the file ends with one extra byte. Lump heights found in real files: 1, 2, 4, 5, 10, 20, 25, 40;
  `pack()` tries those that divide the height and keeps the smallest result (often smaller than the original files).

## Where the knowledge came from
The AMOS "Pac.Pic." format is documented publicly (the ExoticA wiki page "AMOS Pac.Pic. format", Kyzer's xfd page about
the slave, and the header description of the `amosbank` converter). Those gave the idea (three streams, lumps) and the
bit order; the STOS header (4 bytes longer, palette inside) and all details were checked by decoding real STOS files, and
the code was written from scratch. The one thing that could not be seen from totals alone was the exact use of the first
POINTS bit: it produced pictures that were almost right until it was fixed.

## Tools
- `stos-toolkit png-to-screen picture.png out.pac` or `out.MBK` (and the converter window): picture to a packed 320x200 screen, as a plain `.PAC` file or as a STOS bank file.
- `stos-toolkit screen-to-png in.pac out.png` (also `.neo`, `.pi1`, packed `.mbk`, any size): look at a picture.
- `png_convert.palette_from_file` also takes the palette of `.pac` and packed `.mbk` files.

## Open
- Tested in STOS (author): `LOAD "GRADIENT.MBK"` + `UNPACK 5,PHYSIC` shows our packed screen correctly. `UNPACK` does not set the palette: use a `PALETTE $...` line (the converter prints it). `LOAD "x.PAC",5` is refused by STOS ("direct command" error); a bank file loads with a plain `LOAD`. With the `PALETTE` line the colours are right too: a converted screen displays correctly in STOS. Not tested: `GET PALETTE (5)` on a packed bank.
- Medium and high resolution are read and written by `packed.py`, but the converters only make 320x200 low-res screens.
- Pictures smaller than the screen (sprites sheets, buttons) can be read but not written by the converters yet.
