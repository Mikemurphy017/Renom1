"""
The full edit: Claude reads what the advisor said (word timings from words.py)
and writes an effect plan for the video, like the reel-effects skill's "full
edit" recipe, using only a brand-safe, compliance-safe set of effects. Every
effect's words come from the advisor's own words. The plan is checked here
before it's rendered: unknown effects, missing words, brand names, invented
metrics and overlapping big effects are dropped.

Needs ANTHROPIC_API_KEY. Without it (or if Claude fails) the caller falls back
to the automatic placement in pipeline.place_effects.
"""
from __future__ import annotations

import json
import os
import re

MODEL = os.environ.get("REEL_PLANNER_MODEL", "claude-opus-5-5")

# name -> (what it does, options, options that MUST be given: their built-in
# defaults carry sample text such as "Claude" or "55 EFFECTS")
CATALOG: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "pop-word": ("A huge bold word pops in, in clear space around the person", "text (1 word), color (hex)", ("text",)),
    "backdrop-word": ("A giant word drops in beside or below the head", "text (1 word), font (bold|serif)", ("text",)),
    "huge-strike": ("One huge serif word, then a red line crosses it out (for a myth or mistake)", "text (1 word)", ("text",)),
    "crayon-write": ("A red crayon writes a word, then underlines it", "text (1-2 words)", ("text",)),
    "led-sign": ("Lights drop, a glowing LED sign types itself behind the person", "text (1-3 short lines with |)", ("text",)),
    "lean-in": ("A fast punch-in zoom on one stressed word", "zoom (1.2-1.6)", ()),
    "punch-cut": ("A hard cut to a tighter shot, like a second camera angle, held for a line", "zoom (1.12-1.4), side (left|right|centre)", ()),
    "zoom-out": ("Starts close on the face and pulls back to the wide shot (a reveal, a new point)", "zoom (1.2-1.6), speed (seconds for the pull, 0.4-1.5)", ()),
    "drift": ("A slow steady zoom in or out over a longer stretch so the shot never sits still", "dir (in|out), zoom (1.06-1.2)", ()),
    "slow-push": ("A slow cinematic push-in with the background softening", "zoom (1.2-1.6)", ()),
    "spotlight": ("The room goes dark, the person stays lit; optional glowing word behind", "text (optional, 1 word)", ()),
    "locked-on": ("Corner brackets snap onto the face, camera follows", "text (short tag, optional)", ()),
    "swipe": ("A before/after slider sweeps across with a colour change", "grade (warm|cool|pop|bw)", ()),
    "dot-reveal": ("The shot builds out of glowing dots, then snaps to the picture", "", ()),
    "wave-trim": ("A voice waveform panel above the head; silence collapses", "", ()),
    "red-collage": ("Black and white person, giant red word behind, three short lines slam in", "text (1 word), lines (3 lines with |), tag (tiny label, 2-3 words, e.g. 'TAX TIP')", ("text", "lines")),
    "split-headline": ("A headline card slides down, the person moves to the bottom half", "text (2-3 headline lines with |), hl (one word from it to highlight), pill (tiny 2-3 word label)", ("text", "hl")),
    "headline-box": ("A punch-in with a two-line headline, second line in a white box", "text (2 lines with |)", ("text",)),
    "cover-star": ("The person becomes a magazine cover, title behind the head", "text (1-word title), lines (2-3 cover lines with |), issue (short, e.g. 'RETIREMENT ISSUE')", ("text", "lines", "issue")),
    "tape-label": ("A strip of yellow tape with a line lands on the chest", "text (3-6 words)", ("text",)),
    "todo": ("A checklist card beside the head ticks off as they talk", "title, text (3-4 items with |), ticks (video seconds with |, one per item)", ("text", "title")),
    "checklist": ("A task list under the chin: each step spins then ticks green", "title, text (3-4 steps 'step::short note' with |)", ("text", "title", "sub", "event")),
    "apple-toggles": ("A phone settings card flips switches on, one row at a time", "text (3-4 rows with |)", ("text",)),
    "timeline": ("A dark red film grade with an editing timeline and a title", "text (title, 1-2 words), sub (short line), chip (2-3 words)", ("text", "chip")),
    "tier-list": ("A tier list drops in and one item flies into S tier", "title (the question), item (the winner, 1-3 words), others (3-4 items with |)", ("title", "item")),
    "liquid-glass-graph": ("A glass card under the chin: a graph climbs while a number counts up", "text (label), from, to (numbers SAID in the video, e.g. 59%)", ("text", "to")),
    "select-resize": ("A selection box grabs a number above the head and drags it bigger", "text (a number SAID in the video)", ("text",)),
    "reject-stamp": ("A big red stamp slams on screen (for 'no', 'don't', a myth)", "text (1-2 words)", ("text",)),
    "countdown-flip": ("A 3-2-1 flip clock above the head", "from (3)", ()),
    "pause-point": ("Freezes the frame and points at the person with a hand-drawn arrow", "text (short label)", ("text",)),
    "the-bill": ("Prints lines like a receipt into the wall above the head", "text (3-4 short lines with |)", ("text",)),
    "lineup": ("Numbered tiles fan out in an arc above the head", "text (3-5 tile names with |)", ("text",)),
    "halftone-paper": ("A cream paper page: the person cut out bottom-right, their words build at the top", "keywords (2-3 words with |)", ()),
    "moody": ("A colour grade over a stretch (use once for the whole video if at all)", "grade (moody|warm|cool|pop|bw)", ()),
    # Renom's own, matched to the studio's reference reel:
    "duo-words": ("Two lines of bold words around the person, the second line in an accent colour", "text (2 short lines with |, 1-3 words each), font (bold|mono|serif), outline (true for outlined letters, e.g. the call to action)", ("text",)),
    "info-card": ("A clean dark card drops in beside or below the head: a small label, a title and up to three points", "label (1-2 words), title (up to 7 words), points (up to 3 with |, 2-5 words each)", ("title",)),
    "question-bar": ("A chat bar types a client's question, then the send button lights up", "text (the question as a client would ask it, up to 14 words, from what the advisor says)", ("text",)),
    "topic-chip": ("A small pill with an icon and a word pops in above the head: what this part is about", "text (1-2 words), icon (dollar|chart|house|shield|calendar|clock|idea|check|people)", ("text",)),
    "slider-panel": ("A dark panel: 2-3 sliders glide to numbers the advisor says, counting up", "title (1-3 words), text (rows 'label::value' with |, values SAID in the video, e.g. 'Years::10|Tax bracket::12%'), max (the slider's full scale)", ("text",)),
}
CAMERA = {"lean-in", "slow-push", "spotlight", "locked-on", "punch-cut", "zoom-out", "drift"}
# Effects that take over the whole frame: nothing else (camera or graphic) runs with them.
FRAME_FX = {"split-headline", "halftone-paper", "cover-star", "pause-point", "dot-reveal", "swipe", "timeline", "red-collage"}
OPTION_KEYS = {"label", "points", "icon", "accent", "outline", "max", "tag", "pill", "text", "lines", "hl", "issue", "title", "ticks", "sub", "event", "chip", "item", "others", "from", "to", "zoom", "color", "font", "grade", "keywords", "x", "y", "side", "dir", "speed"}
BANNED = re.compile(r"claude|anthropic|chatgpt|openai|gemini|instagram|tiktok|youtube|linkedin|followers?\b|\bviews?\b|subscribe|guarantee|risk[- ]free|\beffects\b|reels?\b", re.I)

