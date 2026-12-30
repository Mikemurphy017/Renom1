"""
The processing recipe Renom runs on every recorded take, built on the vendored
reel-effects scripts (vendor/reel-effects, MIT): cut the pauses, find the words,
then render captions and any chosen effects in one pass.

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
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field

VENDOR = os.environ.get("REEL_EFFECTS_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "reel-effects"))
SCRIPTS = os.path.join(VENDOR, "scripts")

CAPTION_STYLES = ("auto", "shadow", "clean", "bold", "pill", "grey", "none")
EDIT_LEVELS = ("ai", "light", "captions")
# A clip from a long recording (seconds, before pauses are cut).
MIN_CLIP, MAX_CLIP = 5.0, 180.0
GRADES = ("warm", "cool", "pop", "bw", "moody", "film", "bright", "natural")

# Effects an advisor can pick. Each is placed from the words on its own.
AUTO_EFFECTS = ("pop-word", "lean-in", "slow-push", "spotlight", "grade")
# Effects that may be given with explicit timing (API callers). Never logo-link.
EXPLICIT_OK = {"punch-cut", "zoom-out", "drift", "duo-words", "info-card", "question-bar", "topic-chip", "slider-panel", "pop-word", "lean-in", "slow-push", "spotlight", "moody", "backdrop-word", "tape-label", "headline-box", "led-sign", "huge-strike", "crayon-write", "reject-stamp", "countdown-flip", "select-resize"}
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
    # The advisor's recent edits, newest first, so this one looks different: {"looks": [...], "effects": [...]}.
    history: dict = field(default_factory=dict)
    # A clip cut from a long recording: only this range (seconds) is edited.
    clip_start: float | None = None
    clip_end: float | None = None
    # "9:16": deliver a vertical short, reframed around the speaker. Default: the source's shape.
    aspect: str = "source"
    # Opt in to transcript-led Motion 19 cards instead of a generative edit.
    motion19: bool = False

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
        h = raw.get("history") if isinstance(raw.get("history"), dict) else {}
        clip = lambda xs, n: [str(x)[:30].lower() for x in (xs if isinstance(xs, list) else []) if isinstance(x, str)][:n]
        history = {"looks": clip(h.get("looks"), 10), "effects": clip(h.get("effects"), 60)}
        clip_start = clip_end = None
        if raw.get("clip") is not None:
            c = raw.get("clip")
            try:
                clip_start, clip_end = float(c[0]), float(c[1])
            except (TypeError, ValueError, IndexError, KeyError):
                raise JobError("clip must be [start, end] in seconds")
            if clip_start < 0 or clip_end - clip_start < MIN_CLIP or clip_end - clip_start > MAX_CLIP:
                raise JobError(f"a clip must run {MIN_CLIP:g} to {MAX_CLIP:g} seconds")
        aspect = str(raw.get("aspect") or "source")
        if aspect not in ("source", "9:16"):
            raise JobError("aspect must be source or 9:16")
        motion19 = raw.get("motion19") is True and edit != "captions" and all(str(e).startswith("grade:") for e in effects)
        return Options(style, bool(raw.get("trim_pauses", True)), effects, kw, None if sfx is None else bool(sfx), edit, str(raw.get("name") or "")[:80], history, clip_start, clip_end, aspect, motion19)


# ── Time limits ──
# A job may run JOB_LIMIT_SEC in all; the editing (render) step EDIT_LIMIT_SEC and
# any other step STEP_LIMIT_SEC, never past the job's own deadline. A step that runs
# over is killed and the job fails with an error instead of spinning forever.
JOB_LIMIT_SEC = float(os.environ.get("JOB_LIMIT_SEC", "3600"))
EDIT_LIMIT_SEC = float(os.environ.get("EDIT_LIMIT_SEC", "1800"))
STEP_LIMIT_SEC = float(os.environ.get("STEP_LIMIT_SEC", "900"))

_job = threading.local()  # per job thread: its deadline and the step running now
_running: dict[int, subprocess.Popen] = {}  # thread id -> running step, so a watchdog can stop it


class JobTimeout(JobError):
    pass


def start_clock(limit: float | None = None) -> None:
    """Starts the current job's clock (called at the start of process)."""
    _job.deadline = time.time() + (limit or JOB_LIMIT_SEC)


