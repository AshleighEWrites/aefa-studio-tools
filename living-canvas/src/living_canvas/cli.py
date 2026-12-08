"""Command line. One command renders the videos and runs the check."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from living_canvas import __version__
from living_canvas.captions import captions_from_file, captions_from_lines
from living_canvas.errors import RenderError, ValidationError
from living_canvas.render import render_run
from living_canvas.validate import (
    clean_title,
    load_painting,
    parse_formats,
    require_audio,
    require_tool,
    resolve_audio,
    resolve_captions,
    resolve_image,
    resolve_output_dir,
)


def build_parser() -> argparse.ArgumentParser:
    """Define the command line arguments."""
    parser = argparse.ArgumentParser(
        prog="living-canvas",
        description=(
            "Build a Living Canvas video from one real painting. "
            "The painting is revealed from its own pixels. "
            "No network, and no generative AI."
        ),
    )
    parser.add_argument("--version", action="version", version=f"living-canvas {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    render = sub.add_parser(
        "render",
        help="Render 16:9 and 9:16 videos, a cover image, and a check report for each video.",
    )
    render.add_argument("--image", required=True, help="Painting photo (jpg or png). Not uploaded anywhere.")
    render.add_argument("--title", required=True, help="Painting title. Used exactly on the end card and cover.")
    render.add_argument("--captions", help="Markdown caption file with numbered sets.")
    render.add_argument("--set", dest="set_number", type=int, help="Which set to read from the caption file.")
    render.add_argument(
        "--line",
        action="append",
        dest="lines",
        help="One caption screen. Repeat for more screens. Use this or --captions, not both.",
    )
    render.add_argument("--music", help="Optional music file. If omitted, the videos are silent.")
    render.add_argument("--out", required=True, help="Folder for the mp4s, cover, and reports. Created if needed.")
    render.add_argument(
        "--formats",
        default="both",
        help="both (default), landscape, or portrait.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point. Returns the exit code."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if exc.code is not None else 2
    if args.command != "render":
        parser.print_help()
        return 2
    try:
        return _render(args)
    except ValidationError as exc:
        print(f"Cannot start: {exc}", file=sys.stderr)
        return 2
    except RenderError as exc:
        print(f"Render failed: {exc}", file=sys.stderr)
        return 3


def _render(args: argparse.Namespace) -> int:
    """Validate the inputs, render each format and run the check."""
    title = clean_title(args.title)
    if bool(args.captions) == bool(args.lines):
        raise ValidationError(
            "Pass a --captions file (and --set when the file has sets), or repeat --line. Not both."
        )
    if args.lines:
        if args.set_number is not None:
            raise ValidationError("--set is only used with a --captions file.")
        lines = captions_from_lines(args.lines)
    else:
        if args.set_number is not None and args.set_number < 1:
            raise ValidationError("--set must be 1 or higher.")
        caption_path = resolve_captions(args.captions)
        lines = captions_from_file(caption_path, args.set_number)

    image_path = resolve_image(args.image)
    rgb = load_painting(image_path)
    out_dir = resolve_output_dir(args.out)
    formats = parse_formats(args.formats)
    music = None
    if args.music:
        music = resolve_audio(args.music)
        require_audio(music)

    require_tool("ffmpeg")
    require_tool("ffprobe")
    _warn_if_inside_repo(out_dir)

    music_note = music.name if music else "none (the videos will be silent)"
    print("Living Canvas", flush=True)
    print(f"  image: {image_path}", flush=True)
    print(f"  title: {title}", flush=True)
    print(f"  captions: {len(lines)}", flush=True)
    print(f"  music: {music_note}", flush=True)
    print(f"  formats: {', '.join(formats)}", flush=True)
    return render_run(rgb, lines, title, out_dir, formats, music)


def _warn_if_inside_repo(out_dir: Path) -> None:
    """Warn if the output folder is inside this project."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "living_canvas").is_dir():
            if out_dir == parent or parent in out_dir.parents:
                print(
                    "Note: the output folder is inside the project. "
                    "Do not commit it. Paintings and videos stay out of the git repo.",
                    file=sys.stderr,
                    flush=True,
                )
            return


if __name__ == "__main__":
    raise SystemExit(main())
