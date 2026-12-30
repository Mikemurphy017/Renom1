"""
The motion-graphics engine for Renom's AI edit (vendor/motion-graphics).

Claude reads the transcript and the take's analysis, writes an edit spec in the
motion-graphics format (beats, zooms, captions, data-accurate graphics), the
engine checks it, Claude fixes what the check flags, and mograph.py renders it.

This runs with no human review, so the spec is cleaned before it is used:
no outside media (images, logos, screenshots, other videos), no handles or
brand names, only figures the advisor actually says, and the source aspect.
Anything that still fails raises EngineError, and the pipeline falls back to
the reel-effects engine.
"""
from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
import time

MG_DIR = os.environ.get("MOGRAPH_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "motion-graphics"))
MG_SCRIPTS = os.path.join(MG_DIR, "scripts")
MODEL = os.environ.get("REEL_PLANNER_MODEL", "claude-opus-5-5")
WRITE_LIMIT_SEC = float(os.environ.get("WRITE_LIMIT_SEC", "900"))  # each spec reply from Claude

STYLES = ("executive_minimalist", "financial_intelligence", "cinematic_editorial", "high_retention_social", "contextual_editorial", "sage_proof", "grid_stack")
# grid_stack shrinks the speaker into a card on a flat board: kept for explicit use, never picked by the rotation
ROTATION = tuple(s for s in STYLES if s != "grid_stack")
STYLE_REFS = {"contextual_editorial": "style-contextual-editorial.md", "sage_proof": "style-social-reels.md", "grid_stack": "style-social-reels.md"}

# Components that need the creator's own media, handles or third-party marks.
NO_MEDIA = {"image", "screenshot", "collage", "mosaic", "inset_video", "polaroids", "logos", "proof_frame", "follow_card"}
CAPTION_MAP = {"shadow": "highlight", "bold": "box", "pill": "box", "clean": "plain", "grey": "plain"}
# Each look's own caption design. Captions keep one identity from video to video: the app option picks a
# treatment within it (standard / minimal / social box), never a look's typography the option would break.
NATIVE_CAPTIONS = {"cinematic_editorial": "plain", "contextual_editorial": "strip", "grid_stack": "stack"}
OWN_CAPTIONS = {"strip", "stack"}   # the editorial bar and the board captions are part of their look: kept for every option


def caption_spec(style: str, captions_style: str, keywords: list | None = None):
    """The captions block for a spec. Claude never sets caption size, position, colour or font: those are
    fixed so every video's captions look the same. False only when the advisor turned captions off."""
    if captions_style == "none":
        return False
    native = NATIVE_CAPTIONS.get(style, "highlight")
    if native in OWN_CAPTIONS or captions_style in ("auto", "shadow"):
        cap = native
    else:
        cap = CAPTION_MAP.get(captions_style, native)
    out = {"style": cap}
    kw = [str(k)[:40] for k in (keywords or []) if str(k).strip()][:20]
    if kw:
        out["keywords"] = kw
    return out
TOP_KEYS = {"style", "brand", "tighten_pauses", "cuts", "zooms", "captions", "transitions", "disclosures", "scenes", "canvas"}
SCENE_KEYS = {"scene_id", "start", "end", "layout", "component", "params", "purpose", "accuracy_notes", "zoom", "position", "speaker_side", "transition", "behind_subject", "hypothetical", "surface", "footage", "caption_behavior"}
FOOTAGE_KEYS = {"bw", "blur", "darken", "invert"}  # looks on the speaker footage, never other media
MEDIA_PATH = re.compile(r"\.(png|jpe?g|gif|webp|svg|mp4|mov|m4v|webm|mp3|wav|m4a|ttf|otf)$|^(https?:|/|\.\./)", re.I)

RENOM_RULES = """
## Renom back end: rules that override anything above

You are running inside Renom's automated editing back end. Nobody reviews your
spec before it renders, and you cannot run commands, view stills or ask
questions. The engine checks your spec and will send you its findings once.

- Answer with the spec as one JSON object and nothing else. Leave out input,
  output, words, format and logo: Renom fills those in, including the aspect.
- There is no outside media. Never use image, screenshot, collage, mosaic,
  inset_video, polaroids, logos, proof_frame or follow_card, and never give a
  file path or URL anywhere.
- approved_figures is always empty and there is no data_source. Put a number on
  screen only if the advisor says it. Never invent statistics, returns or rates.
- Never name a platform, app, AI tool or company (no social networks, no
  "followers", "views" or "subscribe"), and never promise results or call
  anything guaranteed or risk free. The compliance rules above apply in full.
- Use the advisor's name only as given; no handles, phone numbers or web addresses.
- Every viewer has seen the advisor's last videos: make this one look different.
  Move the camera every 3 to 6 seconds with zooms (mode cut, smooth, or out for a
  pull-back) and give each beat its own treatment.
- Keep graphics off the face: prefer position "auto", and use behind_subject only
  for big type that should sit behind the speaker.
- Captions are always on and Renom sets them: leave "captions" out of the spec
  (its style, size, position, colour and font are fixed so every video's captions
  look the same). Every look has running captions, sage_proof included.
- Keep the caption band clear. On 9:16 the captions sit about 62% to 78% of the
  way down the frame (on grid_stack boards, just above or below the speaker card);
  put overlays above that band or behind the speaker, never in it. If a graphic
  must sit low, Renom moves the captions out of its way for whole phrases.
"""


class EngineError(Exception):
    pass


def available() -> bool:
    return os.path.isfile(os.path.join(MG_SCRIPTS, "mograph.py"))


def choose_style(history: dict | None, rng: random.Random | None = None) -> str:
    rng = rng or random.Random()
    recent = [s for s in (history or {}).get("looks", []) if s in STYLES][:3]
    pool = [s for s in ROTATION if s not in recent] or list(ROTATION)
    return rng.choice(pool)


def _read(name: str) -> str:
    with open(os.path.join(MG_DIR, name), encoding="utf-8") as f:
        return f.read()


def system_prompt() -> str:
    parts = [_read("SKILL.md")] + [_read(os.path.join("references", r)) for r in ("spec.md", "design.md", "captions.md", "compliance.md")]
    return "\n\n---\n\n".join(parts) + "\n\n" + RENOM_RULES


def write_words(words: list[dict], path: str) -> None:
    with open(path, "w") as f:
        json.dump({"words": [{"word": w["w"], "start": round(float(w["s"]), 3), "end": round(float(w["e"]), 3)} for w in words if str(w.get("w", "")).strip()]}, f)


def _strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from _strings(x)


def _no_paths(v):
    """Drops every value that names a file or a URL."""
    if isinstance(v, dict):
        return {k: _no_paths(x) for k, x in v.items() if not (isinstance(x, str) and MEDIA_PATH.search(x.strip())) and k not in ("path", "src", "url", "logo", "image", "music")}
    if isinstance(v, list):
        return [_no_paths(x) for x in v if not (isinstance(x, str) and MEDIA_PATH.search(x.strip()))]
    return v


MOTION_GAP = 6.0   # longest stretch of on-camera speaker without a camera move
ZOOM_BEATS = ({"mode": "smooth", "scale": 1.18}, {"mode": "cut", "scale": 1.3}, {"mode": "out", "scale": 1.25}, {"mode": "cut", "scale": 1.14})


def _span(d: dict, s0: float | None = None, e0: float | None = None):
    try:
        a, b = float(d.get("start", s0)), float(d.get("end", e0))
    except (TypeError, ValueError):
        return None
    return (a, b) if b > a else None


def ensure_motion(spec: dict, dur: float | None) -> int:
    """Adds zoom-ins and pull-backs wherever the speaker is on camera for more than MOTION_GAP seconds
    with no camera move, so no video is a static shot. Returns how many zooms were added."""
    if not dur or dur < 4:
        return 0
    zooms = [z for z in spec.get("zooms") or [] if isinstance(z, dict) and _span(z)]
    busy = [_span(z) for z in zooms]
    for s in spec.get("scenes", []):
        if isinstance(s.get("zoom"), dict) or s.get("zoom") is True:
            z = s["zoom"] if isinstance(s["zoom"], dict) else {}
            busy.append(_span(z, s["start"], s["end"]))
        if s.get("layout") == "full_screen":   # the speaker is off screen
            busy.append((s["start"], s["end"]))
    busy = sorted(b for b in busy if b)
    gaps, t = [], 0.0
    for a, b in busy:
        if a > t:
            gaps.append((t, a))
        t = max(t, b)
    if dur > t:
        gaps.append((t, dur))
    added = 0
    for a, b in gaps:
        if b - a <= MOTION_GAP:
            continue
        t = a + 1.5
        while t + 2.5 <= b - 0.5:
            end = min(t + 3.5, b - 0.5)
            zooms.append({"start": round(t, 2), "end": round(end, 2), **ZOOM_BEATS[(len(zooms)) % len(ZOOM_BEATS)]})
            added += 1
            t = end + 1.5
    spec["zooms"] = sorted(zooms, key=lambda z: float(z["start"]))
    return added


def sanitize(raw: dict, style: str, captions_style: str, paths: dict, aspect: str = "source", keywords: list | None = None, dur: float | None = None) -> dict:
    """Turns Claude's spec into one that is safe to render unreviewed."""
    from planner import BANNED

    if not isinstance(raw, dict):
        raise EngineError("the spec is not an object")
    spec = {k: _no_paths(v) for k, v in raw.items() if k in TOP_KEYS}
    spec["style"] = style  # the rotation picks the style, so videos in a row look different
    if isinstance(spec.get("brand"), dict):
        spec["brand"] = {k: v for k, v in spec["brand"].items() if k in ("accent", "colors", "palette") and not isinstance(v, dict)}
    else:
        spec.pop("brand", None)
    if style != "grid_stack" or not isinstance(spec.get("canvas"), dict) or any(MEDIA_PATH.search(s) for s in _strings(raw.get("canvas"))):
        spec.pop("canvas", None)   # a board shrinks the speaker into a card: only the grid_stack look has one
    scenes = []
    for s in raw.get("scenes") or []:
        if not isinstance(s, dict) or s.get("component") in NO_MEDIA or s.get("data_source"):
            continue
        s = {k: _no_paths(v) for k, v in s.items() if k in SCENE_KEYS}
        if isinstance(s.get("footage"), dict):
            s["footage"] = {k: v for k, v in s["footage"].items() if k in FOOTAGE_KEYS and isinstance(v, (bool, int, float))}
        else:
            s.pop("footage", None)
        if any(BANNED.search(t) for t in _strings(s.get("params"))):
            continue
        try:
            s["start"], s["end"] = round(float(s["start"]), 3), round(float(s["end"]), 3)
        except (KeyError, TypeError, ValueError):
            continue
        s["scene_id"] = re.sub(r"[^\w-]", "_", str(s.get("scene_id") or f"s{len(scenes) + 1}"))[:40]
        scenes.append(s)
    spec["scenes"] = scenes
    ensure_motion(spec, dur)
    spec["captions"] = caption_spec(style, captions_style, keywords)
    spec["approved_figures"] = []
    if aspect == "9:16":
        spec["format"] = {"aspect": "9:16"}  # the engine reframes around the face
    spec.update(paths)
    return spec


def grade_footage(cur: str, kind: str, work: str, effects_scripts: str) -> str:
    """Colours the speaker footage with a reel-effects grade before any graphics go on.
    The grade is a per-pixel colour map, so it is baked into a 3D LUT and ffmpeg applies it."""
    import numpy as np

    sys.path.insert(0, effects_scripts)
    try:
        from fx import grade
    finally:
        sys.path.remove(effects_scripts)
    n = 33
    r = np.linspace(0, 1, n, dtype=np.float32)
    b, g, red = np.meshgrid(r, r, r, indexing="ij")  # .cube order: red changes fastest
    rgb = grade(np.stack([red, g, b], -1).reshape(1, -1, 3), kind).reshape(-1, 3)
    cube = os.path.join(work, f"grade_{kind}.cube")
    with open(cube, "w") as f:
        f.write(f"LUT_3D_SIZE {n}\n" + "".join(f"{x:.5f} {y:.5f} {z:.5f}\n" for x, y, z in rgb))
    out = os.path.join(work, "take_graded.mp4")
    _timed(["ffmpeg", "-v", "error", "-y", "-i", cur, "-vf", f"lut3d=file={cube}", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast",
                    "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out], check=True)
    return out


def _timed(cmd: list[str], **kw):
    """subprocess.run inside the job's time limits (pipeline._run)."""
    from pipeline import _run

    return _run(cmd, **kw)


def _time_left(cap: float) -> float:
    from pipeline import remaining

    return max(30.0, min(cap, remaining()))


ISSUE = re.compile(r"^\s*\[(ERROR|WARN |INFO )\]\s*([^:]+):\s*(.*)$")


def check(spec_path: str) -> list[dict]:
    out = _timed([sys.executable, os.path.join(MG_SCRIPTS, "mograph.py"), "check", spec_path], capture_output=True, text=True, cwd=MG_SCRIPTS)
    issues = [{"severity": m.group(1).strip().lower(), "scene": m.group(2).strip(), "message": m.group(3).strip()} for m in map(ISSUE.match, (out.stdout + out.stderr).splitlines()) if m]
    if out.returncode and not any(i["severity"] == "error" for i in issues):
        tail = (out.stdout + out.stderr).strip().splitlines()
        issues.append({"severity": "error", "scene": "-", "message": tail[-1] if tail else "the check failed"})
    return issues


def needs_revision(issues: list[dict]) -> bool:
    return any(i["severity"] == "error" or "face" in i["message"].lower() for i in issues)


def parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise EngineError("no JSON in the spec")
    return json.loads(m.group(0))


class Writer:
    """One conversation with Claude: the first spec, then one revision."""

    def __init__(self, style: str):
        import anthropic  # imported here so the worker runs without it when no key is set

        self.client = anthropic.Anthropic(timeout=600.0)
        self.system = [{"type": "text", "text": system_prompt(), "cache_control": {"type": "ephemeral"}}]
        self.messages: list[dict] = []
        self.style = style

    def ask(self, text: str, log=None) -> dict:
        """One reply, within WRITE_LIMIT_SEC and the job's own deadline: the read timeout alone
        doesn't stop a stream that keeps trickling, so the elapsed time is checked as it streams."""
        from pipeline import JobTimeout

        self.messages.append({"role": "user", "content": text})
        budget = _time_left(WRITE_LIMIT_SEC)
        t0 = time.time()
        if log:
            log(f"step write spec: started (time limit {budget / 60:.0f} min)")
        with self.client.with_options(timeout=min(600.0, budget)).messages.stream(model=MODEL, max_tokens=32000, system=self.system, messages=self.messages, thinking={"type": "adaptive"}, output_config={"effort": "high"}) as stream:
            for _ in stream:
                if time.time() - t0 > budget:
                    raise JobTimeout(f"Writing the edit took over {budget / 60:.0f} minutes and was stopped.")
            msg = stream.get_final_message()
        if log:
            log(f"step write spec: finished after {time.time() - t0:.0f}s ({msg.usage.output_tokens} tokens out)")
        if msg.stop_reason == "refusal":
            raise EngineError("the spec request was declined")
        if msg.stop_reason == "max_tokens":
            raise EngineError("the spec was cut off")
        self.messages.append({"role": "assistant", "content": msg.content})
        return parse_json("".join(b.text for b in msg.content if b.type == "text"))


VERTICAL_NOTE = (
    "This is a vertical 9:16 short for social media: Renom reframes the footage to 1080x1920 around the speaker's face. "
    "Lay the graphics out for a tall frame (above the speaker or behind them, captions in the lower third), "
    "open hard on the first line, and keep the pace quick: it may be a clip from a longer recording, so it must stand on its own.\n\n"
)


def first_prompt(words: list[dict], dur: float, name: str, style: str, analysis: dict, history: dict | None, level: str = "full", aspect: str = "source") -> str:
    transcript = " ".join(f"[{w['s']:.2f}]{w['w']}" for w in words)
    used = sorted({e for e in (history or {}).get("effects", []) if e})
    ref = f"\n\nStyle reference for {style}:\n{_read(os.path.join('references', STYLE_REFS[style]))}" if style in STYLE_REFS else ""
    return (
        f"Edit this take. It is {dur:.1f} seconds long, already cut of long pauses. The advisor is {name or 'a financial advisor'}.\n"
        f"Use the {style} style.{ref}\n\n"
        + ("Keep this edit light: captions, camera moves and at most three graphics.\n\n" if level == "light" else "")
        + (VERTICAL_NOTE if aspect == "9:16" else "")
        + f"Analysis of the take (media, loudness, faces, sentences):\n{json.dumps(analysis)[:12000]}\n\n"
        f"Transcript, each word with its start time in seconds:\n{transcript}\n\n"
        + (f"The advisor's last videos used these graphics: {', '.join(used[:40])}. Use different ones where the story allows.\n\n" if used else "")
        + "Answer with the spec JSON only."
    )


def revise_prompt(issues: list[dict]) -> str:
    lines = "\n".join(f"- [{i['severity']}] {i['scene']}: {i['message']}" for i in issues if i["severity"] in ("error", "warn"))
    return f"The engine's check found these problems:\n{lines}\n\nFix every error and every graphic that covers the face, keep what works, and answer with the whole corrected spec JSON only."


def motion19_spec(words, dur, level, keywords, *, vertical=False):
    """Translate post-trim caption marks to the renderer's source clock."""
    from motion19 import plan

    cues = plan(words, dur, light=level == "light", keywords=keywords)
    scenes = []
    for i, cue in enumerate(cues):
        basic = cue["kind"] in ("metric", "topic", "step")
        scene = {"scene_id": f"m19_{i}", "start": cue["start"], "end": cue["end"],
                 "position": "auto", "layout": "overlay",
                 "component": "motion19" if basic else "motion19_story",
                 "params": {"kind": cue["kind"], "label": cue["label"], "text": cue["text"],
                            "cues": cue.get("marks", [])}}
        if vertical:
            # Keep a close-up above a dedicated graphic area. Avoid flashing
            # back to the full frame for only a few frames between beats.
            scene.update(layout="split_screen", transition="cut")
            if scenes and 0 <= scene["start"] - scenes[-1]["end"] < .5:
                scenes[-1]["end"] = scene["start"]
        scenes.append(scene)
    return {"scenes": scenes}


def edit(cur: str, words: list[dict], dur: float, work: str, name: str, history: dict | None, captions_style: str, out: str, log, run_tracked, level: str = "full", aspect: str = "source", stage=None, edit_limit: float | None = None, keywords: list | None = None, *, motion19: bool = False) -> dict:
    """Writes, checks and renders a motion-graphics edit of cur into out. Returns metrics."""
    style = "executive_minimalist" if motion19 else choose_style(history)
    if motion19:
        from motion19 import caption_words
        words = caption_words(words)
    words_path = os.path.join(work, "mg.words.json")
    write_words(words, words_path)
    py = sys.executable
    analysis_path = os.path.join(work, "mg.analysis.json")
    run_tracked([py, os.path.join(MG_SCRIPTS, "analyze.py"), cur, "--words", words_path, "--out", analysis_path], log, cwd=MG_SCRIPTS)
    look = "motion19" if motion19 else style
    log(f"Motion graphics: {look} style.")
    paths = {"input": cur, "output": out, "words": words_path, "face_track": os.path.splitext(cur)[0] + ".faces.json"}
    spec_path = os.path.join(work, "mg.edit.json")

    def save(raw):
        spec = sanitize(raw, style, captions_style, paths, aspect, keywords, None if motion19 else dur)
        if motion19:
            spec["brand"] = {"bg": "#0B302B", "panel": "#0B302B", "panel_alpha": 224, "radius": 34, "accent": "#F6D38C",
                             "text": "#FCF9EE", "intro": 0.36, "outro": 0.25}
        with open(spec_path, "w") as f:
            json.dump(spec, f, indent=1)
        return spec

    with open(analysis_path) as f:
        analysis = json.load(f)
    if motion19:
        media = analysis.get("media", {})
        vertical = aspect == "9:16" or media.get("height", 0) > media.get("width", 0) * 1.2
        spec = save(motion19_spec(words, dur, level, keywords, vertical=vertical))
    else:
        writer = Writer(style)
        spec = save(writer.ask(first_prompt(words, dur, name, style, analysis, history, level, aspect), log))
    issues = check(spec_path)
    rounds = 0 if motion19 else 1
    if not motion19 and needs_revision(issues):
        log(f"Motion graphics: revising ({sum(i['severity'] == 'error' for i in issues)} errors).")
        spec = save(writer.ask(revise_prompt(issues), log))
        issues = check(spec_path)
        rounds = 2
    bad = {i["scene"] for i in issues if i["severity"] == "error"}
    if motion19:
        # No human or model revision here. Leave the footage clear if a card
        # cannot fit beside the speaker or the timed captions.
        bad.update(i["scene"] for i in issues if i["severity"] == "warn" and
                   any(s in i["message"] for s in ("face", "safe zone", "captions sit", "overlap")))
    if bad:
        spec["scenes"] = [s for s in spec["scenes"] if s["scene_id"] not in bad]
        with open(spec_path, "w") as f:
            json.dump(spec, f, indent=1)
        issues = check(spec_path)
        if any(i["severity"] == "error" for i in issues):
            raise EngineError("; ".join(f"{i['scene']}: {i['message']}" for i in issues if i["severity"] == "error")[:300])
    if not spec["scenes"] and not motion19:
        raise EngineError("no scenes survived the check")
    if stage:
        stage("rendering")
    peak = run_tracked([py, os.path.join(MG_SCRIPTS, "mograph.py"), "render", spec_path, "--out", out], log, cwd=MG_SCRIPTS, limit=edit_limit)
    return {
        "engine": "motion-graphics",
        "look": look,
        "rounds": rounds,
        "warnings": sum(i["severity"] == "warn" for i in issues),
        "caption_checks": caption_notes(issues),
        "plan": [{"fx": ("motion19-" + s["params"]["kind"]) if motion19 else s.get("component") or s.get("layout"),
                  "start": s["start"], "end": s["end"]} for s in spec["scenes"]],
        "peak_mb": peak,
    }


def caption_notes(issues: list[dict]) -> list[str]:
    """What the caption QA gate reported (for the job's metrics and the admin view)."""
    return [f"{i['severity']}: {i['message']}"[:200] for i in issues if i["scene"] == "captions" or "caption" in i["message"].lower()][:8]


def captions_only(cur: str, words: list[dict], work: str, captions_style: str, out: str, log, run_tracked, aspect: str = "source",
                  keywords: list | None = None, edit_limit: float | None = None) -> dict:
    """Captions with no other graphics, from the same caption engine as the full edit (no Claude call), so a
    captions-only video's captions look exactly like every other video's."""
    words_path = os.path.join(work, "mg.words.json")
    write_words(words, words_path)
    py = sys.executable
    if aspect == "9:16":   # the reframe follows the face
        run_tracked([py, os.path.join(MG_SCRIPTS, "analyze.py"), cur, "--words", words_path, "--out", os.path.join(work, "mg.analysis.json")], log, cwd=MG_SCRIPTS)
    spec = {"style": "executive_minimalist", "captions": caption_spec("executive_minimalist", captions_style, keywords), "scenes": [],
            "approved_figures": [], "input": cur, "output": out, "words": words_path, "face_track": os.path.splitext(cur)[0] + ".faces.json"}
    if aspect == "9:16":
        spec["format"] = {"aspect": "9:16"}
    spec_path = os.path.join(work, "mg.captions.json")
    json.dump(spec, open(spec_path, "w"), indent=1)
    issues = check(spec_path)
    if any(i["severity"] == "error" for i in issues):
        raise EngineError("; ".join(f"{i['scene']}: {i['message']}" for i in issues if i["severity"] == "error")[:300])
    peak = run_tracked([py, os.path.join(MG_SCRIPTS, "mograph.py"), "render", spec_path, "--out", out], log, cwd=MG_SCRIPTS, limit=edit_limit)
    return {"engine": "motion-graphics", "look": "captions", "caption_checks": caption_notes(issues), "peak_mb": peak}
