#!/usr/bin/env python3
"""Render the approved Hifly subtitle style over an unstyled talking-head MP4."""

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


CACHED_FFMPEG = Path.home() / ".cache/hifly-avatar-video/ffmpeg"
DEFAULT_FONT = Path("/System/Library/Fonts/STHeiti Medium.ttc")
TIME = r"(\d{2,}:\d{2}:\d{2}[,.]\d{3})"
TIMING = re.compile(rf"{TIME}\s+-->\s+{TIME}")


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    text: str


def milliseconds(timestamp):
    hours, minutes, seconds, fraction = re.split(r"[:,.]", timestamp)
    hours, minutes, seconds, fraction = map(int, (hours, minutes, seconds, fraction))
    if minutes >= 60 or seconds >= 60:
        raise ValueError(f"Invalid subtitle timestamp: {timestamp}")
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + fraction


def read_cues(path):
    cues = []
    for block in re.split(r"\n[ \t]*\n", path.read_text(encoding="utf-8-sig").strip()):
        lines = block.splitlines()
        if lines and lines[0].strip().isdecimal():
            lines = lines[1:]
        timing = TIMING.fullmatch(lines[0].strip()) if lines else None
        if not timing or len(lines) < 2:
            raise ValueError(f"Invalid SRT cue in {path}: {block!r}")
        start, end = map(milliseconds, timing.groups())
        if end <= start or (cues and start < cues[-1].end):
            raise ValueError("Subtitle cues must have positive duration and may not overlap.")
        caption = "\n".join(lines[1:]).strip()
        if not caption:
            raise ValueError("Subtitle cues must contain text.")
        cues.append(Cue(start, end, caption))
    return cues


def watermark_rectangle(value):
    try:
        x, y, width, height = map(int, value.split(","))
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use x,y,width,height with integer pixels.") from error
    if min(x, y) < 1 or min(width, height) < 3:
        raise argparse.ArgumentTypeError("The patch needs positive x and y and dimensions of at least 3 pixels.")
    return x, y, width, height


def build_filters(work, cues, rectangle):
    filters = []
    if rectangle:
        x, y, width, height = rectangle
        filters.append(f"delogo=x={x}:y={y}:w={width}:h={height}")
    for number, cue in enumerate(cues, start=1):
        caption = work / f"cue-{number}.txt"
        caption.write_text(cue.text, encoding="utf-8")
        filters.append(
            f"drawtext=fontfile=caption-font:textfile={caption.name}:expansion=none:"
            "fontsize=w*0.047:fontcolor=white:borderw=2:bordercolor=black@0.9:"
            "x=(w-tw)/2:y=h-text_h-h*0.085:"
            f"enable='gte(t,{cue.start / 1000:.3f})*lt(t,{cue.end / 1000:.3f})'"
        )
    return ",".join(filters)


def render(args):
    source = args.video.resolve(strict=True)
    font = args.font.resolve(strict=True)
    output = args.output.absolute()
    if output.suffix.lower() != ".mp4":
        raise ValueError("Use an .mp4 output filename.")
    if output.exists():
        raise FileExistsError(output)

    cues = read_cues(args.subtitles)
    ffmpeg = str(args.ffmpeg.resolve(strict=True)) if args.ffmpeg else None
    if ffmpeg is None:
        ffmpeg = str(CACHED_FFMPEG) if CACHED_FFMPEG.is_file() else shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("FFmpeg with drawtext, delogo, and libx264 is required. Pass its path with --ffmpeg.")
    with tempfile.TemporaryDirectory(prefix=".hifly-render-", dir=output.parent) as directory:
        work = Path(directory)
        (work / "caption-font").symlink_to(font)
        encoded = work / "render.mp4"
        subprocess.run(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(source),
                "-map", "0:v:0", "-map", "0:a:0",
                "-vf", build_filters(work, cues, args.watermark),
                "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
                "-c:a", "copy", "-movflags", "+faststart", str(encoded),
            ],
            cwd=work,
            check=True,
        )
        os.link(encoded, output)
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Unstyled Hifly MP4.")
    parser.add_argument("subtitles", type=Path, help="UTF-8 SRT timed against the actual narration.")
    parser.add_argument("output", type=Path, help="Path to a new MP4.")
    parser.add_argument("--watermark", type=watermark_rectangle, metavar="X,Y,W,H",
                        help="Patch the confirmed on-screen mark in source pixel coordinates.")
    parser.add_argument("--ffmpeg", type=Path, help="Path to an FFmpeg binary.")
    parser.add_argument("--font", type=Path, default=DEFAULT_FONT, help="Font file for the captions.")
    args = parser.parse_args()
    try:
        render(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
