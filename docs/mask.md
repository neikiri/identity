# Mask reference

Regenerate this reference from [identity.json](../identity.json) with `python build.py --write-docs`.

## Face colors

| Code | Name | HEX |
| --- | --- | --- |
| `R` | Red | `#FF3B45` |
| `O` | Orange | `#FF7A00` |
| `A` | Amber | `#FFB800` |
| `Y` | Yellow | `#FFE135` |
| `L` | Lime | `#B4F000` |
| `G` | Green | `#00D66B` |
| `T` | Turquoise | `#00D9B5` |
| `C` | Cyan | `#00D9FF` |
| `B` | Blue | `#3984FF` |
| `I` | Indigo | `#6961FF` |
| `V` | Violet | `#A855F7` |
| `M` | Magenta | `#E83DFF` |
| `P` | Pink | `#FF69B4` |
| `W` | White | `#F5F7FF` |
| `S` | Silver | `#B8C2D1` |

## Background colors

| Code | Name | HEX |
| --- | --- | --- |
| `1` | Obsidian | `#0B0D12` |
| `2` | Midnight | `#080E1A` |
| `0` | Transparent | Transparent |

## Formats and sizes

| Format | Extension | Sizes |
| --- | --- | --- |
| SVG | `.svg` | Scalable |
| PNG | `.png` | 1024 × 1024 px, 2048 × 2048 px |
| WebP | `.webp` | 1024 × 1024 px, 2048 × 2048 px |

## Shapes and filenames

`mask-<face>-<background>-<shape>[-<width>x<height>].<fmt>` uses lowercase color names,
the shape, and the file extension. Mask PNG and WebP files include pixel dimensions.
Use the short color codes above with `--face` and `--background`.

| Shape | Suffix |
| --- | --- |
| Square | `-square` |
| Circle | `-circle` |

Circle exports use a centered circular clip on a square canvas. The corners are transparent
and the face keeps its position and proportions. Background `0` leaves the whole area around the face transparent.
WebP exports use lossless encoding.

- `mask-amber-obsidian-square.svg` is the square Amber mask on Obsidian.
- `mask-amber-obsidian-circle.svg` is the circular Amber mask on Obsidian.
- `mask-amber-transparent-circle-1024x1024.webp` is a transparent Amber avatar.

The [color gallery](../mask/colors/) has a square SVG on Obsidian for each face color.