# Every video gets one look, and an advisor's next video gets a different one. A look sets the colour, the
# caption style, the accent colour, which graphics lead, and how the camera moves.
LOOKS: dict[str, dict] = {
    "cinematic": {"grade": "moody", "captions": "shadow", "accent": "C8524A",
                  "feel": "dark and filmic, serious, confident; big serif and bold words, clean dark cards",
                  "favour": ["duo-words", "huge-strike", "info-card", "question-bar", "slow-push", "drift"],
                  "camera": ["slow-push", "punch-cut", "drift", "zoom-out"]},
    "bold": {"grade": "pop", "captions": "bold", "accent": "FFD31A",
             "feel": "high energy, punchy, bright yellow accents, fast cuts",
             "favour": ["pop-word", "reject-stamp", "select-resize", "tape-label", "lean-in", "headline-box"],
             "camera": ["lean-in", "punch-cut", "zoom-out", "punch-cut"]},
    "editorial": {"grade": "warm", "captions": "clean", "accent": "D4A64A",
                  "feel": "a warm magazine look: serif words, gold accents, handwritten touches",
                  "favour": ["crayon-write", "duo-words", "halftone-paper", "the-bill", "cover-star", "topic-chip"],
                  "camera": ["zoom-out", "slow-push", "drift", "punch-cut"]},
    "clean": {"grade": "bright", "captions": "pill", "accent": "2F80ED",
              "feel": "bright, modern and calm, like a polished app: tidy panels, checklists and numbers in blue",
              "favour": ["info-card", "checklist", "apple-toggles", "slider-panel", "liquid-glass-graph", "topic-chip", "question-bar"],
              "camera": ["punch-cut", "drift", "zoom-out", "lean-in"]},
    "film": {"grade": "film", "captions": "shadow", "accent": "E8833A",
             "feel": "teal and orange film colour, documentary feel, orange accents",
             "favour": ["backdrop-word", "split-headline", "tier-list", "lineup", "duo-words", "timeline"],
             "camera": ["zoom-out", "lean-in", "punch-cut", "slow-push"]},
    "mono": {"grade": "bw", "captions": "shadow", "accent": "E22222",
             "feel": "black and white with red accents: stark, dramatic, contrarian",
             "favour": ["red-collage", "huge-strike", "pop-word", "reject-stamp", "duo-words", "countdown-flip"],
             "camera": ["punch-cut", "lean-in", "punch-cut", "zoom-out"]},
    "natural": {"grade": "natural", "captions": "grey", "accent": "1F9D74",
                "feel": "natural and understated, trustworthy; few, well-chosen graphics, green accents",
                "favour": ["topic-chip", "info-card", "slider-panel", "duo-words", "todo", "question-bar"],
                "camera": ["drift", "punch-cut", "zoom-out", "slow-push"]},
}
ACCENT_KEY = {"info-card": "color", "question-bar": "color", "topic-chip": "color", "slider-panel": "color", "duo-words": "accent", "pop-word": "color"}


