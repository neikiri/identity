# Neikiri Identity

Logos and profile images for Neikiri. Current version **v1.1.1**.

<img src="sources/mask.svg" alt="White Neikiri mask on a black background" width="220">

## Logos

- **Mask** is the current logo. The [source SVG](sources/mask.svg) is white on black. The [mask reference](docs/mask.md) lists the available colors, shapes, sizes, and filename conventions.
- **Plain** and **Cyber** are earlier logos. The original assets are available in [legacy](legacy/).

<img src="legacy/plain/plain-1000x1336.png" alt="Legacy Plain logo" height="110"> <img src="legacy/cyber/cyber-circle-1024x1024.png" alt="Legacy Cyber logo" height="110">

## Exclusive avatars

Each collection keeps both shapes together. Files ending in `-square.svg` have a full background. Files ending in `-circle.svg` have transparent space around the artwork.

- **Amber Cut** is an edition with faceted eyes and a bolder smile. [Square](exclusives/random/amber-cut-square.svg) · [Circle](exclusives/random/amber-cut-circle.svg)
- The [GitHub collection](exclusives/github/) has four avatars inspired by contributions, pull requests, merges, and the Octocat.
- The [Emotions collection](exclusives/emotions/) has ten expressions, from Wink to Split Mood.

<img src="exclusives/random/amber-cut-circle.svg" alt="Amber Cut avatar" width="96"> <img src="exclusives/github/octo-cut-circle.svg" alt="Octo Cut avatar with a green outline" width="96"> <img src="exclusives/emotions/wow-circle.svg" alt="WOW avatar with wide cyan eyes" width="96">

## Downloads

Download the asset ZIP from [GitHub Releases](https://github.com/neikiri/identity/releases).

## Build locally

Use Python 3.10 or later. Raster exports also require ImageMagick 7 with `magick` available on `PATH`. On Windows, you can use `py -3` in place of `python`.

```sh
python build.py --dry-run
python build.py --zip
```

The full build writes 450 mask variants to `dist/mask/`. With `--zip`, it creates `dist/identity-v1.1.1.zip` with the generated variants under `mask/` and all 30 exclusive SVGs under `exclusives/`. Use `--output-dir` to choose another folder. A rerun replaces matching exports.

Filter the build by face color, background, shape, format, or raster size. For example, this command builds a transparent Amber avatar in PNG and WebP at 1024 × 1024 pixels.

```sh
python build.py --face A --background 0 --shape circle --size 1024 --format png --format webp
```

Edit [identity.json](identity.json) to change the palette or raster sizes, then run `python build.py --write-docs` to update the [mask reference](docs/mask.md).
