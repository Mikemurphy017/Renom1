"""Render one Motion Pack graphic to a transparent video.

Headless Chromium (driven by Playwright) loads the template page in render mode, then for every
frame seeks the paused GSAP timeline to frame / fps and takes a screenshot with a transparent
background. Nothing runs on the wall clock, so the result depends only on the inputs. The PNG
frames are piped straight into ffmpeg and written as ProRes 4444 (.mov) or VP9 with alpha (.webm).

The page may only load local files: every http(s) request is blocked, so a template can never
reach the internet while rendering.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import dataclass
from typing import Callable

from . import templates as T

# Chrome settings that make painting repeatable: software raster, one raster thread, no
# partial or deferred raster, and every compositor stage done before a frame is captured.
CHROME_ARGS = [
    "--disable-gpu",
    "--disable-gpu-compositing",
    "--disable-gpu-rasterization",
    "--num-raster-threads=1",
    "--disable-partial-raster",
    "--disable-threaded-animation",
    "--disable-checker-imaging",
    "--run-all-compositor-stages-before-draw",
    "--disable-lcd-text",
    "--force-color-profile=srgb",
    "--font-render-hinting=none",
    "--hide-scrollbars",
    "--mute-audio",
    "--no-first-run",
    "--disable-extensions",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-sync",
    "--metrics-recording-only",
    "--disable-default-apps",
    "--disable-dev-shm-usage",  # containers often have a tiny /dev/shm
]

MAX_SCALE = 2.0          # never supersample more than 2x (a 4K frame from a 1080 layout)
DEFAULT_TIME_LIMIT = 180  # seconds for one graphic, browser start to file closed


class RenderError(RuntimeError):
    pass


@dataclass
class Rendered:
    path: str
    template: str
    aspect: str
    width: int          # pixel size of the rendered video
    height: int
    fps: int
    duration: float
    frames: int
    seconds: float      # wall time spent
    layout: tuple = ()  # (W, H) of the full layout frame, in layout px
    box: tuple = ()     # (x, y, w, h) captured part of that frame, in layout px (the whole frame if not cropped)


def _ffmpeg_cmd(fmt: str, fps: int, out: str) -> list[str]:
    head = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "png", "-i", "-",
            "-vf", "format=rgba,pad=ceil(iw/2)*2:ceil(ih/2)*2:0:0:color=black@0"]
    if fmt == "webm":
        return head + ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "24",
                       "-row-mt", "1", "-deadline", "good", "-cpu-used", "4", "-auto-alt-ref", "0", out]
    # ProRes 4444 keeps a full alpha channel and edits cleanly.
    return head + ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
                   "-alpha_bits", "16", "-vendor", "apl0", out]


def render(template: str, out: str, params: dict | None = None, aspect: str | None = None,
           scale: float = 1.0, fps: int = 30, duration: float | None = None, bg: str | None = None,
           fmt: str | None = None, time_limit: float = DEFAULT_TIME_LIMIT,
           log: Callable[[str], None] | None = None) -> Rendered:
    """Render `template` to `out` (.mov ProRes 4444 by default, .webm VP9+alpha).

    params    inputs for the graphic (name, title, colours...); see README for each one.
    aspect    "9:16" | "4:5" | "1:1" | "16:9" (default: the graphic's own).
    scale     pixel multiplier on the layout size (1080-based); 2 gives a crisp 4K-ready render.
    bg        "none" (transparent) or "scene" (the preview backdrop). Default: the graphic's own
              render setting (transparent for all but #03 Title slam, which is a full-frame card).
    """
    from playwright.sync_api import sync_playwright  # imported late: only the motion pack needs it

    log = log or (lambda m: None)
    t = T.get(template)
    if aspect is not None and aspect not in T.ASPECTS:
        raise RenderError(f"unsupported aspect {aspect!r}")
    fmt = fmt or ("webm" if out.lower().endswith(".webm") else "mov")
    scale = max(0.25, min(MAX_SCALE, float(scale)))
    fps = int(fps)
    if not 1 <= fps <= 60:
        raise RenderError("fps must be 1..60")

    page_params = T.clean_params(t, params)
    if bg:
        page_params["bg"] = bg
    if aspect:
        page_params["aspect"] = aspect
    if duration:
        page_params["duration"] = float(duration)
    init = ("window.__MP_RENDER = true; window.__MP_PARAMS = " +
            json.dumps(page_params, ensure_ascii=True) + ";")
    url = "file://" + t.path + "?render=1"

    started = time.monotonic()

    def left() -> float:
        rest = time_limit - (time.monotonic() - started)
        if rest <= 0:
            raise RenderError(f"{t.id}: render took longer than {time_limit:.0f}s")
        return rest

    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    blocked: list[str] = []
    errors: list[str] = []
    ff = None
    try:
        info = _capture(sync_playwright, url, init, scale, fps, fmt, out, t, left, log, blocked, errors)
        ff = info.pop("ff")
    except BaseException:
        _discard(out)
        raise
    try:
        _, err = ff.communicate(timeout=max(5.0, left()))
    except subprocess.TimeoutExpired:
        ff.kill()
        _discard(out)
        raise RenderError(f"{t.id}: encoder timed out")
    if ff.returncode != 0:
        _discard(out)
        raise RenderError(f"{t.id}: encoder failed: {err.decode(errors='replace')[-400:]}")
    if blocked:
        log(f"motion pack: blocked {len(blocked)} outside request(s) from {t.id}: {blocked[:3]}")
    secs = time.monotonic() - started
    log(f"motion pack: {t.id} rendered in {secs:.1f}s")
    box = info["box"]
    return Rendered(out, t.id, info["a"], round(box[2] * scale), round(box[3] * scale), fps,
                    info["d"], info["frames"], secs, (info["w"], info["h"]), box)


def _discard(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _capture(sync_playwright, url, init, scale, fps, fmt, out, t, left, log, blocked, errors) -> dict:
    """Drive the page frame by frame and feed PNGs to an ffmpeg process. Returns page info + the
    still-open encoder (its stdin closed), or raises with the encoder killed."""
    ff = None
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=CHROME_ARGS)
        try:
            ctx = browser.new_context(viewport={"width": 1080, "height": 1080}, device_scale_factor=scale,
                                      reduced_motion="no-preference", java_script_enabled=True)
            page = ctx.new_page()

            def route(r):
                u = r.request.url
                if u.startswith("file://") or u.startswith("data:"):
                    return r.continue_()
                blocked.append(u)
                return r.abort()
            page.route("**/*", route)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(init)
            page.goto(url, wait_until="load", timeout=left() * 1000)
            page.wait_for_function("window.__mp && window.__mp.ready", timeout=left() * 1000)
            info = page.evaluate("""async () => { await window.__mp.ready;
                return { w: __mp.width, h: __mp.height, d: __mp.duration, a: __mp.aspect,
                         tl: window.__timelines[__mp.id].duration(), b: __mp.bounds }; }""")
            if errors:
                raise RenderError(f"{t.id}: page error: {errors[0]}")
            w, h, dur = int(info["w"]), int(info["h"]), float(info["d"])
            page.set_viewport_size({"width": w, "height": h})
            frames = max(1, round(dur * fps))
            box = _box(info.get("b"), w, h, scale)
            clip = None if box == (0, 0, w, h) else dict(zip(("x", "y", "width", "height"), box))
            log(f"motion pack: rendering {t.id} {info['a']} {round(box[2] * scale)}x{round(box[3] * scale)} "
                f"{frames} frames @ {fps}fps")

            ff = subprocess.Popen(_ffmpeg_cmd(fmt, fps, out), stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            page.evaluate("t => window.__mp.seek(t)", 0)
            page.screenshot(type="png", omit_background=True)  # warm-up paint, discarded
            for i in range(frames):
                left()
                page.evaluate("t => window.__mp.seek(t)", i / fps)
                png = page.screenshot(type="png", omit_background=True, clip=clip, timeout=left() * 1000)
                try:
                    ff.stdin.write(png)
                except BrokenPipeError:
                    break
            if errors:
                raise RenderError(f"{t.id}: page error: {errors[0]}")
        except BaseException:
            if ff is not None:
                ff.kill()
            raise
        finally:
            browser.close()
            if ff is not None:
                try:
                    ff.stdin.close()
                except Exception:  # noqa: BLE001
                    pass
    return {"ff": ff, "a": info["a"], "w": w, "h": h, "d": dur, "frames": frames, "box": box}


def _box(b, w, h, scale) -> tuple:
    """The strip to capture: the page's own bounds, clamped to the frame. The whole frame when the
    page gives none. (The encoder pads odd pixel sizes with transparent pixels.)"""
    if not isinstance(b, dict):
        return (0, 0, w, h)
    try:
        x, y = max(0, int(b["x"])), max(0, int(b["y"]))
        bw, bh = min(w - x, int(b["w"])), min(h - y, int(b["h"]))
    except (KeyError, TypeError, ValueError):
        return (0, 0, w, h)
    if bw < 16 or bh < 16:
        return (0, 0, w, h)
    return (x, y, bw, bh)
