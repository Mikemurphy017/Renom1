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
CAMERA = {"lean-in", "slow-push", "spotlight", "locked-on"}
OPTION_KEYS = {"label", "points", "icon", "accent", "outline", "max", "tag", "pill", "text", "lines", "hl", "issue", "title", "ticks", "sub", "event", "chip", "item", "others", "from", "to", "zoom", "color", "font", "grade", "keywords", "x", "y"}
BANNED = re.compile(r"claude|anthropic|chatgpt|openai|gemini|instagram|tiktok|youtube|linkedin|followers?\b|views?\b|subscribe|guarantee|risk[- ]free|\beffects\b|reels?\b", re.I)

SYSTEM = """You are a short-form video editor for financial advisors. You plan on-screen effects for one talking-head video, the way a skilled reel editor would, using only the effects listed. The advisor's credibility matters more than flash.

Rules:
- Use the advisor's own words. Every on-screen word or line comes from, or closely follows, what they say at that moment.
- Numbers: only ones they actually say. Never invent statistics, view counts, followers, returns or results.
- Compliance: no promises or guarantees, no performance claims, no product, platform or company names, no mention of AI or editing tools.
- House style (from the reference reel the studio chose): fast and polished. Something changes every 2.5 to 4 seconds; each effect lasts 1.2 to 2.5 seconds (a list or panel up to 4.5, halftone-paper up to 5), landing exactly on the spoken word. Nothing on screen stays the same for more than about 4 seconds. Never two big effects at the same time. The hook (first 1-2 seconds) gets a strong one, usually big words.
- Graphics must never be hidden by the advisor: the renderer places every graphic in clear space around the person (beside the head, or in front of the chest with the captions below), so keep words short and panels compact. Favour bold words (duo-words, pop-word, backdrop-word, huge-strike, crayon-write) and quick punch-ins (lean-in) between them. When the advisor answers a question a client asks, open with question-bar. Use topic-chip when the topic shifts, info-card for a key idea with 2-3 points, slider-panel or liquid-glass-graph when they give numbers, checklist or apple-toggles for steps, tier-list for "the best option". End on the call to action with duo-words (outline true) or a headline.
- Mix them up: don't repeat an effect more than twice. Lists of steps → checklist, todo or apple-toggles. A comparison or "the best" → tier-list. A myth or mistake → huge-strike or reject-stamp. A number they say → select-resize or liquid-glass-graph. A big statement → pop-word, red-collage, split-headline, cover-star or headline-box. Emphasis → lean-in.
- Leave the last 1 second clear. Captions are added separately: don't plan them.
- Keep text short and readable on a phone: words in ALL CAPS only where the effect is a big word.
- Also choose the caption style for the whole video. The house style is "shadow" (plain white heavy words with a soft shadow, 1-3 words, one key word on a brick-red box): use it unless the video clearly calls for another. Others: "clean" (white words, key words in gold serif italic), "bold" (one big word at a time), "pill" (short phrases on a dark pill), "grey" (small subtle subtitles). And a colour grade for the whole video: the house look is "moody" (warm, soft highlights, lifted blacks, gentle vignette); "warm", "cool", "pop", "bw" or "none" if the footage needs it."""


def catalog_text(level: str) -> str:
    rows = [f"- {k}: {d}. Options: {o or 'none'}" + (f". Required: {', '.join(r)}" if r else "") for k, (d, o, r) in CATALOG.items()]
    pace = "Plan the full edit." if level == "full" else "Plan a light edit: only 3 to 5 effects in the whole video, the strongest moments."
    return "Effects you can use:\n" + "\n".join(rows) + "\n\n" + pace


def ask_claude(words: list[dict], dur: float, level: str, name: str) -> dict:
    import anthropic  # imported here so the worker runs without it when no key is set

    transcript = " ".join(f"[{w['s']:.1f}]{w['w']}" for w in words)
    prompt = (
        f"The video is {dur:.1f} seconds long. The advisor is {name or 'a financial advisor'}.\n"
        f"Transcript, each word with its start time in seconds:\n{transcript}\n\n{catalog_text(level)}\n\n"
        'Answer with JSON only: {"captions": "shadow|clean|bold|pill|grey", "grade": "moody|warm|cool|pop|bw|none", '
        '"effects": [{"fx": "...", "start": 0.0, "end": 2.0, ...options}], "keywords": ["names and numbers to highlight in the captions"]}'
    )
    client = anthropic.Anthropic()
    msg = client.messages.create(model=MODEL, max_tokens=4000, system=SYSTEM, messages=[{"role": "user", "content": prompt}])
    text = "".join(getattr(b, "text", "") for b in msg.content)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in the plan")
    return json.loads(m.group(0))


def clean_plan(raw: dict, dur: float) -> tuple[list[dict], list[str], str | None]:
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
    kept: list[dict] = []
    for d in out:
        if d["fx"] != "moody" and any(k["fx"] != "moody" and not (d["start"] >= k["end"] or d["end"] <= k["start"]) for k in kept):
            continue
        if sum(1 for k in kept if k["fx"] == d["fx"]) >= 2:
            continue
        kept.append(d)
    order = lambda d: (0 if d["fx"] == "moody" else 1 if d["fx"] in CAMERA else 2, d["start"])
    kept.sort(key=order)
    grade = str(raw.get("grade") or "").lower()
    if grade in ("warm", "cool", "pop", "moody", "bw") and not any(d["fx"] == "moody" for d in kept):
        kept.insert(0, {"fx": "moody", "start": 0.0, "end": round(dur, 2), "grade": grade})
    kw = [str(k)[:30] for k in (raw.get("keywords") or []) if isinstance(k, (str, int, float)) and not BANNED.search(str(k))][:12]
    style = str(raw.get("captions") or "").lower()
    return kept, kw, style if style in ("shadow", "clean", "bold", "pill", "grey") else None


def plan_full_edit(words: list[dict], dur: float, level: str, name: str, log) -> tuple[list[dict], list[str], str | None] | None:
    if not os.environ.get("ANTHROPIC_API_KEY") or len(words) < 6:
        return None
    try:
        raw = ask_claude(words, dur, level, name)
        plan, kw, style = clean_plan(raw, dur)
        log(f"Planned {len(plan)} effects ({len(raw.get('effects') or [])} proposed), captions {style}.")
        return (plan, kw, style) if plan else None
    except Exception as e:  # never block the video on the planner
        log(f"Planner failed ({e.__class__.__name__}: {str(e)[:200]}); using automatic placement.")
        return None