def remaining() -> float:
    return getattr(_job, "deadline", time.time() + JOB_LIMIT_SEC) - time.time()


def check_time(what: str) -> None:
    """Fails the job before a step starts when its time is already up."""
    if remaining() <= 0:
        raise JobTimeout(f"The video took too long to finish (over {JOB_LIMIT_SEC / 60:.0f} minutes) and was stopped before {what}.")


def stop_thread(ident: int) -> bool:
    """Kills the step a job thread is running now (and everything it started). Used by the watchdog."""
    p = _running.get(ident)
    if not p or p.poll() is not None:
        return False
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        p.kill()
    return True


def group_rss_mb(pgid: int) -> int:
    """Memory (MB) in use by a step and everything it started (its ffmpeg processes too)."""
    total = 0
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/stat") as f:
                fields = f.read().rsplit(")", 1)[1].split()
            if int(fields[2]) != pgid:  # field 5: process group
                continue
            with open(f"/proc/{pid}/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        total += int(line.split()[1])
                        break
        except (OSError, IndexError, ValueError):
            continue
    return total // 1024


def _name(cmd: list[str]) -> str:
    return " ".join(os.path.basename(c) for c in cmd[1:3]) if len(cmd) > 1 else os.path.basename(cmd[0])


def run_tracked(cmd: list[str], log, cwd: str | None = None, env: dict | None = None, limit: float | None = None) -> int:
    """Runs a step with a time limit and returns its peak memory (MB), read from /proc while it runs.

    Output goes to a file, not a pipe: a step that prints more than a pipe holds
    would otherwise block on the write while we wait for it to exit, forever."""
    name = _name(cmd)
    budget = min(limit or STEP_LIMIT_SEC, max(1.0, remaining()))
    check_time(name)
    log(f"step {name}: started (time limit {budget / 60:.0f} min)")
    t0 = time.time()
    out_path = os.path.join(cwd or ".", f".step-{os.getpid()}-{threading.get_ident()}-{int(t0 * 1000)}.log")
    if cwd is None or not os.access(cwd, os.W_OK):
        import tempfile
        out_path = os.path.join(tempfile.gettempdir(), os.path.basename(out_path))
    with open(out_path, "w+") as out_f:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out_f, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        _running[threading.get_ident()] = p
        peak = 0
        timed_out = False
        tick = 0
        try:
            while p.poll() is None:
                if tick % 4 == 0:  # about once a second
                    peak = max(peak, group_rss_mb(p.pid))
                tick += 1
                if time.time() - t0 > budget:
                    timed_out = True
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except OSError:
                        p.kill()
                    p.wait()
                    break
                time.sleep(0.25)
        finally:
            _running.pop(threading.get_ident(), None)
        out_f.seek(0)
        out = out_f.read()[-20000:]
    try:
        os.remove(out_path)
    except OSError:
        pass
    took = time.time() - t0
    for line in out.splitlines()[-20:]:
        log(line)
    log(f"step {name}: {'stopped' if timed_out else 'finished'} after {took:.0f}s, peak {peak} MB, exit {p.returncode}")
    if timed_out:
        raise JobTimeout(f"The video took too long to finish ({name} ran over {budget / 60:.0f} minutes) and was stopped.")
    if p.returncode in (-signal.SIGKILL, 137):
        raise JobError(f"{name} was stopped, most likely because the worker ran out of memory (peak {peak} MB).")
    if p.returncode != 0:
        raise JobError(f"{name} failed: {out.strip().splitlines()[-1] if out.strip() else p.returncode}")
    return peak


def _run(cmd: list[str], limit: float | None = None, **kw) -> subprocess.CompletedProcess:
    """A short ffmpeg/ffprobe call with a time limit (raises JobTimeout instead of hanging)."""
    budget = min(limit or STEP_LIMIT_SEC, max(1.0, remaining()))
    try:
        return subprocess.run(cmd, timeout=budget, **kw)
    except subprocess.TimeoutExpired:
        raise JobTimeout(f"The video took too long to finish ({_name(cmd)} ran over {budget / 60:.0f} minutes) and was stopped.")


def cut_range(src: str, start: float, end: float, dst: str) -> str:
    """The clip's range, re-encoded so it starts exactly on its first word (not the nearest keyframe)."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, start):.3f}", "-i", src, "-t", f"{end - start:.3f}",
           "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", dst]
    p = _run(cmd, capture_output=True, text=True)
    if p.returncode != 0 or not os.path.exists(dst):
        raise JobError(f"Couldn't cut the clip: {(p.stderr or '').strip()[-200:]}")
    return dst


def probe_size(src: str) -> tuple[int, int]:
    out = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:stream_side_data=rotation",
                          "-of", "json", src], capture_output=True, text=True).stdout
    st = (json.loads(out or "{}").get("streams") or [{}])[0]
    w, h = int(st.get("width") or 0), int(st.get("height") or 0)
    rot = next((abs(int(d.get("rotation", 0))) for d in st.get("side_data_list") or [] if "rotation" in d), 0)
    return (h, w) if rot in (90, 270) else (w, h)


def vertical(src: str, dst: str) -> str:
    """A centred 9:16 crop at 1080x1920 when the footage is wider than that; otherwise src as it is."""
    w, h = probe_size(src)
    if not w or not h or h >= w * 1.7:
        return src
    vf = "crop='min(iw,ih*9/16)':'min(ih,iw*16/9)',scale=1080:1920:flags=lanczos,setsar=1"
    p = _run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", dst], capture_output=True, text=True)
    return dst if p.returncode == 0 and os.path.exists(dst) else src


def probe_duration(src: str) -> float:
    out = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", src], capture_output=True, text=True, check=True).stdout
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

def use_motion_graphics(opts: Options, words: list[dict]) -> bool:
    """The AI edit uses the motion-graphics engine unless the advisor picked effects by hand."""
    if opts.edit not in ("ai", "light") or not words or os.environ.get("REEL_ENGINE", "motion-graphics") == "effects":
        return False
    if any(not str(e).startswith("grade") for e in opts.effects):
        return False
    if not opts.motion19 and not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    import mograph_engine

    return mograph_engine.available()


def process(src: str, work: str, opts: Options, log, stage) -> dict:
    """Runs the recipe on src inside work/. Returns {output, metrics}."""
    py = sys.executable
    env = dict(os.environ)
    metrics: dict = {"steps": {}}
    t_all = time.time()
    start_clock()
    peak = 0
    cur = src
    dur_in = probe_duration(src)
    metrics["input_sec"] = round(dur_in, 2)

    if opts.clip_start is not None and opts.clip_end is not None:
        # One clip of a long recording: cut its range out first, then edit it like any take.
        stage("trimming")
        t = time.time()
        if opts.clip_start >= dur_in:
            raise JobError("The clip starts after the end of the recording.")
        cur = cut_range(cur, opts.clip_start, min(opts.clip_end, dur_in), os.path.join(work, "take_clip.mp4"))
        metrics["clip"] = [round(opts.clip_start, 2), round(min(opts.clip_end, dur_in), 2)]
        metrics["steps"]["clip"] = round(time.time() - t, 2)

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
            metrics["captions_missing"] = str(e)[:200]  # shown to admins: a captioned video went out without captions
        metrics["steps"]["transcribe"] = round(time.time() - t, 2)

    out = os.path.join(work, "take_effects.mp4")
    if opts.edit == "captions" and words and opts.captions_style != "none" and not opts.effects \
            and os.environ.get("REEL_ENGINE", "motion-graphics") != "effects":
        # Captions only: the same caption engine as the full edit, so every video's captions look alike.
        stage("captioning")
        t = time.time()
        try:
            import mograph_engine

            if mograph_engine.available():
                got = mograph_engine.captions_only(cur, words, work, opts.captions_style, out, log, run_tracked, opts.aspect, opts.keywords, EDIT_LIMIT_SEC)
                peak = max(peak, got.pop("peak_mb", 0))
                metrics.update(got)
                metrics["steps"]["render"] = round(time.time() - t, 2)
                metrics["captions_style"] = opts.captions_style
                metrics["total_sec"] = round(time.time() - t_all, 2)
                metrics["peak_mb"] = peak
                metrics["words"] = len(words)
                return {"output": out, "metrics": metrics}
        except Exception as e:  # noqa: BLE001 - any failure falls back to the effects engine's captions
            if isinstance(e, JobTimeout) and remaining() < 300:
                raise
            log(f"Caption engine failed ({type(e).__name__}: {str(e)[:200]}); using the effects engine.")
            metrics["fallback"] = f"{type(e).__name__}: {str(e)[:200]}"
    if use_motion_graphics(opts, words):
        # The motion-graphics engine first; on any failure, the reel-effects engine below.
        stage("planning")
        t = time.time()
        try:
            import mograph_engine

            grade = next((str(e).split(":", 1)[1] if ":" in str(e) else "warm" for e in opts.effects if str(e).startswith("grade")), None)
            src_mg = mograph_engine.grade_footage(cur, grade, work, SCRIPTS) if grade in GRADES else cur
            got = mograph_engine.edit(src_mg, words, dur, work, opts.name, opts.history, opts.captions_style, out, log, run_tracked,
                                      "full" if opts.edit == "ai" else "light", opts.aspect, stage, EDIT_LIMIT_SEC, opts.keywords,
                                      motion19=opts.motion19)
            peak = max(peak, got.pop("peak_mb", 0))
            metrics.update(got)
            metrics["steps"]["render"] = round(time.time() - t, 2)
            metrics["captions_style"] = opts.captions_style
            metrics["total_sec"] = round(time.time() - t_all, 2)
            metrics["peak_mb"] = peak
            metrics["words"] = len(words)
            return {"output": out, "metrics": metrics}
        except Exception as e:  # noqa: BLE001 - any failure falls back to the other engine
            if isinstance(e, JobTimeout) and remaining() < 300:
                raise  # no time left for the other engine either
            log(f"Motion graphics failed ({type(e).__name__}: {str(e)[:200]}); using the effects engine.")
            metrics["fallback"] = f"{type(e).__name__}: {str(e)[:200]}"

    if opts.aspect == "9:16":
        # The effects engine keeps the frame it's given: make it vertical first.
        cur = vertical(cur, os.path.join(work, "take_vertical.mp4"))
        metrics["aspect"] = "9:16"

    plan = None
    # On a Motion 19 failure, keep the requested grade and captions without
    # substituting unrelated effects or sending the transcript to a model.
    if opts.edit in ("ai", "light") and words and not opts.motion19:
        # The AI edit: Claude plans effects, caption style and grade from the words.
        stage("planning")
        t = time.time()
        import planner

        got = planner.plan_full_edit(words, dur, "full" if opts.edit == "ai" else "light", opts.name, log, opts.history)
        metrics["steps"]["plan"] = round(time.time() - t, 2)
        if got:
            fx_plan, kw, style, look = got
            metrics["look"] = look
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
    if plan:
        stage("rendering")
        t = time.time()
        plan_path = os.path.join(work, "plan.json")
        json.dump({"effects": plan, "sfx": opts.sfx, "sfx_volume": -6}, open(plan_path, "w"))
        cmd = [py, os.path.join(SCRIPTS, "fx.py"), "--plan", plan_path, cur, out]
        if not opts.sfx:
            cmd.append("--no-sfx")
        peak = max(peak, run_tracked(cmd, log, cwd=SCRIPTS, env=env, limit=EDIT_LIMIT_SEC))
        metrics["steps"]["render"] = round(time.time() - t, 2)
    else:
        # Nothing to draw: the (trimmed) take is the result.
        _run(["ffmpeg", "-v", "error", "-y", "-i", cur, "-c", "copy", "-movflags", "+faststart", out], check=True)
    metrics["total_sec"] = round(time.time() - t_all, 2)
    metrics["peak_mb"] = peak
    metrics["words"] = len(words)
    return {"output": out, "metrics": metrics}
