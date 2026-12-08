"""
The motion-graphics edit: Renom runs the motion-graphics skill
(vendor/motion-graphics, the "/motion-graphics" Renom.video editor) on every
customer take.

The skill's own operating procedure is followed step by step, unattended:

  A. Understand the story: transcribe.py (local faster-whisper), analyze.py
     (sentences, pauses, fillers, false starts, face track).
  B/C. Claude, with the skill's SKILL.md and references as its instructions,
     decides the beats and writes the edit spec, fixing misheard words.
  D. Claude checks its spec with `mograph.py check` and looks at the
     `mograph.py stills` contact sheet, revising until check passes.
  E. `mograph.py render` makes the MP4, the edit decision list and the QC report.

The worker, not Claude, owns the parts that must never change: the file
paths, the vertical format, pause tightening and captions as the advisor chose,
and the compliance rules (no unapproved or hypothetical figures, no media the
advisor didn't supply, no brand or platform names).

Needs ANTHROPIC_API_KEY. If Claude or the engine fails, `run` raises
DirectorError and the caller falls back to the reel-effects edit, so a
customer always gets a finished video.
"""
from __future__ import annotations

import base64
import copy
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MG = os.environ.get("MOTION_GRAPHICS_DIR") or next(
    (p for p in (os.path.join(HERE, "vendor", "motion-graphics"), os.path.join(HERE, "..", "..", "vendor", "motion-graphics")) if os.path.isdir(p)),
    os.path.join(HERE, "vendor", "motion-graphics"),
)
SCRIPTS = os.path.join(MG, "scripts")
MODEL = os.environ.get("REEL_DIRECTOR_MODEL") or os.environ.get("REEL_PLANNER_MODEL") or "claude-opus-5-5"
WHISPER = os.environ.get("WHISPER_MODEL", "small")
MAX_TURNS = int(os.environ.get("REEL_DIRECTOR_TURNS", "10"))
MAX_STILLS = 2
TIME_BUDGET = float(os.environ.get("REEL_DIRECTOR_BUDGET_SEC", "600"))

# The skill's references, in the order SKILL.md introduces them.
REFERENCES = ("spec.md", "design.md", "compliance.md", "captions.md", "playbook.md", "style-contextual-editorial.md")

STYLES = ("executive_minimalist", "financial_intelligence", "cinematic_editorial", "high_retention_social", "contextual_editorial")
# The advisor's caption choice in the app -> the engine's caption styles.
CAPTION_MAP = {"shadow": "box", "clean": "highlight", "bold": "reveal", "pill": "box", "grey": "plain"}
# Components that need media the advisor supplied. The worker has none, so they're never used.
NEEDS_MEDIA = {"image", "collage", "mosaic", "screenshot", "inset_video"}
# A colour grade the advisor picked in the app, applied over the finished video.
GRADES = {
    "warm": "colorbalance=rs=.06:gs=.02:bs=-.06:rm=.04:bm=-.04,eq=saturation=1.05",
    "cool": "colorbalance=rs=-.05:bs=.06:rm=-.03:bm=.04",
    "pop": "eq=contrast=1.08:saturation=1.25",
    "bw": "hue=s=0,eq=contrast=1.06",
    "moody": "eq=contrast=1.05:saturation=0.9:gamma=0.97,colorbalance=rs=.04:bs=-.03,vignette=PI/5",
}
BANNED = re.compile(r"claude|anthropic|chatgpt|openai|gemini|instagram|tiktok|youtube|linkedin|followers?\b|subscribe|guarantee[ds]?\b|risk[- ]free", re.I)


class DirectorError(Exception):
    pass


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _load(path: str):
    return json.loads(_read(path))


