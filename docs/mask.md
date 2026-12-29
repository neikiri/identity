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
| `K` | Black | `#000000` |

## Background colors

| Code | Name | HEX |
| --- | --- | --- |
| `1` | Obsidian | `#0B0D12` |
| `2` | Midnight | `#080E1A` |
| `0` | Transparent | Transparent |

`--face` and `--background` accept the palette codes above and custom RGB HEX colors
such as `'#ABC'` or `'#102030'`. Quote values that start with `#` in the shell.

## Formats and sizes

| Format | Extension | Sizes |
| --- | --- | --- |
| SVG | `.svg` | Scalable |
| PNG | `.png` | 1024 × 1024 px, 2048 × 2048 px |
| WebP | `.webp` | 1024 × 1024 px, 2048 × 2048 px |

## Shapes and filenames

`mask-<face>-<background>-<shape>[-frame-<paint>-<width>pct[-inset-<inset>pct]][-<size>x<size>].<fmt>`
uses lowercase palette names or `hex-rrggbb` for custom colors. Mask PNG and WebP
files include pixel dimensions.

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
- `mask-hex-aabbcc-hex-102030-square-frame-00d9ff-3pct.svg` uses custom face, background, and frame colors.

`--frame` accepts a single RGB HEX color or comma-separated colors for a diagonal gradient.
Filenames use `rrggbb` for a solid frame and `gradient-rrggbb-rrggbb` for a two-color gradient.

`--frame-inset` sets the gap from the ring's outer edge to the edge of a centered circular crop
as a percentage of the image width. The default is `2`. Use `0` to reach the crop edge.
An inset other than `2` adds a suffix such as `-inset-0.5pct` to the filename.

The [color gallery](../mask/colors/) has a transparent square SVG for each palette color.
See the [frame gallery](../frames/) for examples and build commands.
