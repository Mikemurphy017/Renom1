"""
The processing recipe Renom runs on every recorded take.

Every take is edited by the motion-graphics skill (vendor/motion-graphics, see
director.py): Claude follows the skill to plan beats, cuts, captions and
data-accurate motion graphics, checks the spec, previews it and the engine
renders it. If that can't run (no ANTHROPIC_API_KEY, Claude or the engine
fails), the take falls back to the reel-effects recipe below (vendor/reel-effects,
MIT): cut the pauses, find the words, then render captions and any chosen
effects in one pass, so the customer always gets a finished video.

Effects are placed automatically from the transcript, so the advisor never
times anything by hand. Only a curated, brand-safe set is allowed: logo-link
(real third-party brand logos) is disabled for trademark and compliance
reasons, and so is anything that needs the creator's own reels, screenshots,
handle, or names another product.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field

VENDOR = os.environ.get("REEL_EFFECTS_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "reel-effects"))
SCRIPTS = os.path.join(VENDOR, "scripts")

CAPTION_STYLES = ("auto", "shadow", "clean", "bold", "pill", "grey", "none")
EDIT_LEVELS = ("ai", "light", "captions")
# "motion-graphics": the /motion-graphics skill edits the take (the default, every time). "reel-effects": the older effects recipe.
ENGINES = ("motion-graphics", "reel-effects")
GRADES = ("warm", "cool", "pop", "bw", "moody")

# Effects an advisor can pick. Each is placed from the words on its own.
AUTO_EFFECTS = ("pop-word", "lean-in", "slow-push", "spotlight", "grade")
# Effects that may be given with explicit timing (API callers). Never logo-link.
EXPLICIT_OK = {"duo-words", "info-card", "question-bar", "topic-chip", "slider-panel", "pop-word", "lean-in", "slow-push", "spotlight", "moody", "backdrop-word", "tape-label", "headline-box", "led-sign", "huge-strike", "crayon-write", "reject-stamp", "countdown-flip", "select-resize"}
DISABLED = {"logo-link", "logo", "logos", "link"}


class JobError(Exception):
    pass


@dataclass
class Options:
    # "auto": the AI edit picks it.
    captions_style: str = "auto"
    trim_pauses: bool = True
    effects: list = field(default_factory=list)  # names from AUTO_EFFECTS, "grade:warm", or {"fx":..., "start":..., "end":..., ...}
    keywords: list = field(default_factory=list)  # words to highlight in captions (names, numbers)
    sfx: bool | None = None  # default: on for an AI edit, quiet
    # "ai": Claude plans the whole edit (effects, captions, grade). "light": a few effects. "captions": no effects.
    edit: str = "ai"
    name: str = ""
    engine: str = "motion-graphics"

    @staticmethod
    def parse(raw: dict | None) -> "Options":
        raw = raw or {}
        style = str(raw.get("captions_style", "auto")).lower()
        if style not in CAPTION_STYLES:
            raise JobError(f"captions_style must be one of {', '.join(CAPTION_STYLES)}")
        effects = raw.get("effects") or []
        if not isinstance(effects, list) or len(effects) > 12:
            raise JobError("effects must be a list of up to 12 items")
        for e in effects:
            name = (e.get("fx") if isinstance(e, dict) else str(e).split(":")[0]) or ""
            name = str(name).lower().lstrip("/")
            if name in DISABLED:
                raise JobError("The logo-link effect is disabled.")
            if isinstance(e, dict):
                if name not in EXPLICIT_OK:
                    raise JobError(f"Effect '{name}' isn't available.")
            elif name not in AUTO_EFFECTS:
                raise JobError(f"Effect '{name}' isn't available. Choose from {', '.join(AUTO_EFFECTS)}.")
            if name == "grade" and ":" in str(e) and str(e).split(":", 1)[1] not in GRADES:
                raise JobError(f"grade must be one of {', '.join(GRADES)}")
        kw = [str(k)[:40] for k in (raw.get("keywords") or [])][:20]
        edit = str(raw.get("edit", "ai")).lower()
        if edit not in EDIT_LEVELS:
            raise JobError(f"edit must be one of {', '.join(EDIT_LEVELS)}")
        sfx = raw.get("sfx")
        engine = str(raw.get("engine") or "motion-graphics").lower()
        if engine not in ENGINES:
            raise JobError(f"engine must be one of {', '.join(ENGINES)}")
        return Options(style, bool(raw.get("trim_pauses", True)), effects, kw, None if sfx is None else bool(sfx), edit, str(raw.get("name") or "")[:80], engine)


def run_tracked(cmd: list[str], log, cwd: str | None = None, env: dict | None = None) -> int:
    """Runs a step and returns its peak memory (MB), read from /proc while it runs."""
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    peak = 0
    status = f"/proc/{p.pid}/status"
    while True:
        try:
            with open(status) as f:
                for line in f:
                    if line.startswith("VmHWM:"):
                        peak = max(peak, int(line.split()[1]) // 1024)
        except OSError:
            pass
        if p.poll() is not None:
            break
        time.sleep(0.25)
    out = p.stdout.read() if p.stdout else ""
    for line in out.splitlines()[-20:]:
        log(line)
    if p.returncode != 0:
        raise JobError(f"{os.path.basename(cmd[1]) if len(cmd) > 1 else cmd[0]} failed: {out.strip().splitlines()[-1] if out.strip() else p.returncode}")
    return peak


def probe_duration(src: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", src], capture_output=True, text=True, check=True).stdout
    return float(out.strip() or 0)


# ── placing effects from the words ──

EMPHASIS = re.compile(r"^(never|always|most|every|only|biggest|huge|zero|free|mistake|wrong|tax|taxes|retire|retirement|risk|now)$", re.I)
NUMBER = re.compile(r"\d")
STOP = {"the", "a", "an", "and", "or", "but", "so", "to", "of", "in", "on", "for", "with", "is", "are", "was", "it", "this", "that", "you", "your", "i", "we", "my", "our", "be", "if", "at", "as", "do", "not"}


def clean(w: str) -> str:
    return re.sub(r"^[^\w$%]+|[^\w%]+$", "", w)


def place_effects(words: list[dict], dur: float, opts: Options) -> list[dict]:
    plan: list[dict] = []
    busy: list[tuple[float, float]] = []

    def free(s: float, e: float) -> bool:
        return all(e <= a or s >= b for a, b in busy)

    def add(d: dict, camera: bool = False):
        plan.append(d)
        if camera:
            busy.append((d["start"] - 0.3, d["end"] + 0.3))

    names = [e if isinstance(e, str) else None for e in opts.effects]
    for e in opts.effects:
        if isinstance(e, dict):  # explicit timing from an API caller
            d = {k: v for k, v in e.items() if k in ("fx", "start", "end", "text", "color", "zoom", "grade", "style")}
            d["fx"] = str(d["fx"]).lower()
            add(d, d["fx"] in ("lean-in", "slow-push", "spotlight"))

    if "slow-push" in names and dur > 4:
        add({"fx": "slow-push", "start": 0.0, "end": round(min(3.5, dur * 0.25), 2), "zoom": 1.35}, True)

    # The big word: a number, or else a strong word, early on, where nothing else big is happening.
    hook = [w for w in words if w["s"] < max(8.0, dur * 0.5)]
    if "pop-word" in names and hook:
        nums = [w for w in hook if NUMBER.search(w["w"])]
        strong = [w for w in hook if len(clean(w["w"])) >= 5 and clean(w["w"]).lower() not in STOP and not NUMBER.search(w["w"])]
        for pick in nums + sorted(strong, key=lambda w: -len(clean(w["w"]))):
            text = clean(pick["w"]).upper()[:12]
            s = max(0.0, pick["s"] - 0.1)
            if text and free(s, s + 1.6):
                add({"fx": "pop-word", "start": round(s, 2), "end": round(min(dur, s + 1.6), 2), "text": text}, True)
                break

    if "lean-in" in names:
        last = -10.0
        n = 0
        for w in words:
            if n >= max(1, int(dur // 15)) or w["s"] < 2.0 or w["s"] > dur - 2.5:
                continue
            token = clean(w["w"])
            if (EMPHASIS.match(token) or NUMBER.search(token)) and w["s"] - last > 5 and free(w["s"] - 0.05, w["s"] + 1.2):
                add({"fx": "lean-in", "start": round(w["s"] - 0.05, 2), "end": round(min(dur, w["s"] + 1.2), 2), "zoom": 1.3}, True)
                last = w["s"]
                n += 1

    if "spotlight" in names and dur > 8:
        s = max(0.0, dur - 3.0)
        if free(s, dur):
            add({"fx": "spotlight", "start": round(s, 2), "end": round(dur, 2), "push": 1.08}, True)

    grade = next((str(e).split(":", 1)[1] if ":" in str(e) else "warm" for e in opts.effects if isinstance(e, str) and str(e).startswith("grade")), None)
    if grade:
        plan.insert(0, {"fx": "moody", "start": 0.0, "end": round(dur, 2), "grade": grade})

    # Camera moves first, captions always last (on top).
    order = {"moody": 0, "slow-push": 1, "lean-in": 1, "spotlight": 1}
    plan.sort(key=lambda d: (order.get(d["fx"], 2), d.get("start", 0)))
    if opts.captions_style != "none":
        cap = {"fx": "captions", "style": "shadow" if opts.captions_style == "auto" else opts.captions_style}
        if opts.keywords:
            cap["keywords"] = "|".join(opts.keywords)
        plan.append(cap)
    return plan


# ── the whole run ──

def process(src: str, work: str, opts: Options, log, stage) -> dict:
    """Edits src inside work/: the motion-graphics skill, or the reel-effects recipe if it can't run. Returns {output, metrics}."""
    if opts.engine == "motion-graphics":
        import director

        t_all = time.time()
        try:
            dur = probe_duration(src)
            res = director.run(src, work, opts, log, stage, dur)
            res["metrics"]["input_sec"] = round(dur, 2)
            res["metrics"]["output_sec"] = round(probe_duration(res["output"]), 2)
            res["metrics"]["total_sec"] = round(time.time() - t_all, 2)
            return res
        except Exception as e:  # never lose the customer's video: fall back to the effects recipe
            log(f"Motion-graphics edit didn't finish ({e.__class__.__name__}: {str(e)[:300]}); using the effects recipe.")
            res = process_effects(src, work, opts, log, stage)
            res["metrics"]["engine"] = "reel-effects"
            res["metrics"]["fallback"] = f"{e.__class__.__name__}: {str(e)[:200]}"
            return res
    res = process_effects(src, work, opts, log, stage)
    res["metrics"]["engine"] = "reel-effects"
    return res


