"""#01 Karaoke captions for a whole finished video, from the worker's own word timestamps.

This module only READS what the existing pipeline already wrote; it never changes it:
  - the words: `<take>.words.json` ([{w, s, e}], from words.py) or the motion-graphics copy
    `mg.words.json` ({"words": [{word, start, end}]}), both timed to the take that was edited;
  - the edit decision list `<output>.edl.json` written by the motion-graphics renderer, whose
    `cuts_source_s` says which stretches of that take were cut out of the finished video.

Word times are moved onto the finished video's timeline (cut words are dropped), grouped into
short phrases, and passed to the karaoke page as one long graphic. Phrases are left out where the
edit already has graphics in the caption band, or where a scene asks for captions to be hidden.

Karaoke is a second caption system: it must only be used on a video rendered WITHOUT the house
captions (captions style "none"), so the two never stack. `plan()` refuses otherwise.
"""
from __future__ import annotations

import glob
import json
import os
import re

MAX_WORDS = 3        # words per phrase: short, punchy Reels pacing
MAX_PHRASE_S = 1.8   # a phrase never stays longer than this
GAP_S = 0.45         # a pause this long starts a new phrase
END_PUNCT = re.compile(r"[.!?;:]$|,$")


class KaraokeError(RuntimeError):
    pass


# -- reading what the pipeline wrote ------------------------------------------------------------

def _norm(words) -> list[dict]:
    out = []
    for w in words or []:
        if not isinstance(w, dict):
            continue
        text = w.get("w", w.get("word"))
        s, e = w.get("s", w.get("start")), w.get("e", w.get("end"))
        try:
            s, e = float(s), float(e)
        except (TypeError, ValueError):
            continue
        text = str(text or "").strip()
        if text and e >= s >= 0:
            out.append({"w": text, "s": s, "e": e})
    out.sort(key=lambda w: w["s"])
    return out


def read_words(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return _norm(data.get("words") if isinstance(data, dict) else data)


def find_words(work: str) -> str | None:
    """The word file for the take the editor used: the motion-graphics copy if there is one,
    else the newest `*.words.json` in the job folder."""
    mg = os.path.join(work, "mg.words.json")
    if os.path.isfile(mg):
        return mg
    found = sorted(glob.glob(os.path.join(work, "*.words.json")), key=os.path.getmtime)
    return found[-1] if found else None


def read_edl(output: str) -> dict | None:
    p = os.path.splitext(output)[0] + ".edl.json"
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


# -- timeline -----------------------------------------------------------------------------------

def _merge(cuts) -> list[tuple[float, float]]:
    cs = sorted((max(0.0, float(a)), float(b)) for a, b in cuts or [] if float(b) - float(a) > 0.02)
    merged: list[tuple[float, float]] = []
    for a, b in cs:
        if merged and a <= merged[-1][1] + 0.01:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return merged


def output_time(t: float, cuts) -> float:
    """A time on the edited take, as a time on the finished video (cut stretches removed)."""
    removed = 0.0
    for a, b in _merge(cuts):
        if t <= a:
            break
        removed += min(t, b) - a
    return t - removed


def to_output(words: list[dict], cuts) -> list[dict]:
    """Move word times from the edited take onto the finished video, the same way the editor's
    own time map does: time inside a cut is removed, words whose middle falls in a cut are dropped."""
    cuts = _merge(cuts)

    def out(t: float) -> float:
        return output_time(t, cuts)

    res = []
    for w in words:
        mid = (w["s"] + w["e"]) / 2
        if any(a < mid < b for a, b in cuts):
            continue
        s, e = out(w["s"]), out(w["e"])
        res.append({"w": w["w"], "s": round(s, 3), "e": round(max(e, s + 0.05), 3)})
    return res


def phrases(words: list[dict]) -> list[list[dict]]:
    groups: list[list[dict]] = []
    for w in words:
        g = groups[-1] if groups else None
        if (g is None or len(g) >= MAX_WORDS or w["s"] - g[-1]["e"] > GAP_S
                or w["e"] - g[0]["s"] > MAX_PHRASE_S or END_PUNCT.search(g[-1]["w"])):
            groups.append([w])
        else:
            g.append(w)
    return groups


def blocked_spans(edl: dict | None, band: tuple[float, float] | None = None) -> list[tuple[float, float]]:
    """Output-time ranges where karaoke must not show: scenes that hide captions, and graphics
    whose box overlaps the caption band (y range in output pixels)."""
    spans = []
    for sc in (edl or {}).get("scenes", []):
        try:
            a, b = float(sc["output_start_s"]), float(sc["output_end_s"])
        except (KeyError, TypeError, ValueError):
            continue
        if sc.get("caption_behavior") == "hide":
            spans.append((a, b))
            continue
        box = ((sc.get("placement") or {}).get("box_px")) or None
        if band and box and sc.get("layout") != "talking_head" and len(box) == 4:
            y0, y1 = float(box[1]), float(box[1]) + float(box[3])
            if y0 < band[1] and y1 > band[0]:
                spans.append((a, b))
    return spans


def drop_blocked(groups: list[list[dict]], spans) -> list[list[dict]]:
    return [g for g in groups if not any(g[0]["s"] < b and g[-1]["e"] > a for a, b in spans)]


# -- the job ------------------------------------------------------------------------------------

def plan(output: str, work: str, video_duration: float, video_size: tuple[int, int],
         captions_style: str = "none", params: dict | None = None,
         avoid: list[tuple[float, float]] | None = None) -> dict | None:
    """The Motion Pack spec for karaoke captions over the finished `output`, or None when there
    is nothing to caption. `avoid`: extra output-time ranges to leave clear (other Motion Pack
    graphics on the same video). Raises KaraokeError if the house captions are on."""
    if captions_style not in ("none", "", None):
        raise KaraokeError("karaoke needs the house captions turned off (captions style 'none')")
    wp = find_words(work)
    if not wp:
        return None
    edl = read_edl(output)
    words = to_output(read_words(wp), (edl or {}).get("cuts_source_s"))
    words = [w for w in words if w["s"] < video_duration - 0.05]
    if not words:
        return None
    # Caption band on the finished frame, for the overlap check: where the page puts its line.
    vw, vh = video_size
    cy = vh * (0.64 if vh > vw * 1.2 else 0.74)
    band = (cy - vh * 0.12, cy + vh * 0.12)
    groups = drop_blocked(phrases(words), blocked_spans(edl, band) + list(avoid or []))
    if not groups:
        return None
    flat = [dict(w, g=i) for i, g in enumerate(groups) for w in g]
    return {"template": "karaoke-captions", "start": 0.0, "duration": round(video_duration, 3),
            "params": {**(params or {}), "words": flat}}
