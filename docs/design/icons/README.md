# Steward icon: Key (A3)

The icon of all three steward plugins (steward-delegation, steward-prose-gate,
steward-orchestration), chosen 2026-11-26. A key on the Engen tile: the
steward keeps the owner's keys, and the key's bit is the Engen mark, three bars
(rose, off-white, rose) with the middle one set back.

A3 is the third proportion revision of the first Key pick. The key leans 30
degrees, with the bow at top left and the teeth on the left. The bow is larger
(380 outer diameter, was 320) and the teeth are shorter (176, was 292), and the
shaft runs a little past the bit.

The operator picked A3 on 2026-11-26 over the first upright key and the upright
revisions A1 and A2.

## Files

|File|What it is|
|-|-|
|`A3.svg`|Vector master, 1024 x 1024 viewBox, filled shapes only.|
|`A3@2048.png`|2048 x 2048 render of the same shapes.|
|`A3.png`|The 1024 x 1024 final. Each plugin ships it as `.claude-plugin/icon.png`.|
|`make.py`|The pycairo generator. `key_shapes()` turns the A3 entry of `KEY_REVISIONS` into one list of shapes, which feeds both the PNG and the SVG. The script also holds the other options and revisions of the same round.|
|`export_key.py`|Writes the three A3 files above from `make.py`. Run `python3 export_key.py` (needs pycairo).|

Each plugin's `assets/icon.png` (the Codex `composerIcon`) is `A3.png`
downscaled to 128 x 128 with ImageMagick:
`magick A3.png -resize 128x128 -define png:color-type=6 -strip icon.png`.

Run `export_key.py`, not `make.py`, to rebuild the A3 masters. `make.py` on its
own writes every option and revision of its round, contact sheets and a
`_work/` folder into this folder.

To check the SVG, render it in a browser. Headless Chromium renders `A3.svg`
at 2048 px to match `A3@2048.png`. ImageMagick's built-in SVG renderer does not
apply the group's `rotate(angle cx cy)` transform and draws the key in the
wrong place.

## Colours

From the Engen favicon, `engen-website/favicon.svg`:

|Use|Colour|
|-|-|
|Tile|`#330D15`|
|Rose bars|`#D24A5E`|
|Key and middle bar|`#F6EFEE`|

The tile corner radius is 22 of 100 units, as in the favicon, with transparent
corners.

*Last updated: 2026-11-26*