def process_effects(src: str, work: str, opts: Options, log, stage) -> dict:
    """The reel-effects recipe on src inside work/. Returns {output, metrics}."""
    py = sys.executable
    env = dict(os.environ)
    metrics: dict = {"steps": {}}
    t_all = time.time()
    peak = 0
    cur = src
    dur_in = probe_duration(src)
    metrics["input_sec"] = round(dur_in, 2)

    if opts.trim_pauses:
        stage("trimming")
        t = time.time()
        trimmed = os.path.join(work, "take_trim.mp4")
        try:
            peak = max(peak, run_tracked([py, os.path.join(SCRIPTS, "trim.py"), cur, trimmed], log, cwd=SCRIPTS, env=env))
            cur = trimmed
        except JobError as e:
            if "no sound" in str(e).lower():
                log("No sound: skipping the pause trim.")
            else:
                raise
        metrics["steps"]["trim"] = round(time.time() - t, 2)
    dur = probe_duration(cur)
    metrics["output_sec"] = round(dur, 2)

    words: list[dict] = []
    needs_words = opts.captions_style != "none" or opts.edit != "captions" or any(isinstance(e, str) for e in opts.effects)
    if needs_words:
        stage("transcribing")
        t = time.time()
        try:
            peak = max(peak, run_tracked([py, os.path.join(SCRIPTS, "words.py"), cur], log, cwd=SCRIPTS, env=env))
            words = json.load(open(os.path.splitext(cur)[0] + ".words.json"))
        except JobError as e:
            log(f"No words found ({e}); captions skipped.")
        metrics["steps"]["transcribe"] = round(time.time() - t, 2)

    plan = None
    if opts.edit in ("ai", "light") and words:
        # The AI edit: Claude plans effects, caption style and grade from the words.
        stage("planning")
        t = time.time()
        import planner

        got = planner.plan_full_edit(words, dur, "full" if opts.edit == "ai" else "light", opts.name, log)
        metrics["steps"]["plan"] = round(time.time() - t, 2)
        if got:
            fx_plan, kw, style = got
            # Explicit choices win over the AI's: caption style, a grade, effects given with timing.
            if any(str(e).startswith("grade:") for e in opts.effects):
                fx_plan = [d for d in fx_plan if d["fx"] != "moody"]
                fx_plan.insert(0, {"fx": "moody", "start": 0.0, "end": round(dur, 2), "grade": next(str(e)[6:] for e in opts.effects if str(e).startswith("grade:"))})
            plan = fx_plan
            chosen = opts.captions_style if opts.captions_style != "auto" else (style or "shadow")
            metrics["captions_style"] = chosen
            if chosen != "none":
                cap = {"fx": "captions", "style": chosen}
                if kw or opts.keywords:
                    cap["keywords"] = "|".join((opts.keywords + kw)[:12])
                plan.append(cap)
        elif not opts.effects:
            # No planner: a sensible automatic set instead.
            opts.effects = ["pop-word", "lean-in", "slow-push"] + (["spotlight"] if opts.edit == "ai" else [])
    if plan is None:
        plan = place_effects(words, dur, opts)
    if opts.sfx is None:
        opts.sfx = False  # the house style: no sound effects
    if not words:
        plan = [d for d in plan if d["fx"] != "captions"]
    metrics["plan"] = plan
    out = os.path.join(work, "take_effects.mp4")
    if plan:
        stage("rendering")
        t = time.time()
        plan_path = os.path.join(work, "plan.json")
        json.dump({"effects": plan, "sfx": opts.sfx, "sfx_volume": -6}, open(plan_path, "w"))
        cmd = [py, os.path.join(SCRIPTS, "fx.py"), "--plan", plan_path, cur, out]
        if not opts.sfx:
            cmd.append("--no-sfx")
        peak = max(peak, run_tracked(cmd, log, cwd=SCRIPTS, env=env))
        metrics["steps"]["render"] = round(time.time() - t, 2)
    else:
        # Nothing to draw: the (trimmed) take is the result.
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", cur, "-c", "copy", "-movflags", "+faststart", out], check=True)
    metrics["total_sec"] = round(time.time() - t_all, 2)
    metrics["peak_mb"] = peak
    metrics["words"] = len(words)
    return {"output": out, "metrics": metrics}