def _save(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def available() -> bool:
    return os.path.exists(os.path.join(SCRIPTS, "mograph.py"))


def _run(cmd: list[str], log, timeout: float = 1800) -> str:
    p = subprocess.run(cmd, cwd=SCRIPTS, capture_output=True, text=True, timeout=timeout)
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != 0:
        for line in out.strip().splitlines()[-12:]:
            log(line)
        raise DirectorError(f"{os.path.basename(cmd[1])} failed: {out.strip().splitlines()[-1] if out.strip() else p.returncode}")
    return out


# ── the skill as Claude's instructions ──

def skill_text() -> str:
    parts = [_read(os.path.join(MG, "SKILL.md"))]
    for name in REFERENCES:
        p = os.path.join(MG, "references", name)
        if os.path.exists(p):
            parts.append(f"\n\n<reference file=\"references/{name}\">\n{_read(p)}\n</reference>")
    return "".join(parts)


RUNNER = """

<renom_worker>
You are running the motion-graphics skill above inside Renom's video worker, for one of Renom's customers (a financial advisor).
Nobody is watching: you can't ask questions, so use the skill's defaults and editorial authority. The transcription and analysis
(steps A1-A2) are done for you and given below. You do steps A3 to D through tools; the worker renders (D3/E) when you submit.

Tools:
- check_spec: writes your spec and runs `mograph.py check` on it. Fix every error and resolve the warnings.
- preview_stills: renders the composited contact sheet (`mograph.py stills`) and shows it to you. Use it at least once before submitting.
- submit_spec: your final spec. It's checked again; on errors you'll be asked to fix them.

Every spec tool takes `spec` (the edit spec, references/spec.md) and optional `word_fixes` (corrections to misheard words
by index in the transcript below: names, "CFP®", tickers, figures, jargon; wording only, never timings or deletions).

The worker sets these itself, so leave them out or they're overwritten: input, output, words, format (vertical 9:16 for social),
tighten_pauses, approved_figures, logo, brand.logo, face_detect, face_track. {captions}
Rules for this worker, on top of the skill's:
- No creator-supplied media exists: never use image, collage, mosaic, screenshot or inset_video, `logos` items with a path, or a follow_card avatar.
- No approved figures exist: every number on screen must be one the advisor actually says. Never use hypothetical numbers,
  so prefer the conceptual number_decomposition when no rate is spoken.
- Never name products, platforms or companies (Instagram, TikTok, YouTube, LinkedIn, ChatGPT…), never mention AI or editing tools,
  no promises, guarantees, returns or engagement counts. Credentials only if the advisor says them.
- {level}
- Keep `purpose` on every scene and `accuracy_notes` where numbers appear.
When you submit, put your brief delivery notes (only material items: compliance flags for human review, anything dropped) in `notes`.
</renom_worker>"""

LEVELS = {
    "full": "Edit level: the full edit, per the skill.",
    "light": "Edit level: a light edit. Only 2 to 4 graphic scenes in the whole video, on the strongest beats; the rest stays on the speaker.",
}


def system_prompt(level: str, captions: str) -> str:
    cap = (
        "Captions are off for this video: leave `captions` out."
        if captions == "none"
        else f"Captions are fixed to style \"{CAPTION_MAP.get(captions, captions)}\" by the advisor's choice."
        if captions != "auto"
        else "You choose the caption style (`captions`), usually the style preset's default."
    )
    return skill_text() + RUNNER.replace("{captions}", cap).replace("{level}", LEVELS.get(level, LEVELS["full"]))


SPEC_PROPS = {
    "spec": {"type": "object", "description": "The edit spec (references/spec.md). Times are source seconds."},
    "word_fixes": {
        "type": "array",
        "description": "Corrections to misheard words, by transcript index.",
        "items": {"type": "object", "properties": {"index": {"type": "integer"}, "word": {"type": "string"}}, "required": ["index", "word"]},
    },
}
TOOLS = [
    {"name": "check_spec", "description": "Write the spec and run `mograph.py check`. Returns the check report.", "input_schema": {"type": "object", "properties": SPEC_PROPS, "required": ["spec"]}},
    {"name": "preview_stills", "description": "Render `mograph.py stills` for the spec and return the contact sheet image.", "input_schema": {"type": "object", "properties": SPEC_PROPS, "required": ["spec"]}},
    {
        "name": "submit_spec",
        "description": "Submit the final spec for rendering.",
        "input_schema": {"type": "object", "properties": {**SPEC_PROPS, "notes": {"type": "string", "description": "Brief delivery notes: material items only."}}, "required": ["spec"]},
    },
]


# ── keeping the spec inside the rules ──

def _texts(v) -> list[str]:
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        return [t for k, x in v.items() if k not in ("path", "avatar") for t in _texts(x)]
    if isinstance(v, list):
        return [t for x in v for t in _texts(x)]
    return []


def enforce(raw: dict, src: str, words_path: str, out: str, opts, dur: float, log) -> dict:
    """The worker's fixed parts, and the compliance rules, applied over whatever Claude wrote."""
    spec = copy.deepcopy(raw) if isinstance(raw, dict) else {}
    for k in ("approved_figures", "logo", "face_detect", "face_track", "words_verified"):
        spec.pop(k, None)
    work = os.path.dirname(out)
    spec["input"] = os.path.relpath(src, work)
    spec["output"] = os.path.relpath(out, work)
    spec["words"] = os.path.relpath(words_path, work)
    spec["format"] = {"aspect": "9:16"}
    if opts.trim_pauses:
        tp = spec.get("tighten_pauses") if isinstance(spec.get("tighten_pauses"), dict) else {}
        spec["tighten_pauses"] = {"max_gap": tp.get("max_gap", 0.6), "keep": tp.get("keep", 0.3), **({"tail": tp["tail"]} if "tail" in tp else {})}
    else:
        spec.pop("tighten_pauses", None)
        spec["cuts"] = []  # "Cut the pauses" off: keep the take as spoken
    if spec.get("style") not in STYLES:
        spec["style"] = "executive_minimalist"
    brand = spec.get("brand") if isinstance(spec.get("brand"), dict) else {}
    brand.pop("logo", None)
    spec["brand"] = brand
    if opts.captions_style == "none":
        spec["captions"] = False
    elif opts.captions_style != "auto":
        cap = spec.get("captions") if isinstance(spec.get("captions"), dict) else {}
        spec["captions"] = {**cap, "style": CAPTION_MAP.get(opts.captions_style, "highlight")}
    elif spec.get("captions") is False:
        spec["captions"] = {}  # captions stay on unless the advisor turned them off
    cuts = []
    for c in spec.get("cuts") or []:
        try:
            a, b = float(c[0]), float(c[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if 0 <= a < b <= dur and b - a <= 6:
            cuts.append([round(a, 3), round(b, 3)])
    if opts.trim_pauses:
        spec["cuts"] = cuts
    scenes = []
    for s in spec.get("scenes") or []:
        if not isinstance(s, dict):
            continue
        comp = str(s.get("component") or "")
        params = s.get("params") if isinstance(s.get("params"), dict) else {}
        if comp in NEEDS_MEDIA:
            log(f"Dropped scene {s.get('scene_id')}: {comp} needs media the advisor didn't supply.")
            continue
        if comp == "logos" and any(isinstance(i, dict) and i.get("path") for i in params.get("items") or []):
            log(f"Dropped scene {s.get('scene_id')}: logos need the advisor's own files.")
            continue
        if comp == "follow_card":
            params.pop("avatar", None)
        if s.get("hypothetical") or s.get("data_source"):
            log(f"Dropped scene {s.get('scene_id')}: hypothetical or outside data needs the advisor's approval.")
            continue
        hit = next((t for t in _texts(params) if BANNED.search(t)), None)
        if hit:
            log(f"Dropped scene {s.get('scene_id')}: \"{hit[:60]}\" isn't allowed on screen.")
            continue
        if comp in ("end_card",) and isinstance(params, dict):
            params["logo"] = False
        scenes.append(s)
    spec["scenes"] = scenes
    for d in spec.get("disclosures") or []:
        if isinstance(d, dict) and BANNED.search(str(d.get("text", ""))):
            d["text"] = ""
    spec["disclosures"] = [d for d in spec.get("disclosures") or [] if isinstance(d, dict) and d.get("text")]
    return spec


def apply_fixes(words_raw: dict, original: list[dict], fixes) -> None:
    """Misheard words corrected in place, keeping every entry and its time."""
    words = words_raw["words"]
    for w, o in zip(words, original):
        w["word"] = o["word"]
    for f in fixes or []:
        try:
            i, txt = int(f["index"]), str(f["word"]).strip()
        except (TypeError, ValueError, KeyError):
            continue
        if 0 <= i < len(words) and txt and len(txt) <= 40 and not BANNED.search(txt):
            words[i]["word"] = txt


# ── the run ──

def transcribe_and_analyze(src: str, work: str, log) -> tuple[str, dict, str]:
    py = sys.executable
    words_path = os.path.join(work, "mg.words.json")  # apart from reel-effects' take.words.json (another format)
    _run([py, os.path.join(SCRIPTS, "transcribe.py"), src, "-o", words_path, "--model", WHISPER], log)
    analysis_path = os.path.join(work, "analysis.json")
    report = _run([py, os.path.join(SCRIPTS, "analyze.py"), src, "--words", words_path, "--out", analysis_path], log)
    return words_path, _load(words_path), report


def captions_only_spec(opts) -> dict:
    return {"style": "executive_minimalist", "scenes": [], "cuts": [], "captions": {} if opts.captions_style == "auto" else {"style": CAPTION_MAP.get(opts.captions_style, "highlight")}}


def direct(src: str, work: str, words_path: str, words_raw: dict, report: str, dur: float, opts, log, stage) -> tuple[dict, str]:
    """Claude runs the skill's planning and checking loop. Returns (spec, delivery notes)."""
    import anthropic

    py = sys.executable
    spec_path = os.path.join(work, "edit.json")
    out = os.path.join(work, "take_edit.mp4")
    original = copy.deepcopy(words_raw["words"])
    level = "full" if opts.edit == "ai" else "light"
    transcript = "\n".join(f"{i}\t{w['start']:.2f}\t{w['end']:.2f}\t{w['word']}" for i, w in enumerate(original))
    user = (
        f"Edit this take. It is {dur:.1f} seconds long; the advisor is {opts.name or 'a financial advisor'}.\n\n"
        f"analyze.py output:\n{report[-12000:]}\n\n"
        f"Transcript (index, start, end, word; source seconds):\n{transcript}"
    )
    client = anthropic.Anthropic()
    system = [{"type": "text", "text": system_prompt(level, opts.captions_style), "cache_control": {"type": "ephemeral"}}]
    messages: list[dict] = [{"role": "user", "content": user}]
    stills = 0
    t0 = time.time()

    def prepare(inp: dict) -> dict:
        apply_fixes(words_raw, original, inp.get("word_fixes"))
        _save(words_path, words_raw)
        spec = enforce(inp.get("spec") or {}, src, words_path, out, opts, dur, log)
        _save(spec_path, spec)
        return spec

    def check() -> tuple[bool, str]:
        p = subprocess.run([py, os.path.join(SCRIPTS, "mograph.py"), "check", spec_path], cwd=SCRIPTS, capture_output=True, text=True, timeout=300)
        return p.returncode == 0, ((p.stdout or "") + (p.stderr or ""))[-6000:]

    for turn in range(MAX_TURNS):
        if time.time() - t0 > TIME_BUDGET:
            break
        resp = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        uses = [b for b in resp.content if getattr(b, "type", "") == "tool_use"]
        if not uses:
            messages.append({"role": "user", "content": "Use the tools: check, preview, then submit_spec."})
            continue
        results = []
        for u in uses:
            inp = u.input if isinstance(u.input, dict) else {}
            try:
                spec = prepare(inp)
            except Exception as e:
                results.append({"type": "tool_result", "tool_use_id": u.id, "content": f"Couldn't write the spec: {e}", "is_error": True})
                continue
            if u.name == "check_spec":
                stage("checking")
                ok, rep = check()
                results.append({"type": "tool_result", "tool_use_id": u.id, "content": rep or ("ok" if ok else "check failed")})
            elif u.name == "preview_stills":
                stage("previewing")
                ok, rep = check()
                if not ok:
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": "Fix the check errors first:\n" + rep, "is_error": True})
                    continue
                if stills >= MAX_STILLS:
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": "No more previews: submit_spec when ready."})
                    continue
                stills += 1
                sdir = os.path.join(work, f"stills{stills}")
                try:
                    _run([py, os.path.join(SCRIPTS, "mograph.py"), "stills", spec_path, "--out", sdir], log, timeout=600)
                    sheet = os.path.join(sdir, "contact_sheet.png")
                    img = _small_png(sheet)
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": [
                        {"type": "text", "text": rep[-2000:]},
                        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": img}},
                    ]})
                except Exception as e:
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": f"Stills failed: {e}", "is_error": True})
            elif u.name == "submit_spec":
                stage("checking")
                ok, rep = check()
                if ok:
                    notes = str(inp.get("notes") or "")[:2000]
                    log(f"Spec submitted after {turn + 1} turns: {len(spec['scenes'])} scenes, style {spec.get('style')}.")
                    return spec, notes
                results.append({"type": "tool_result", "tool_use_id": u.id, "content": "Check has errors; fix them and submit again:\n" + rep, "is_error": True})
            else:
                results.append({"type": "tool_result", "tool_use_id": u.id, "content": "Unknown tool.", "is_error": True})
        messages.append({"role": "user", "content": results})
    raise DirectorError("the edit wasn't submitted in time")


