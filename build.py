#!/usr/bin/env python3
"""Build the Neikiri mask exports and regenerate the palette reference."""

import argparse
import json
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from itertools import groupby, product
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)


@dataclass(frozen=True)
class Export:
    face: str
    background: str
    shape: str
    shape_suffix: str
    format: str
    size: int | None = None

    @property
    def path(self) -> Path:
        stem = f"mask-{self.face}-{self.background}{self.shape_suffix}"
        if self.size is not None:
            stem += f"-{self.size}x{self.size}"
        return Path("mask", self.format, f"{stem}.{self.format}")


def plan_exports(config: dict, args: argparse.Namespace) -> list[Export]:
    faces = args.face or config["face_colors"]
    backgrounds = args.background or config["background_colors"]
    shapes = args.shape or config["shapes"]
    sizes = args.size or config["raster_sizes"]
    formats = args.format or config["formats"]
    vector_formats = [fmt for fmt in formats if config["formats"][fmt]["type"] == "vector"]
    raster_formats = [fmt for fmt in formats if config["formats"][fmt]["type"] == "raster"]

    exports = []
    for face, background, shape in product(faces, backgrounds, shapes):
        suffix = config["shapes"][shape]["suffix"]
        for fmt in vector_formats:
            exports.append(Export(face, background, shape, suffix, fmt))
        for size, fmt in product(sizes, raster_formats):
            exports.append(Export(face, background, shape, suffix, fmt, size))
    return exports


def mask_svg(config: dict, face: str, background: str, shape: str) -> ET.ElementTree:
    document = ET.parse(ROOT / "sources" / "mask.svg")
    root = document.getroot()
    rect = root.find(f"{{{SVG_NS}}}rect[@id='background']")
    face_group = root.find(f"{{{SVG_NS}}}g[@id='face']")
    defs = root.find(f"{{{SVG_NS}}}defs")
    if rect is None or face_group is None or defs is None:
        raise ValueError("sources/mask.svg must contain the background, face, and defs elements.")

    face_group.set("fill", config["face_colors"][face]["hex"])
    background_color = config["background_colors"][background]["hex"]
    if background_color is None:
        root.remove(rect)
    else:
        rect.set("fill", background_color)

    if shape == "circle":
        x, y, width, height = map(float, root.attrib["viewBox"].split())
        clip = ET.SubElement(defs, f"{{{SVG_NS}}}clipPath", {
            "id": "avatar-circle",
            "clipPathUnits": "userSpaceOnUse",
        })
        ET.SubElement(clip, f"{{{SVG_NS}}}circle", {
            "cx": f"{x + width / 2:g}",
            "cy": f"{y + height / 2:g}",
            "r": f"{min(width, height) / 2:g}",
        })
        group = ET.SubElement(root, f"{{{SVG_NS}}}g", {"clip-path": "url(#avatar-circle)"})
        if background_color is not None:
            root.remove(rect)
            group.append(rect)
        root.remove(face_group)
        group.append(face_group)

    ET.indent(document, space="  ")
    return document


def render_exports(config: dict, exports: list[Export], stage: Path, magick: str | None) -> None:
    variants = groupby(exports, key=lambda item: (item.face, item.background, item.shape))
    raster_svg = stage / "render.svg"
    raster_png = stage / "render.png"

    for variant, items in variants:
        document = mask_svg(config, *variant)
        rendered_size = None
        for item in items:
            target = stage / item.path
            target.parent.mkdir(parents=True, exist_ok=True)
            if item.size is None:
                document.write(target, encoding="utf-8", xml_declaration=True)
                continue

            if item.size != rendered_size:
                root = document.getroot()
                root.set("width", str(item.size))
                root.set("height", str(item.size))
                document.write(raster_svg, encoding="utf-8", xml_declaration=True)
                subprocess.run(
                    [magick, "-background", "none", str(raster_svg), "-strip", f"PNG32:{raster_png}"],
                    check=True,
                )
                rendered_size = item.size

            if item.format == "png":
                shutil.copyfile(raster_png, target)
            else:
                subprocess.run(
                    [magick, str(raster_png), "-define", "webp:lossless=true", str(target)],
                    check=True,
                )


