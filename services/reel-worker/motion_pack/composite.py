"""Put rendered Motion Pack graphics onto a video with ffmpeg.

Each graphic is rendered at the supported aspect closest to the video's shape, scaled to fit the
frame without stretching, centred, and shown from its start time until it ends. Audio is copied
untouched. The video is re-encoded once, with the same settings as the worker's final encode.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field

from . import templates as T

ENCODE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p"]


class CompositeError(RuntimeError):
    pass


@dataclass
class VideoInfo:
    width: int        # as displayed (rotation applied)
    height: int
    duration: float
    fps: float
    has_audio: bool


@dataclass
class Placement:
    """One rendered graphic and where it goes."""
    path: str          # transparent .mov / .webm
    start: float       # seconds into the video
    duration: float    # graphic length in seconds
    label: str = ""
    extra: dict = field(default_factory=dict)
    layout: tuple = ()  # (W, H) layout frame the graphic was designed in
    box: tuple = ()     # (x, y, w, h) part of that frame the file holds; () = the whole frame


def probe(path: str) -> VideoInfo:
    p = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
                       capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise CompositeError(f"cannot read video: {p.stderr.strip()[-300:]}")
    data = json.loads(p.stdout or "{}")
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v:
        raise CompositeError("no video stream")
    w, h = int(v["width"]), int(v["height"])
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(float(sd["rotation"]))
    rot = int(float((v.get("tags") or {}).get("rotate", rot)))
    if abs(rot) % 180 == 90:
        w, h = h, w
    num, _, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").partition("/")
    try:
        fps = float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    dur = float(v.get("duration") or (data.get("format") or {}).get("duration") or 0)
    audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    return VideoInfo(w, h, dur, fps if fps > 0 else 30.0, audio)


def plan_size(info: VideoInfo) -> tuple[str, float]:
    """(aspect, scale) to render a graphic at so it is at least as sharp as the video."""
    aspect = T.nearest_aspect(info.width, info.height)
    lw, lh = T.ASPECTS[aspect]
    scale = max(info.width / lw, info.height / lh)
    return aspect, round(max(0.5, min(2.0, scale)), 3)


def filter_graph(info: VideoInfo, items: list[Placement]) -> str:
    """The ffmpeg filter_complex that lays each graphic over input 0. Graphics are inputs 1..n."""
    parts, base = [], "[0:v]"
    for i, it in enumerate(items, start=1):
        s = max(0.0, float(it.start))
        if it.layout and it.box:
            # A strip of the layout frame: scale it like the whole frame would be, put it in its place.
            lw, lh = it.layout
            bx, by, bw, bh = it.box
            f = min(info.width / lw, info.height / lh)
            ox, oy = (info.width - lw * f) / 2 + bx * f, (info.height - lh * f) / 2 + by * f
            size = f"scale=w={max(2, round(bw * f / 2) * 2)}:h={max(2, round(bh * f / 2) * 2)}:flags=lanczos"
            pos = f"x={round(ox)}:y={round(oy)}"
        else:
            size = (f"scale=w={info.width}:h={info.height}:force_original_aspect_ratio=decrease:flags=lanczos")
            pos = "x=(W-w)/2:y=(H-h)/2"
        parts.append(f"[{i}:v]{size},format=yuva444p,setpts=PTS-STARTPTS+{s:.3f}/TB[g{i}]")
        nxt = f"[v{i}]"
        parts.append(f"{base}[g{i}]overlay={pos}:eof_action=pass:repeatlast=0:format=auto"
                     f":enable='between(t,{s:.3f},{s + it.duration:.3f})'{nxt}")
        base = nxt
    parts.append(f"{base}format=yuv420p[vout]")
    return ";".join(parts)


def composite(src: str, items: list[Placement], out: str, time_limit: float = 600) -> str:
    """Write `out`: `src` with every graphic in `items` laid over it."""
    if not items:
        raise CompositeError("nothing to composite")
    info = probe(src)
    for it in items:
        if not os.path.exists(it.path):
            raise CompositeError(f"missing graphic: {it.path}")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", src]
    for it in items:
        cmd += ["-i", it.path]
    cmd += ["-filter_complex", filter_graph(info, items), "-map", "[vout]"]
    if info.has_audio:
        cmd += ["-map", "0:a:0", "-c:a", "copy"]
    cmd += ENCODE + ["-r", f"{info.fps:.6g}", "-movflags", "+faststart", out]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=time_limit)
    if p.returncode != 0 or not os.path.exists(out):
        raise CompositeError(f"ffmpeg overlay failed: {p.stderr.strip()[-500:]}")
    return out