def choose_look(history: dict | None, rng) -> str:
    """A look this advisor hasn't had in their last few videos."""
    recent = [x for x in (history or {}).get("looks", []) if x in LOOKS][:3]
    pool = [k for k in LOOKS if k not in recent] or list(LOOKS)
    return rng.choice(pool)


SYSTEM = """You are a short-form video editor for financial advisors. You plan on-screen effects for one talking-head video, the way a skilled reel editor would, using only the effects listed. The advisor's credibility matters more than flash.

Rules:
- Use the advisor's own words. Every on-screen word or line comes from, or closely follows, what they say at that moment.
- Numbers: only ones they actually say. Never invent statistics, view counts, followers, returns or results.
- Compliance: no promises or guarantees, no performance claims, no product, platform or company names, no mention of AI or editing tools.
- Pace: fast and polished. Something changes every 2.5 to 4 seconds; each graphic lasts 1.2 to 2.5 seconds (a list or panel up to 4.5, halftone-paper up to 5), landing exactly on the spoken word. Never two graphics at the same time. The hook (first 1-2 seconds) gets a strong one.
- Camera: the framing changes every 3 to 6 seconds through the whole video, never sitting still for long. Mix punch-cut (a hard cut closer, like a second camera; alternate side left/right/centre), zoom-out (pull back to wide on a new point or after a punch), lean-in (fast punch on a stressed word), slow-push (a build), and drift (slow zoom over a long stretch). Camera moves can run at the same time as graphics, but never two camera moves at once and none during split-headline, halftone-paper, cover-star, red-collage, swipe, timeline, dot-reveal or pause-point.
- Graphics must never be hidden by the advisor: the renderer places every graphic in clear space around the person (beside the head, or in front of the chest with the captions below), so keep words short and panels compact. When the advisor answers a question a client asks, question-bar is a good opener. Use topic-chip when the topic shifts, info-card for a key idea with 2-3 points, slider-panel or liquid-glass-graph when they give numbers, checklist or apple-toggles for steps, tier-list for "the best option". End on the call to action with duo-words (outline true) or a headline.
- Variety matters: every video must feel different from the advisor's last ones. Follow this video's look (below), lead with its favoured graphics, and don't use an effect more than twice. Lists of steps → checklist, todo or apple-toggles. A comparison or "the best" → tier-list. A myth or mistake → huge-strike or reject-stamp. A number they say → select-resize or liquid-glass-graph. A big statement → pop-word, red-collage, split-headline, cover-star or headline-box.
- Leave the last 1 second clear. Captions are added separately: don't plan them.
- Keep text short and readable on a phone: words in ALL CAPS only where the effect is a big word.
- The colour grade and caption style are set by the look; don't plan them (no "moody" effect)."""