def write_reference(config: dict) -> Path:
    lines = [
        "# Mask reference",
        "",
        "Regenerate this reference from [identity.json](../identity.json) with `python build.py --write-docs`.",
        "",
    ]
    for title, key in [("Face colors", "face_colors"), ("Background colors", "background_colors")]:
        lines.extend([f"## {title}", "", "| Code | Name | HEX |", "| --- | --- | --- |"])
        for code, color in config[key].items():
            value = f"`{color['hex']}`" if color["hex"] is not None else "Transparent"
            lines.append(f"| `{code}` | {color['name']} | {value} |")
        lines.append("")

    sizes = ", ".join(f"{size} × {size} px" for size in config["raster_sizes"])
    lines.extend(["## Formats and sizes", "", "| Format | Extension | Sizes |", "| --- | --- | --- |"])
    for extension, fmt in config["formats"].items():
        dimensions = "Scalable" if fmt["type"] == "vector" else sizes
        lines.append(f"| {fmt['name']} | `.{extension}` | {dimensions} |")

    lines.extend([
        "",
        "## Shapes and filenames",
        "",
        "`mask-<fc>-<bc>[<shape>][-<width>x<height>].<fmt>` uses the face color code,",
        "the background code, an optional shape suffix, and the file extension. Only raster files carry pixel dimensions.",
        "",
        "| Shape | Suffix |",
        "| --- | --- |",
    ])
    for shape in config["shapes"].values():
        suffix = f"`{shape['suffix']}`" if shape["suffix"] else "Default"
        lines.append(f"| {shape['name']} | {suffix} |")

    lines.extend([
        "",
        "Circle exports use a centered circular clip on a square canvas. The corners are transparent",
        "and the face keeps its position and proportions. Background `0` leaves the whole area around the face transparent.",
        "WebP exports use lossless encoding.",
        "",
        "- `mask-A-1.svg` is the square Amber mask on Obsidian.",
        "- `mask-A-1-circle.svg` is the circular Amber mask on Obsidian.",
        f"- `mask-A-0-circle-{config['raster_sizes'][0]}x{config['raster_sizes'][0]}.webp` is a transparent Amber avatar.",
        "",
    ])
    path = ROOT / "docs" / "mask.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return path


def main() -> None:
    config = json.loads((ROOT / "identity.json").read_text(encoding="utf-8"))
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=version)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist", help="export folder (default: dist/)")
    parser.add_argument("--face", choices=config["face_colors"], action="append", help="face color code, repeatable")
    parser.add_argument("--background", choices=config["background_colors"], action="append", help="background code, repeatable")
    parser.add_argument("--shape", choices=config["shapes"], action="append", help="shape, repeatable")
    parser.add_argument("--format", choices=config["formats"], action="append", help="file format, repeatable")
    parser.add_argument("--size", type=int, choices=config["raster_sizes"], action="append", help="raster size, repeatable")
    parser.add_argument("--zip", action="store_true", help="also create a ZIP of the full export and exclusive SVGs")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="list planned files without writing them")
    mode.add_argument("--write-docs", action="store_true", help="regenerate docs/mask.md from identity.json")
    args = parser.parse_args()

    filters = ("face", "background", "shape", "format", "size")
    if args.zip and any(getattr(args, name) for name in filters):
        parser.error("--zip requires a full, unfiltered build")
    if args.write_docs:
        if args.zip or any(getattr(args, name) for name in filters):
            parser.error("--write-docs cannot be combined with export filters or --zip")
        print(write_reference(config))
        return

    for name in filters:
        values = getattr(args, name)
        if values:
            setattr(args, name, list(dict.fromkeys(values)))

    exports = plan_exports(config, args)
    output = args.output_dir.resolve()
    archive_name = f"identity-{version}.zip"
    if args.dry_run:
        for item in exports:
            print(output / item.path)
        if args.zip:
            print(output / archive_name)
        return

    needs_magick = any(item.size is not None for item in exports)
    magick = shutil.which("magick") if needs_magick else None
    if needs_magick and magick is None:
        parser.error("PNG and WebP export requires ImageMagick 7 with magick on PATH")

    try:
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".mask-build-", dir=output) as temporary:
            stage = Path(temporary)
            render_exports(config, exports, stage, magick)
            if args.zip:
                with ZipFile(stage / archive_name, "w", ZIP_DEFLATED) as archive:
                    for item in exports:
                        archive.write(stage / item.path, item.path.as_posix())
                    for asset in sorted((ROOT / "exclusives").rglob("*.svg")):
                        if asset.is_file():
                            archive.write(asset, asset.relative_to(ROOT).as_posix())

            for item in exports:
                target = output / item.path
                target.parent.mkdir(parents=True, exist_ok=True)
                (stage / item.path).replace(target)
            if args.zip:
                (stage / archive_name).replace(output / archive_name)
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Export failed: {error}\n")

    print(f"Created {len(exports)} mask files in {output / 'mask'}")
    if args.zip:
        print(output / archive_name)


if __name__ == "__main__":
    main()
