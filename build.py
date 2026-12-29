#!/usr/bin/env python3
"""Build Neikiri mask and exclusive avatar exports."""

import argparse
import json
import re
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
EXCLUSIVE_SOURCE_SUFFIX = "-transparent.svg"
COLOR_GALLERY = ROOT / "mask" / "colors"
SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
DEFAULT_FRAME_INSET = 2.0
DEFAULT_FRAME_WIDTH = 3.0
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)


@dataclass(frozen=True)
class Export:
    path: Path
    variant: tuple[str, str, str]
    format: str
    size: int | None = None


@dataclass(frozen=True)
class Frame:
    colors: tuple[str, ...]
    width: float
    inset: float = DEFAULT_FRAME_INSET

    @property
    def suffix(self) -> str:
        width = str(self.width).removesuffix(".0")
        paint = "-".join(color[1:].lower() for color in self.colors)
        if len(self.colors) > 1:
            paint = f"gradient-{paint}"
        suffix = f"-frame-{paint}-{width}pct"
        if self.inset != DEFAULT_FRAME_INSET:
            inset = str(self.inset).removesuffix(".0")
            suffix += f"-inset-{inset}pct"
        return suffix


def find_exclusives() -> dict[str, Path]:
    return {
        path.relative_to(EXCLUSIVES).as_posix().removesuffix(EXCLUSIVE_SOURCE_SUFFIX): path
        for path in sorted(EXCLUSIVES.rglob(f"*{EXCLUSIVE_SOURCE_SUFFIX}"))
        if path.is_file()
    }


def slug(name: str) -> str:
    return "-".join(name.casefold().split())


def parse_hex_color(value: str) -> str:
    digits = value.removeprefix("#")
    if not re.fullmatch(r"(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", digits):
        raise argparse.ArgumentTypeError(f"expected an RGB HEX color (#RGB or #RRGGBB), got {value!r}")
    if len(digits) == 3:
        digits = "".join(digit * 2 for digit in digits)
    return f"#{digits.upper()}"


def parse_frame_colors(value: str) -> tuple[str, ...]:
    return tuple(parse_hex_color(color.strip()) for color in value.split(","))


def parse_palette_color(value: str, codes: dict, *, allow_original: bool = False) -> str:
    if value in codes or (allow_original and value == "original"):
        return value
    try:
        return parse_hex_color(value)
    except argparse.ArgumentTypeError:
        choices = [*codes, "original"] if allow_original else list(codes)
        raise argparse.ArgumentTypeError(
            f"expected one of {', '.join(choices)} or an RGB HEX color (#RGB or #RRGGBB), got {value!r}"
        ) from None


def palette_color(colors: dict, value: str) -> dict:
    if value.startswith("#"):
        return {"name": f"hex-{value[1:].lower()}", "hex": value}
    return colors[value]


def parse_frame_width(value: str) -> float:
    error = "frame width must be a percentage greater than 0 and less than 50"
    try:
        width = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(error) from None
    if not 0 < width < 50:
        raise argparse.ArgumentTypeError(error)
    return width


def mask_stem(config: dict, face: str, background: str, shape: str) -> str:
    face_name = slug(palette_color(config["face_colors"], face)["name"])
    background_name = slug(palette_color(config["background_colors"], background)["name"])
    return f"mask-{face_name}-{background_name}-{shape}"


def plan_exports(
    config: dict, args: argparse.Namespace, exclusive: str | None = None, frame: Frame | None = None,
    *, full_build: bool = False,
) -> list[Export]:
    if exclusive is None:
        faces = args.face or config["face_colors"]
        backgrounds = args.background or (config["background_colors"] if full_build else ["0"])
        shapes = args.shape or config["shapes"]
        formats = args.format or config["formats"]
        vector_sizes = [None]
    else:
        faces = [exclusive]
        backgrounds = args.background or ["0"]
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
            if background == "0" and shape == "square":
                stem = f"{avatar.name}-transparent"
            else:
                background_suffix = ""
                if args.background and background != "original":
                    background_name = palette_color(config["background_colors"], background)["name"]
                    background_suffix = f"-{slug(background_name)}"
                stem = f"{avatar.name}{background_suffix}-{shape}"
        if frame is not None:
            stem += frame.suffix
        for size, fmt in outputs:
            dimensions = "" if size is None else f"-{size}x{size}"
            path = folder / fmt / f"{stem}{dimensions}.{fmt}"
            exports.append(Export(path, variant, fmt, size))
    return exports