def catalog_text(level: str) -> str:
    rows = [f"- {k}: {d}. Options: {o or 'none'}" + (f". Required: {', '.join(r)}" if r else "") for k, (d, o, r) in CATALOG.items() if k != "moody"]
    pace = "Plan the full edit." if level == "full" else "Plan a light edit: only 3 to 5 effects in the whole video, the strongest moments."
    return "Effects you can use:\n" + "\n".join(rows) + "\n\n" + pace


def look_text(look: str, history: dict | None) -> str:
    L = LOOKS[look]
    t = (f"This video's look: {look}: {L['feel']}. Lead with these graphics where they fit what's said: {', '.join(L['favour'])}. "
         f"Favourite camera moves: {', '.join(dict.fromkeys(L['camera']))}.")
    used = [x for x in (history or {}).get("effects", []) if x in CATALOG and x not in CAMERA]
    if used:
        common = sorted(set(used), key=lambda x: -used.count(x))[:10]
        t += f" The advisor's recent videos already used: {', '.join(common)}. Use different graphics this time where you can (at most two of those)."
    return t


def ask_claude(words: list[dict], dur: float, level: str, name: str, look: str = "cinematic", history: dict | None = None) -> dict:
    import anthropic  # imported here so the worker runs without it when no key is set

    transcript = " ".join(f"[{w['s']:.1f}]{w['w']}" for w in words)
    prompt = (
        f"The video is {dur:.1f} seconds long. The advisor is {name or 'a financial advisor'}.\n"
        f"Transcript, each word with its start time in seconds:\n{transcript}\n\n{catalog_text(level)}\n\n{look_text(look, history)}\n\n"
        'Answer with JSON only: {"effects": [{"fx": "...", "start": 0.0, "end": 2.0, ...options}], "keywords": ["names and numbers to highlight in the captions"]}'
    )
    from pipeline import remaining

    client = anthropic.Anthropic(timeout=max(30.0, min(300.0, remaining())), max_retries=1)
    msg = client.messages.create(model=MODEL, max_tokens=4000, system=SYSTEM, messages=[{"role": "user", "content": prompt}])
    text = "".join(getattr(b, "text", "") for b in msg.content)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in the plan")
    return json.loads(m.group(0))