def _small_png(path: str, max_w: int = 1600) -> str:
    from PIL import Image
    import io

    im = Image.open(path).convert("RGB")
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)))
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def grade(path: str, name: str, log) -> str:
    f = GRADES.get(name)
    if not f:
        return path
    out = os.path.splitext(path)[0] + "_graded.mp4"
    p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", f, "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out], capture_output=True, text=True)
    if p.returncode != 0:
        log(f"Colour grade skipped: {p.stderr.strip()[-200:]}")
        return path
    return out


def summary(out: str) -> dict:
    """The parts of the EDL and QC that Renom keeps with the job."""
    base = os.path.splitext(out)[0]
    res: dict = {}
    try:
        edl = _load(base + ".edl.json")
        rows = edl.get("scenes") or []
        res["scenes"] = [
            {k: r.get(k) for k in ("scene_id", "component", "layout", "output_start_s", "output_end_s", "editorial_purpose") if k in r}
            for r in rows if isinstance(r, dict) and r.get("component") not in (None, "talking_head")
        ][:40]
        res["issues"] = [str(i)[:200] for i in (edl.get("issues") or [])][:20]
    except (OSError, ValueError):
        pass
    try:
        qc = _load(base + ".qc.json")
        checks = qc.get("checks") if isinstance(qc, dict) else None
        if isinstance(checks, list):
            res["qc_failed"] = [f"{c.get('check')}: {c.get('detail', '')}"[:160] for c in checks if isinstance(c, dict) and not c.get("pass")]
    except (OSError, ValueError):
        pass
    return res