def circle_geometry(root: ET.Element) -> dict[str, str]:
    x, y, width, height = map(float, root.attrib["viewBox"].split())
    return {"cx": f"{x + width / 2:g}", "cy": f"{y + height / 2:g}", "r": f"{min(width, height) / 2:g}"}


def view_box_bounds(root: ET.Element) -> dict[str, str]:
    return dict(zip(("x", "y", "width", "height"), root.attrib["viewBox"].split()))


def background_plate(root: ET.Element) -> ET.Element | None:
    plate = root.find("./*[@id='background']")
    if plate is not None:
        return plate

    # Older exclusive sources leave the full-size rectangle unlabelled.
    bounds = view_box_bounds(root)
    return next(
        (rect for rect in root.findall(f"{{{SVG_NS}}}rect")
         if all(rect.get(attr, "0") == value for attr, value in bounds.items())),
        None,
    )


def set_background(root: ET.Element, plate: ET.Element | None, color: str | None, shape: str) -> None:
    if plate is not None:
        root.remove(plate)
    if color is not None:
        name, bounds = ("circle", circle_geometry(root)) if shape == "circle" else ("rect", view_box_bounds(root))
        root.insert(0, ET.Element(f"{{{SVG_NS}}}{name}", {**bounds, "fill": color}))


def frame_stroke(root: ET.Element, colors: tuple[str, ...]) -> str:
    if len(colors) == 1:
        return colors[0]

    ids = {element.get("id") for element in root.iter()}
    gradient_id = "export-frame-gradient"
    while gradient_id in ids:
        gradient_id += "-new"

    defs = root.find(f"{{{SVG_NS}}}defs")
    if defs is None:
        defs = ET.SubElement(root, f"{{{SVG_NS}}}defs")
    gradient = ET.SubElement(defs, f"{{{SVG_NS}}}linearGradient", {
        "id": gradient_id, "x1": "0%", "y1": "0%", "x2": "100%", "y2": "100%",
    })
    for index, color in enumerate(colors):
        offset = 100 * index / (len(colors) - 1)
        ET.SubElement(gradient, f"{{{SVG_NS}}}stop", {"offset": f"{offset:.15g}%", "stop-color": color})
    return f"url(#{gradient_id})"


def add_frame(root: ET.Element, frame: Frame) -> None:
    bounds = circle_geometry(root)
    avatar_radius = float(bounds["r"])
    diameter = 2 * avatar_radius
    stroke_width = diameter * (frame.width / 100)
    outer_radius = avatar_radius - diameter * (frame.inset / 100)
    source_frame = root.find(f"{{{SVG_NS}}}circle[@id='avatar-frame']")
    if source_frame is not None:
        root.remove(source_frame)
    # SVG centers the stroke on its path. Keep the outer edge at the same inset for every width.
    ET.SubElement(root, f"{{{SVG_NS}}}circle", {
        "cx": bounds["cx"],
        "cy": bounds["cy"],
        "r": f"{outer_radius - stroke_width / 2:.15g}",
        "fill": "none",
        "stroke": frame_stroke(root, frame.colors),
        "stroke-width": f"{stroke_width:.15g}",
    })


