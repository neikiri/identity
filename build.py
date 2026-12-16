#!/usr/bin/env python3
"""Build Neikiri mask and exclusive avatar exports."""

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
EXCLUSIVES = ROOT / "exclusives"
COLOR_GALLERY = ROOT / "mask" / "colors"
SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)


@dataclass(frozen=True)
class Export:
    path: Path
    variant: tuple[str, str, str]
    format: str
    size: int | None = None


def find_exclusives() -> dict[str, Path]:
    return {
        path.relative_to(EXCLUSIVES).as_posix().removesuffix("-square.svg"): path
        for path in sorted(EXCLUSIVES.rglob("*-square.svg"))
        if path.is_file()
    }


def slug(name: str) -> str:
    return "-".join(name.casefold().split())


def mask_stem(config: dict, face: str, background: str, shape: str) -> str:
    face_name = slug(config["face_colors"][face]["name"])
    background_name = slug(config["background_colors"][background]["name"])
    return f"mask-{face_name}-{background_name}-{shape}"


def plan_exports(config: dict, args: argparse.Namespace, exclusive: str | None = None) -> list[Export]:
    if exclusive is None:
        faces = args.face or config["face_colors"]
        backgrounds = args.background or config["background_colors"]
        shapes = args.shape or config["shapes"]
        formats = args.format or config["formats"]
        vector_sizes = [None]
    else:
        faces = [exclusive]
        backgrounds = args.background or ["original"]
        shapes = args.shape or ["square"]
        formats = args.format or ["svg"]
        vector_sizes = args.size or [None]

    vector_formats = [fmt for fmt in formats if config["formats"][fmt]["type"] == "vector"]
    raster_formats = [fmt for fmt in formats if config["formats"][fmt]["type"] == "raster"]
    raster_sizes = args.size or config["raster_sizes"]
    outputs = [*product(vector_sizes, vector_formats), *product(raster_sizes, raster_formats)]
    exports = []
    for variant in product(faces, backgrounds, shapes):
        face, background, shape = variant
        if exclusive is None:
            folder = Path("mask")
            stem = mask_stem(config, face, background, shape)
        else:
            avatar = Path(exclusive)
            folder = Path("exclusives", avatar.parent)
            background_suffix = ""
            if background != "original":
                background_suffix = f"-{slug(config['background_colors'][background]['name'])}"
            stem = f"{avatar.name}{background_suffix}-{shape}"
        for size, fmt in outputs:
            dimensions = "" if size is None else f"-{size}x{size}"
            path = folder / fmt / f"{stem}{dimensions}.{fmt}"
            exports.append(Export(path, variant, fmt, size))
    return exports


def circle_geometry(root: ET.Element) -> dict[str, str]:
    x, y, width, height = map(float, root.attrib["viewBox"].split())
    return {"cx": f"{x + width / 2:g}", "cy": f"{y + height / 2:g}", "r": f"{min(width, height) / 2:g}"}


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
        clip = ET.SubElement(defs, f"{{{SVG_NS}}}clipPath", {
            "id": "avatar-circle",
            "clipPathUnits": "userSpaceOnUse",
        })
        ET.SubElement(clip, f"{{{SVG_NS}}}circle", circle_geometry(root))
        group = ET.SubElement(root, f"{{{SVG_NS}}}g", {"clip-path": "url(#avatar-circle)"})
        if background_color is not None:
            root.remove(rect)
            group.append(rect)
        root.remove(face_group)
        group.append(face_group)

    ET.indent(document, space="  ")
    return document


def exclusive_svg(config: dict, source: Path, background: str, shape: str) -> ET.ElementTree:
    document = ET.parse(source)
    if background == "original" and shape == "square":
        return document

    root = document.getroot()
    bounds = dict(zip(("x", "y", "width", "height"), root.attrib["viewBox"].split()))
    plate = root.find("./*[@id='background']")
    if plate is None:
        # Older avatars leave the full-size background unlabelled.
        for candidate in root.findall(f"{{{SVG_NS}}}rect"):
            if all(candidate.get(attr, "0") == value for attr, value in bounds.items()):
                plate = candidate
                break

    if background == "original":
        color = None
        if plate is not None and plate.get("data-circle-background") != "transparent":
            color = plate.get("fill")
    else:
        color = config["background_colors"][background]["hex"]

    if color is None:
        if plate is not None:
            root.remove(plate)
    else:
        if plate is None:
            plate = ET.Element(f"{{{SVG_NS}}}rect", bounds)
            root.insert(0, plate)
        if shape == "circle":
            plate.tag = f"{{{SVG_NS}}}circle"
            plate.attrib.clear()
            plate.attrib.update(circle_geometry(root))
        plate.set("fill", color)

    ET.indent(document, space="  ")
    return document


