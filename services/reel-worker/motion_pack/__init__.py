"""Motion Pack: twelve animated graphics rendered locally and laid over a finished video.

    from motion_pack import apply
    out = apply("in.mp4", [{"template": "name-tag", "start": 1.0,
                            "params": {"name": "Alex Morgan", "title": "Financial Advisor"}}],
                "out.mp4", work_dir="/tmp/job")

Nothing here calls an outside service. Graphics are HTML pages (previews/), rendered frame by
frame in headless Chromium (render.py) and composited with ffmpeg (composite.py).
"""
from __future__ import annotations

import os
from typing import Callable

from . import composite as C
from . import render as R
from . import templates as T

__all__ = ["apply", "maybe_apply", "enabled", "render_graphic", "T", "R", "C"]


def render_graphic(spec: dict, info: C.VideoInfo, work_dir: str, index: int = 0,
                   log: Callable[[str], None] | None = None) -> C.Placement:
    """Render one graphic sized for the video described by `info`."""
    t = T.get(spec["template"])
    aspect, scale = C.plan_size(info)
    out = os.path.join(work_dir, f"mp_{index:02d}_{t.id}.mov")
    dur = float(spec.get("duration") or t.duration)
    limit = max(R.DEFAULT_TIME_LIMIT, 60 + dur * 30 * 0.6)  # long graphics (a whole video's captions) get longer
    r = R.render(t.id, out, params=spec.get("params") or {}, aspect=aspect, scale=scale,
                 duration=spec.get("duration"), bg=spec.get("bg"), time_limit=limit, log=log)
    full = r.box == (0, 0) + tuple(r.layout)
    return C.Placement(path=r.path, start=float(spec.get("start", 0.0)), duration=r.duration, label=t.id,
                       layout=() if full else r.layout, box=() if full else r.box)


def apply(src: str, specs: list[dict], out: str, work_dir: str,
          log: Callable[[str], None] | None = None) -> str:
    """Render every graphic in `specs` and write `src` with them laid over it to `out`.

    Each spec: {"template": id|number, "start": seconds, "params": {...}, "duration": optional}.
    Raises on failure; callers that must never fail should catch and keep `src`.
    """
    log = log or (lambda m: None)
    os.makedirs(work_dir, exist_ok=True)
    info = C.probe(src)
    items = []
    for i, spec in enumerate(specs):
        p = render_graphic(spec, info, work_dir, i, log)
        # keep each graphic inside the video: start no later than half a second before the end
        p.start = max(0.0, min(p.start, max(0.0, info.duration - 0.5)))
        items.append(p)
    C.composite(src, items, out)
    log(f"motion pack: composited {len(items)} graphic(s) onto {os.path.basename(src)}")
    return out


# -- the worker's single hook ---------------------------------------------------------------

ON = ("1", "true", "yes", "on")


def enabled() -> bool:
    """The feature flag. Off unless MOTION_PACK_ENABLED is set to 1/true/yes/on."""
    return os.environ.get("MOTION_PACK_ENABLED", "").strip().lower() in ON


def maybe_apply(res: dict, options: dict | None, work: str, log: Callable[[str], None] | None = None) -> dict:
    """Called once by the worker after the normal edit. Returns `res` untouched unless the flag is on
    AND the job asks for graphics in options["motion_pack"]:

        {"graphics": [{"template": "name-tag", "start": 1.5, "params": {...}}, ...],
         "karaoke": true | {"highlight": "#FFD60A", ...}}

    Never fails the job: on any error it logs, records it in the metrics and keeps the normal
    edit's video.
    """
    if not enabled() or not isinstance(options, dict) or not isinstance(options.get("motion_pack"), dict):
        return res
    log = log or (lambda m: None)
    req = options["motion_pack"]
    metrics = res.setdefault("metrics", {})
    info: dict = {"requested": [], "applied": False}
    metrics["motion_pack"] = info
    try:
        import time
        from . import karaoke as K

        t0 = time.monotonic()
        src = res["output"]
        specs = [g for g in (req.get("graphics") or []) if isinstance(g, dict) and g.get("template")][:8]
        if req.get("karaoke"):
            v = C.probe(src)
            # Captions pause while another Motion Pack graphic is on screen, so the two never overlap.
            busy = []
            for g in specs:
                try:
                    a = float(g.get("start", 0.0))
                    busy.append((a, a + float(g.get("duration") or T.get(g["template"]).duration)))
                except (KeyError, TypeError, ValueError):
                    pass
            k = K.plan(src, work, v.duration, (v.width, v.height), str(options.get("captions_style", "auto")).lower(),
                       req["karaoke"] if isinstance(req["karaoke"], dict) else None, avoid=busy)
            if k:
                specs.insert(0, k)
        info["requested"] = [str(g["template"]) for g in specs]
        if not specs:
            return res
        out = os.path.splitext(src)[0] + ".mp.mp4"
        apply(src, specs, out, os.path.join(work, "motion_pack"), log)
        res["output"] = out
        info.update(applied=True, seconds=round(time.monotonic() - t0, 1))
        log(f"Motion pack: added {len(specs)} graphic(s).")
    except Exception as e:  # noqa: BLE001 - the normal edit's video always survives
        info["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        log(f"Motion pack skipped ({info['error']}).")
    return res