def clean_plan(raw: dict, dur: float, look: str = "cinematic", words: list[dict] | None = None, rng=None) -> tuple[list[dict], list[str], str | None]:
    """Keeps only what's safe and drawable: known effects, required words given, no brands or invented metrics, no overlaps."""
    out: list[dict] = []
    for e in raw.get("effects") or []:
        if not isinstance(e, dict):
            continue
        fx = str(e.get("fx", "")).lower().strip()
        if fx not in CATALOG:
            continue
        try:
            s, t = float(e.get("start", 0)), float(e.get("end", 0))
        except (TypeError, ValueError):
            continue
        if fx == "moody":
            s, t = 0.0, dur
        s, t = max(0.0, s), min(dur - (0 if fx == "moody" else 0.5), t)
        if t - s < 0.8 or (fx != "moody" and t - s > 7):
            continue
        d = {"fx": fx, "start": round(s, 2), "end": round(t, 2)}
        ok = True
        for k, v in e.items():
            if k in OPTION_KEYS and v not in (None, ""):
                v = str(v).strip()[:160]
                if BANNED.search(v):
                    ok = False
                d[k] = v
        _, _, required = CATALOG[fx]
        if not ok or any(not d.get(k) for k in required if k not in ("sub", "event")):
            continue
        # Defaults that carry sample text are always overridden (blank if Claude gave none).
        if fx == "topic-chip" and d.get("icon") not in ("dollar", "chart", "house", "shield", "calendar", "clock", "idea", "check", "people"):
            d["icon"] = "dollar"
        if fx == "duo-words" and d.get("font") not in (None, "bold", "mono", "serif"):
            d["font"] = "bold"
        if fx == "slider-panel" and not re.search(r"\d", d.get("text", "")):
            continue
        if fx == "red-collage":
            d.setdefault("tag", " ")
        if fx == "split-headline":
            d.setdefault("pill", " ")
        if fx == "checklist":
            d.setdefault("sub", d.get("title", ""))
            d.setdefault("event", "")
        out.append(d)
    out.sort(key=lambda d: d["start"])
    kind = lambda d: "frame" if d["fx"] in FRAME_FX else "camera" if d["fx"] in CAMERA else "graphic"
    clash = lambda a, b: not (a["start"] >= b["end"] or a["end"] <= b["start"]) and (kind(a) == kind(b) or "frame" in (kind(a), kind(b)))
    kept: list[dict] = []
    for d in out:
        if d["fx"] == "moody":
            continue  # the look sets the grade
        if any(clash(d, k) for k in kept):
            continue
        if sum(1 for k in kept if k["fx"] == d["fx"]) >= (3 if kind(d) == "camera" else 2):
            continue
        kept.append(d)
    L = LOOKS.get(look) or LOOKS["cinematic"]
    for d in kept:   # the look's accent colour on graphics that take one
        key = ACCENT_KEY.get(d["fx"])
        if key and not d.get(key):
            d[key] = L["accent"]
    kept += camera_pass(kept, words or [], dur, L, rng)
    order = lambda d: (0 if d["fx"] == "moody" else 1 if d["fx"] in CAMERA else 2, d["start"])
    kept.sort(key=order)
    kept.insert(0, {"fx": "moody", "start": 0.0, "end": round(dur, 2), "grade": L["grade"]})
    kw = [str(k)[:30] for k in (raw.get("keywords") or []) if isinstance(k, (str, int, float)) and not BANNED.search(str(k))][:12]
    return kept, kw, L["captions"]


def line_starts(words: list[dict]) -> list[float]:
    """When each spoken line starts: after a full stop, a comma pause or a gap."""
    out, prev = [], None
    for w in words:
        if prev is None or re.search(r"[.!?,;:]$", str(prev.get("w", ""))) or float(w["s"]) - float(prev.get("e", prev["s"])) > 0.3:
            out.append(float(w["s"]))
        prev = w
    return out


