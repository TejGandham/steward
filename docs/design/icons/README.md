# Steward icon: Key

The icon of all three steward plugins (steward-delegation, steward-prose-gate,
steward-orchestration), chosen 2026-11-26. A key on the Engen tile: the
steward keeps the owner's keys, and the key's bit is the Engen mark, three bars
(rose, off-white, rose) with the middle one set back.

## Files

|File|What it is|
|-|-|
|`A-key.svg`|Vector master, 1024 x 1024 viewBox. Written by `export_key.py` from the same cairo paths as the PNGs.|
|`A-key@2048.png`|2048 x 2048 render of the same drawing.|
|`A-key.png`|The 1024 x 1024 final. Each plugin ships it as `.claude-plugin/icon.png`.|
|`make.py`|The pycairo generator the icon came from. `key()` and `tile()` draw it. The script also holds the other options drawn in the same round.|
|`export_key.py`|Writes the three files above from `make.py`. Run `python3 export_key.py` (needs pycairo).|

Each plugin's `assets/icon.png` (the Codex `composerIcon`) is `A-key.png`
downscaled to 128 x 128 with ImageMagick:
`magick A-key.png -resize 128x128 -define png:color-type=6 -strip icon.png`.

Run `export_key.py`, not `make.py`, to rebuild the Key masters. `make.py` on
its own writes every option of its round, plus a `_work/` folder and a
contact sheet, into this folder.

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
