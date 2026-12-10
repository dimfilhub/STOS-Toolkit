# Hatari test for saved sprite banks

Two banks written by the toolkit (not by STOS). `DROIDEDT.MBK` is made from a real STOS bank, so it is not in git: create it yourself by opening a real bank (e.g. DROID.MBK), editing it and saving.

| File | What it is | What you should see |
|------|-----------|---------------------|
| `DROIDEDT.MBK` | Real DROID bank (16 sprites, 48x56) edited: red 6x6 square top-left of sprite 1, new hotspot on sprite 1 | Droid walks as normal; sprite 1 has a red square in its top-left corner |
| `NEWBANK.MBK` | New bank made from scratch: 3 sprites 16x16 (framed discs, colours red / green / blue), default palette | Three frames, each with white frame + coloured disc, hotspot in the centre |

Copy both into the Hatari drive folder (e.g. `hatari/hd/`) and run in STOS (low-res):

    10 MODE 0 : CURS OFF : FLASH OFF : HIDE
    20 LOAD "NEWBANK.MBK"
    30 PALETTE $000,$777,$700,$070,$007,$770,$707,$077,$555,$333,$733,$373,$337,$773,$737,$377

(`GET PALETTE (1)` and `GET SPRITE PALETTE` both failed in STOS. For the DROID banks use
`PALETTE $000,$222,$333,$444,$555,$666,$777,$247,$142,$151,$114,$650,$402,$513,$770,$624`.)
    40 FOR I=1 TO 3
    50 SPRITE 1,160,100,I
    60 WAIT 20
    70 NEXT I
    80 GOTO 40

For the droid change line 20 to `DROIDEDT.MBK` and the loop to `FOR I=1 TO 16`.
(STOS commands are from memory: if one is rejected, tell me the error message.)

Report back for each file: loads without error? picture correct? colours correct?
hotspot where expected (the sprite is centred on the point 160,100)?
Also try `LOAD` of the original `DROID.MBK` to make sure the test setup itself works.

## Screens: `GRADIENT.PI1` and `GRADIENT.NEO`
Made by the PNG converter from a generated rainbow gradient with a white frame and two diagonals (nothing from
real STOS files): `python -m stos_toolkit.png_converter picture.png GRADIENT.PI1 --dither ordered --include '#ffffff'`.
Both were checked by the owner (PI1 in DEGAS, NEO in NEOchrome Master 2.28): they display correctly. To check again, open them and look for: rainbow gradient fading to dark, thin white frame and
diagonals, no scrambled rows or wrong colours. Also tested in STOS: see the program at the end of `docs/screen-formats.md`.

## Sprites from PNG: `balls_sheet.png` and `BALLS.MBK`
`balls_sheet.png` is a generated sheet (a ball squashing as it bounces, 4 frames of 32x32, magenta background; nothing
from real STOS files). `BALLS.MBK` was made with:

    python -m stos_toolkit.png_to_sprites balls_sheet.png BALLS.MBK --cell 32x32 --margin 1 --spacing 1 \
        --transparent '#ff00ff' --hotspot bottom --include '#ffffff' --dither ordered

Try it in STOS (commands as in the earlier sprite test; the palette line is printed by the tool):

    10 MODE 0 : CURS OFF : FLASH OFF : HIDE
    20 LOAD "BALLS.MBK"
    30 PALETTE $000,$200,$300,$400,$411,$511,$611,$622,$777,$000,$000,$000,$000,$000,$000,$000
    40 FOR I=1 TO 4 : SPRITE 1,160,150,I : WAIT 8 : NEXT I
    50 GOTO 40

You should see a shaded red ball with a white highlight that squashes and stretches as it bounces, its bottom staying on
the same line (the hotspot is the bottom centre), on a black background (colour 0 is black by default; use
`--background` to choose another), with no border or magenta around it.

First try (owner): ball with shading and white highlight displayed correctly, no magenta border; the background was
dark red because colour 0 was the darkest ball colour. Fixed: colour 0 is now black (`--background`, default black).
Second try (owner): animates correctly.

## Packed screens: `GRADIENT.MBK` and `GRADIENT.PAC`
The same gradient picture as `GRADIENT.PI1`, packed in the STOS format (11.9 KB instead of 32 KB), made with
`stos-toolkit png-to-screen picture.png GRADIENT.MBK --dither ordered --include '#ffffff'` (use `.PAC` for a plain packed file).
Our own reader gives back exactly the same pixels and palette as `GRADIENT.PI1`. `GRADIENT.MBK` is a STOS bank file
(bank 5, like the real picture banks on your disks), `GRADIENT.PAC` the bare packed picture.

**First try (owner):** `LOAD "GRADIENT.PAC",5` is refused by STOS ("direct command" error): STOS does not accept `.PAC`
with `LOAD`. Use the bank file, which STOS loads with a plain `LOAD`:

    10 MODE 0 : CURS OFF : FLASH OFF : HIDE
    20 LOAD "GRADIENT.MBK"
    30 UNPACK 5,PHYSIC
    40 PALETTE $103,$203,$114,$402,$123,$033,$413,$513,$231,$613,$530,$153,$163,$361,$663,$777
    50 WAIT KEY

**Second try (owner):** `LOAD "GRADIENT.MBK"` and `UNPACK 5,PHYSIC` work: the picture appeared with the right shape,
dither pattern, frame and diagonals. The colours were STOS's default ones, because `UNPACK` only draws the pixels and does
not apply the palette stored in the picture. Line 40 sets it by hand (the converter now prints this `PALETTE` line for
screens too). Whether `GET PALETTE (5)` can read the palette of a packed bank is untested.

**Third try (owner):** with the `PALETTE` line the colours are right as well: the whole packed screen displays
correctly in STOS. (The dark violet screen background is colour 0 of this picture's palette, `$103`.)

(The commands for packed screens are from memory: tell me the exact error if one fails. Alternatives to try: line 30 as
`UNPACK 5 TO PHYSIC` or `SCREEN COPY 5 TO PHYSIC`, with `GET PALETTE (5)` before it if the colours are wrong.)
To learn which form works on your STOS, first try the same lines with a real picture bank from your disks (for example a
`POST1.MBK`-style bank 5 file), then with ours. For the bare `.PAC` file the data would have to be loaded into a reserved
bank with `BLOAD` (`RESERVE AS DATA 5,12000 : BLOAD "GRADIENT.PAC",5`), which is untested.