def camera_pass(plan: list[dict], words: list[dict], dur: float, L: dict, rng) -> list[dict]:
    """Fill every stretch where the camera would sit still for more than ~4.5 seconds with a move from the look,
    starting on a new line, so each video has its own rhythm of zooms in and out."""
    import random
    rng = rng or random.Random()
    busy = sorted([(d["start"], d["end"]) for d in plan if d["fx"] in CAMERA or d["fx"] in FRAME_FX])
    starts = line_starts(words) or [i * 3.5 for i in range(int(dur / 3.5) + 1)]
    added: list[dict] = []
    pool = list(L["camera"]); rng.shuffle(pool)
    t, n, side = 0.0, 0, rng.choice(["left", "right"])
    while t < dur - 2.0:
        nxt = next((b for b in busy if b[1] > t), None)
        if nxt and nxt[0] <= t + 0.1:
            t = nxt[1] + 0.05
            continue
        room_end = min(nxt[0] - 0.1 if nxt else dur - 1.0, dur - 1.0)
        cand = [x for x in starts if t <= x <= t + 2.5 and x < room_end - 1.2] or ([t] if room_end - t > 1.4 else [])
        if not cand:
            t = room_end + 0.2 if nxt else dur
            continue
        s0 = cand[0]
        fx = pool[n % len(pool)]; n += 1
        length = {"drift": rng.uniform(3.5, 5.5), "slow-push": rng.uniform(2.5, 4.0)}.get(fx, rng.uniform(1.6, 3.0))
        nxt_line = next((x for x in starts if x > s0 + 1.4), None)
        e0 = min(s0 + length, room_end, nxt_line + 0.05 if fx in ("punch-cut", "lean-in") and nxt_line and nxt_line < s0 + length else 1e9)
        if e0 - s0 < 1.2:
            t = s0 + 0.5
            continue
        d = {"fx": fx, "start": round(s0, 2), "end": round(e0, 2)}
        if fx == "punch-cut":
            d["zoom"] = round(rng.uniform(1.14, 1.32), 2); d["side"] = side; side = {"left": "right", "right": "centre", "centre": "left"}[side]
        elif fx == "zoom-out":
            d["zoom"] = round(rng.uniform(1.25, 1.45), 2); d["speed"] = round(rng.uniform(0.5, 1.1), 2)
        elif fx == "lean-in":
            d["zoom"] = round(rng.uniform(1.2, 1.4), 2)
        elif fx == "drift":
            d["dir"] = rng.choice(["in", "out"]); d["zoom"] = round(rng.uniform(1.07, 1.15), 2)
        elif fx == "slow-push":
            d["zoom"] = round(rng.uniform(1.2, 1.35), 2)
        added.append(d); busy.append((s0, e0)); busy.sort()
        t = e0 + rng.uniform(0.6, 2.2)   # a beat on the wide shot before the next move
    return added


def plan_full_edit(words: list[dict], dur: float, level: str, name: str, log, history: dict | None = None):
    """Returns (plan, keywords, caption style, look name), or None to fall back to automatic placement."""
    import random
    if not os.environ.get("ANTHROPIC_API_KEY") or len(words) < 6:
        return None
    rng = random.Random()
    look = choose_look(history, rng)
    try:
        raw = ask_claude(words, dur, level, name, look, history)
        plan, kw, style = clean_plan(raw, dur, look, words, rng)
        cams = sum(1 for d in plan if d["fx"] in CAMERA)
        log(f"Look '{look}': planned {len(plan)} effects ({len(raw.get('effects') or [])} proposed, {cams} camera moves), captions {style}.")
        return (plan, kw, style, look) if plan else None
    except Exception as e:  # never block the video on the planner
        log(f"Planner failed ({e.__class__.__name__}: {str(e)[:200]}); using automatic placement.")
        return None