def mask_svg(config: dict, face: str, background: str, shape: str) -> ET.ElementTree:
    document = ET.parse(ROOT / "sources" / "mask.svg")
    root = document.getroot()
    face_group = root.find(f"{{{SVG_NS}}}g[@id='face']")
    defs = root.find(f"{{{SVG_NS}}}defs")
    if face_group is None or defs is None:
        raise ValueError("sources/mask.svg must contain the face and defs elements.")

    face_group.set("fill", palette_color(config["face_colors"], face)["hex"])
    background_color = palette_color(config["background_colors"], background)["hex"]
    set_background(root, background_plate(root), background_color, shape)
    outline = face_group.find("./*[@id='face-outline']")
    if background_color is not None and outline is not None:
        face_group.remove(outline)

    if shape == "circle":
        clip = ET.SubElement(defs, f"{{{SVG_NS}}}clipPath", {
            "id": "avatar-circle",
            "clipPathUnits": "userSpaceOnUse",
        })
        ET.SubElement(clip, f"{{{SVG_NS}}}circle", circle_geometry(root))
        group = ET.SubElement(root, f"{{{SVG_NS}}}g", {"clip-path": "url(#avatar-circle)"})
        root.remove(face_group)
        group.append(face_group)

    ET.indent(document, space="  ")
    return document


def exclusive_svg(config: dict, source: Path, background: str, shape: str) -> ET.ElementTree:
    document = ET.parse(source)
    root = document.getroot()
    plate = background_plate(root)
    if background == "original":
        if plate is not None and shape == "square":
            return document
        circle_background = root.get("data-circle-background")
        color = root.get("data-original-background")
        if plate is not None:
            circle_background = plate.get("data-circle-background", circle_background)
            color = plate.get("fill")
        if shape == "circle" and circle_background == "transparent":
            color = None
    else:
        color = palette_color(config["background_colors"], background)["hex"]

    set_background(root, plate, color, shape)
    ET.indent(document, space="  ")
    return document


