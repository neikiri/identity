# Avatar frames

Each preview links to its SVG. The square examples keep their full frame inside a centered circular avatar crop. The circle examples have transparent corners.

The examples use thin frames with enough inset to leave space between the ring, the artwork, and the crop edge. See the [build guide](../README.md#frames-and-custom-colors) for inset and width settings.

| White Mask | Lavender Mask | Saturn | Moth |
| --- | --- | --- | --- |
| [<img src="mask-white-hex-101522-square-frame-00d9ff-1.4pct-inset-3pct.svg" alt="White Mask with a thin cyan frame on a dark blue-gray square" width="132">](mask-white-hex-101522-square-frame-00d9ff-1.4pct-inset-3pct.svg) | [<img src="mask-hex-c4a7ff-transparent-circle-frame-ff69b4-1.4pct-inset-3pct.svg" alt="Lavender Mask with a thin pink frame and a transparent background" width="132">](mask-hex-c4a7ff-transparent-circle-frame-ff69b4-1.4pct-inset-3pct.svg) | [<img src="saturn-square-frame-ffc776-1.25pct-inset-2.4pct.svg" alt="Saturn exclusive avatar with a thin gold frame on its original square background" width="132">](saturn-square-frame-ffc776-1.25pct-inset-2.4pct.svg) | [<img src="moth-hex-17253a-circle-frame-78f0c1-1.4pct-inset-4.5pct.svg" alt="Moth exclusive avatar with a thin mint frame and a navy circular background" width="132">](moth-hex-17253a-circle-frame-78f0c1-1.4pct-inset-4.5pct.svg) |
| 1.4% width · 3% inset | 1.4% width · 3% inset | 1.25% width · 2.4% inset | 1.4% width · 4.5% inset |

Run these commands from the repository root to reproduce the previews. To get PNGs for upload, use `--format png --size 1024` in place of `--format svg`.

```sh
python build.py --face W --background '#101522' --shape square --format svg --frame '#00D9FF' --frame-width 1.4 --frame-inset 3
python build.py --face '#C4A7FF' --background 0 --shape circle --format svg --frame '#FF69B4' --frame-width 1.4 --frame-inset 3
python build.py --exclusive cosmic/saturn --shape square --format svg --frame '#FFC776' --frame-width 1.25 --frame-inset 2.4
python build.py --exclusive instinct/moth --background '#17253A' --shape circle --format svg --frame '#78F0C1' --frame-width 1.4 --frame-inset 4.5
```