def run(src: str, work: str, opts, log, stage, dur: float) -> dict:
    """The whole skill on one take. Returns {output, metrics}; raises DirectorError to fall back."""
    if not available():
        raise DirectorError("the motion-graphics engine isn't installed")
    py = sys.executable
    metrics: dict = {"engine": "motion-graphics", "steps": {}}
    t = time.time()
    stage("transcribing")
    words_path, words_raw, report = transcribe_and_analyze(src, work, log)
    metrics["steps"]["transcribe"] = round(time.time() - t, 2)
    metrics["words"] = len(words_raw.get("words") or [])
    out = os.path.join(work, "take_edit.mp4")

    notes = ""
    if opts.edit == "captions" or metrics["words"] < 6:
        spec = enforce(captions_only_spec(opts), src, words_path, out, opts, dur, log)
    else:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise DirectorError("ANTHROPIC_API_KEY isn't set")
        stage("planning")
        t = time.time()
        spec, notes = direct(src, work, words_path, words_raw, report, dur, opts, log, stage)
        metrics["steps"]["plan"] = round(time.time() - t, 2)
    spec_path = os.path.join(work, "edit.json")
    _save(spec_path, spec)

    stage("rendering")
    t = time.time()
    _run([py, os.path.join(SCRIPTS, "mograph.py"), "render", spec_path], log, timeout=3600)
    metrics["steps"]["render"] = round(time.time() - t, 2)
    if not os.path.exists(out):
        raise DirectorError("the render didn't produce a video")
    final = out
    pick = next((str(e)[6:] for e in opts.effects if isinstance(e, str) and str(e).startswith("grade:")), None)
    if pick:
        t = time.time()
        final = grade(out, pick, log)
        metrics["steps"]["grade"] = round(time.time() - t, 2)
    metrics["style"] = spec.get("style")
    metrics["scene_count"] = len(spec.get("scenes") or [])
    metrics["edl"] = summary(out)
    if notes:
        metrics["notes"] = notes
    return {"output": final, "metrics": metrics, "edl": os.path.splitext(out)[0] + ".edl.json"}