def render_exports(
    config: dict, exports: list[Export], stage: Path, magick: str | None,
    exclusive_source: Path | None = None, frame: Frame | None = None,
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
        if frame is not None:
            add_frame(root, frame)
            ET.indent(document, space="  ")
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
        filename = f"{mask_stem(config, code, '0', 'square')}.svg"
        document = mask_svg(config, code, "0", "square")
        image = ET.tostring(document.getroot(), encoding="utf-8", xml_declaration=True)
        (COLOR_GALLERY / filename).write_bytes(image)
        images.append((color["name"], filename))

    lines = [
        "# Mask colors",
        "",
        "Choose a color to open its transparent square SVG. See the [mask reference](../../docs/mask.md) for all export options.",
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

    lines.extend([
        "`--face` and `--background` accept the palette codes above and custom RGB HEX colors",
        "such as `'#ABC'` or `'#102030'`. Quote values that start with `#` in the shell.",
        "",
    ])

    sizes = ", ".join(f"{size} × {size} px" for size in config["raster_sizes"])
    lines.extend(["## Formats and sizes", "", "| Format | Extension | Sizes |", "| --- | --- | --- |"])
    for extension, fmt in config["formats"].items():
        dimensions = "Scalable" if fmt["type"] == "vector" else sizes
        lines.append(f"| {fmt['name']} | `.{extension}` | {dimensions} |")

    lines.extend([
        "",
        "## Shapes and filenames",
        "",
        "`mask-<face>-<background>-<shape>[-frame-<paint>-<width>pct[-inset-<inset>pct]][-<size>x<size>].<fmt>`",
        "uses lowercase palette names or `hex-rrggbb` for custom colors. Mask PNG and WebP",
        "files include pixel dimensions.",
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
        "- `mask-hex-aabbcc-hex-102030-square-frame-00d9ff-3pct.svg` uses custom face, background, and frame colors.",
        "",
        "`--frame` accepts a single RGB HEX color or comma-separated colors for a diagonal gradient.",
        "Filenames use `rrggbb` for a solid frame and `gradient-rrggbb-rrggbb` for a two-color gradient.",
        "",
        "`--frame-inset` sets the gap from the ring's outer edge to the edge of a centered circular crop",
        "as a percentage of the image width. The default is `2`. Use `0` to reach the crop edge.",
        "An inset other than `2` adds a suffix such as `-inset-0.5pct` to the filename.",
        "",
        "The [color gallery](../mask/colors/) has a transparent square SVG for each palette color.",
        "See the [frame gallery](../frames/) for examples and build commands.",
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
    parser.add_argument(
        "--face", metavar="CODE|HEX", action="append",
        type=lambda value: parse_palette_color(value, config["face_colors"]),
        help="Mask face palette code or RGB HEX color, repeatable",
    )
    parser.add_argument(
        "--background", metavar="CODE|HEX|original", action="append",
        type=lambda value: parse_palette_color(value, config["background_colors"], allow_original=True),
        help="background palette code or RGB HEX color, repeatable (filtered exports default to transparent); original is exclusive-only",
    )
    parser.add_argument("--shape", choices=config["shapes"], action="append", help="shape, repeatable")
    parser.add_argument("--format", choices=config["formats"], action="append", help="file format, repeatable")
    parser.add_argument("--size", type=int, action="append", help="square size in pixels, repeatable; exclusive sizes may be any positive integer")
    parser.add_argument(
        "--frame", type=parse_frame_colors, metavar="HEX[,HEX...]",
        help="circular frame in one RGB HEX color or a diagonal gradient of comma-separated colors",
    )
    parser.add_argument(
        "--frame-width", type=parse_frame_width, metavar="PERCENT",
        help=f"frame thickness as a percentage of the avatar width (default: {DEFAULT_FRAME_WIDTH:g})",
    )
    parser.add_argument(
        "--frame-inset", type=float, metavar="PERCENT",
        help=f"gap from the frame's outer edge to the circular crop, as a percentage of the avatar width (default: {DEFAULT_FRAME_INSET:g})",
    )
    parser.add_argument("--zip", action="store_true", help="also create a ZIP of the full export and exclusive SVGs")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="list planned files without writing them")
    mode.add_argument("--write-docs", action="store_true", help="regenerate docs/mask.md from identity.json")
    mode.add_argument("--write-gallery", action="store_true", help="regenerate the SVG color gallery in mask/colors/")
    mode.add_argument("--list-exclusives", action="store_true", help="list available exclusive IDs")
    args = parser.parse_args()

    filters = ("exclusive", "face", "background", "shape", "format", "size")
    frame_filters = ("frame_width", "frame_inset")
    has_filters = any(getattr(args, name) is not None for name in (*filters, "frame", *frame_filters))
    frame = None
    if args.frame is None:
        for name in frame_filters:
            if getattr(args, name) is not None:
                parser.error(f"--{name.replace('_', '-')} requires --frame")
    else:
        width = args.frame_width or DEFAULT_FRAME_WIDTH
        inset = DEFAULT_FRAME_INSET if args.frame_inset is None else args.frame_inset
        if not 0 <= inset < 50:
            parser.error("--frame-inset must be a percentage of at least 0 and less than 50")
        if width + inset >= 50:
            parser.error("--frame-width and --frame-inset must add up to less than 50 percent")
        frame = Frame(args.frame, width, max(0.0, inset))
    if args.zip and has_filters:
        parser.error("--zip requires a full, unfiltered build")
    if args.write_docs:
        if args.zip or has_filters:
            parser.error("--write-docs cannot be combined with export filters or --zip")
        print(write_reference(config))
        return
    if args.write_gallery:
        if args.zip or has_filters:
            parser.error("--write-gallery cannot be combined with export filters or --zip")
        print(write_color_gallery(config))
        return
    if args.list_exclusives:
        if args.zip or has_filters:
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

    exports = plan_exports(config, args, exclusive_id, frame, full_build=not has_filters)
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
            render_exports(config, exports, stage, magick, exclusive_source, frame)
            if args.zip:
                with ZipFile(stage / archive_name, "w", ZIP_DEFLATED) as archive:
                    for item in exports:
                        archive.write(stage / item.path, item.path.as_posix())
                    for name, source in find_exclusives().items():
                        archive.write(source, f"exclusives/{name}{EXCLUSIVE_SOURCE_SUFFIX}")
                        circle = exclusive_svg(config, source, "0", "circle")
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