def render_exports(
    config: dict, exports: list[Export], stage: Path, magick: str | None,
    exclusive_source: Path | None = None,
) -> None:
    variants = groupby(exports, key=lambda item: item.variant)
    raster_svg = stage / "render.svg"
    raster_png = stage / "render.png"

    for (face, background, shape), items in variants:
        if exclusive_source is None:
            document = mask_svg(config, face, background, shape)
        else:
            document = exclusive_svg(config, exclusive_source, background, shape)
        root = document.getroot()
        rendered_size = None
        for item in items:
            target = stage / item.path
            target.parent.mkdir(parents=True, exist_ok=True)
            if config["formats"][item.format]["type"] == "vector":
                if item.size is not None:
                    root.set("width", str(item.size))
                    root.set("height", str(item.size))
                document.write(target, encoding="utf-8", xml_declaration=True)
                continue

            if item.size != rendered_size:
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


def write_color_gallery(config: dict) -> Path:
    COLOR_GALLERY.mkdir(parents=True, exist_ok=True)
    images = []
    for code, color in config["face_colors"].items():
        filename = f"{mask_stem(config, code, '1', 'square')}.svg"
        document = mask_svg(config, code, "1", "square")
        image = ET.tostring(document.getroot(), encoding="utf-8", xml_declaration=True)
        (COLOR_GALLERY / filename).write_bytes(image)
        images.append((color["name"], filename))

    lines = [
        "# Mask colors",
        "",
        "Choose a color to open its square SVG on Obsidian. See the [mask reference](../../docs/mask.md) for all export options.",
        "",
    ]
    for start in range(0, len(images), 5):
        row = images[start:start + 5]
        headers = " | ".join(name for name, _ in row)
        separators = " | ".join("---" for _ in row)
        previews = " | ".join(
            f'<a href="{filename}"><img src="{filename}" alt="{name} mask" width="96"></a>'
            for name, filename in row
        )
        lines.extend([f"| {headers} |", f"| {separators} |", f"| {previews} |", ""])

    lines.extend(["Regenerate this gallery with `python build.py --write-gallery`.", ""])
    path = COLOR_GALLERY / "README.md"
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return path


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
        "`mask-<face>-<background>-<shape>[-<width>x<height>].<fmt>` uses lowercase color names,",
        "the shape, and the file extension. Mask PNG and WebP files include pixel dimensions.",
        "Use the short color codes above with `--face` and `--background`.",
        "",
        "| Shape | Suffix |",
        "| --- | --- |",
    ])
    for code, shape in config["shapes"].items():
        lines.append(f"| {shape['name']} | `-{code}` |")

    lines.extend([
        "",
        "Circle exports use a centered circular clip on a square canvas. The corners are transparent",
        "and the face keeps its position and proportions. Background `0` leaves the whole area around the face transparent.",
        "WebP exports use lossless encoding.",
        "",
        "- `mask-amber-obsidian-square.svg` is the square Amber mask on Obsidian.",
        "- `mask-amber-obsidian-circle.svg` is the circular Amber mask on Obsidian.",
        f"- `mask-amber-transparent-circle-{config['raster_sizes'][0]}x{config['raster_sizes'][0]}.webp` is a transparent Amber avatar.",
        "",
        "The [color gallery](../mask/colors/) has a square SVG on Obsidian for each face color.",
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
    parser.add_argument("--exclusive", metavar="ID", help="exclusive slug or category/slug")
    parser.add_argument("--face", choices=config["face_colors"], action="append", help="face color code, repeatable")
    parser.add_argument("--background", choices=[*config["background_colors"], "original"], action="append", help="background code, repeatable; original is exclusive-only")
    parser.add_argument("--shape", choices=config["shapes"], action="append", help="shape, repeatable")
    parser.add_argument("--format", choices=config["formats"], action="append", help="file format, repeatable")
    parser.add_argument("--size", type=int, action="append", help="square size in pixels, repeatable; exclusive sizes may be any positive integer")
    parser.add_argument("--zip", action="store_true", help="also create a ZIP of the full export and exclusive SVGs")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="list planned files without writing them")
    mode.add_argument("--write-docs", action="store_true", help="regenerate docs/mask.md from identity.json")
    mode.add_argument("--write-gallery", action="store_true", help="regenerate the SVG color gallery in mask/colors/")
    mode.add_argument("--list-exclusives", action="store_true", help="list available exclusive IDs")
    args = parser.parse_args()

    filters = ("exclusive", "face", "background", "shape", "format", "size")
    if args.zip and any(getattr(args, name) for name in filters):
        parser.error("--zip requires a full, unfiltered build")
    if args.write_docs:
        if args.zip or any(getattr(args, name) for name in filters):
            parser.error("--write-docs cannot be combined with export filters or --zip")
        print(write_reference(config))
        return
    if args.write_gallery:
        if args.zip or any(getattr(args, name) for name in filters):
            parser.error("--write-gallery cannot be combined with export filters or --zip")
        print(write_color_gallery(config))
        return
    if args.list_exclusives:
        if args.zip or any(getattr(args, name) for name in filters):
            parser.error("--list-exclusives cannot be combined with export filters or --zip")
        print("\n".join(find_exclusives()))
        return

    for name in filters[1:]:
        values = getattr(args, name)
        if values:
            setattr(args, name, list(dict.fromkeys(values)))

    exclusive_id = None
    exclusive_source = None
    if args.exclusive is not None:
        if args.face:
            parser.error("--face cannot be combined with --exclusive")
        if args.size and min(args.size) < 1:
            parser.error("exclusive sizes must be positive integers")
        avatars = find_exclusives()
        name = slug(args.exclusive)
        if name in avatars:
            exclusive_id = name
        else:
            matches = [avatar for avatar in avatars if avatar.rsplit("/", 1)[-1] == name]
            if not matches:
                parser.error(f"unknown exclusive {args.exclusive!r}; use --list-exclusives")
            if len(matches) > 1:
                parser.error(f"ambiguous exclusive {args.exclusive!r}; use one of {', '.join(matches)}")
            exclusive_id = matches[0]
        exclusive_source = avatars[exclusive_id]
    else:
        if "original" in (args.background or []):
            parser.error("background 'original' requires --exclusive")
        if args.size and any(size not in config["raster_sizes"] for size in args.size):
            sizes = ", ".join(map(str, config["raster_sizes"]))
            parser.error(f"mask sizes must be one of {sizes}")

    exports = plan_exports(config, args, exclusive_id)
    output = args.output_dir.resolve()
    archive_name = f"identity-{version}.zip"
    if args.dry_run:
        for item in exports:
            print(output / item.path)
        if args.zip:
            print(output / archive_name)
        return

    needs_magick = any(config["formats"][item.format]["type"] == "raster" for item in exports)
    magick = shutil.which("magick") if needs_magick else None
    if needs_magick and magick is None:
        parser.error("PNG and WebP export requires ImageMagick 7 with magick on PATH")

    try:
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".mask-build-", dir=output) as temporary:
            stage = Path(temporary)
            render_exports(config, exports, stage, magick, exclusive_source)
            if args.zip:
                with ZipFile(stage / archive_name, "w", ZIP_DEFLATED) as archive:
                    for item in exports:
                        archive.write(stage / item.path, item.path.as_posix())
                    for name, source in find_exclusives().items():
                        archive.write(source, f"exclusives/{name}-square.svg")
                        circle = exclusive_svg(config, source, "original", "circle")
                        archive.writestr(
                            f"exclusives/{name}-circle.svg",
                            ET.tostring(circle.getroot(), encoding="utf-8", xml_declaration=True),
                        )

            for item in exports:
                target = output / item.path
                target.parent.mkdir(parents=True, exist_ok=True)
                (stage / item.path).replace(target)
            if args.zip:
                (stage / archive_name).replace(output / archive_name)
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Export failed: {error}\n")

    if exclusive_id is None:
        print(f"Created {len(exports)} mask files in {output / 'mask'}")
    else:
        print(f"Created {len(exports)} exclusive files in {output / 'exclusives' / Path(exclusive_id).parent}")
    if args.zip:
        print(output / archive_name)


if __name__ == "__main__":
    main()
