"""Pick Motion 19 cards from the worker's post-trim, word-timed captions.

An isolated figure can change the meaning of financial advice. Only feature a
single, explicitly measured value whose *whole* phrase fits the card. A topic
can stand alone. No estimates, arithmetic, charts or invented endpoints.
"""
from __future__ import annotations

import math
import re

from planner import BANNED

MAX_CUES = 24


def caption_words(words: list[dict]) -> list[dict]:
    """Whisper can split $2,500 into '$2' and ',500'. Rejoin numeric
    continuations for both the captions and the independent figure check."""
    joined = []
    for word in words:
        token = word["w"].strip()
        last = joined[-1] if joined else None
        if (last and 0 <= word["s"] - last["e"] <= 0.25
                and re.fullmatch(r"[+−-]?[$£€]?\d+(?:,\d{3})*", last["w"])
                and re.fullmatch(r"(?:,\d{3})+(?:\.\d+)?%?[.,!?]?|\.\d+%?[.,!?]?|%[.,!?]?", token)):
            last.update(w=last["w"] + token, e=word["e"])
        else:
            joined.append({**word, "w": token})
    return joined


_UNSAFE = re.compile(
    r"[@#]|https?://|\w\.[a-z]|\b(?:riskless|no risk|promise\w*|guarant\w*|"
    r"testimonials?|ssn|social security number|account number|phone number|cfp)\b", re.I)
# Leave hypothetical, conditional and promotional statements to the speaker.
_CAVEAT = re.compile(
    r"\?|n['’]t\b|['’]ll\b|\b(?:if|unless|except|not|never|imagine|suppose|example|"
    r"hypothetical\w*|assum\w*|scenario|could|might|would|will|may|can|expect\w*|"
    r"projected|projection|returns?|profit\w*|performance|earn\w*|yields?|double|triple)\b", re.I)
_PRODUCT = r"401\(k\)|403\(b\)|457\(b\)|529 plans?|W-2"
_WORD = rf"(?:[a-z]+(?:[-'’][a-z]+)*|{_PRODUCT})"
_PHRASE = re.compile(rf"{_WORD}(?: {_WORD})*", re.I)
_TOPIC = re.compile(
    rf"(?<![\w'-])(?:{_PRODUCT}|Roth (?:IRAs?|conversions?)|traditional IRAs?|IRAs?|"
    r"emergency (?:funds?|savings)|retirement(?: planning| savings| income)?|"
    r"social security|medicare|cash flow|tax (?:brackets?|planning|rates?|loss harvesting)|"
    r"capital gains|income tax|estate planning|life insurance|asset allocation|compound interest|"
    r"college savings|interest rates?|credit (?:cards?|scores?)|student loans?|"
    r"mortgages?|budgets?|budgeting|debt|inflation|diversification|pensions?|beneficiaries)(?![\w'-])", re.I)
_STEP = re.compile(
    r"(?:^|(?<=[,;:]) )(?P<label>step (?:one|two|three|four|five|[1-9])|"
    r"first|second|third|fourth|fifth|next|finally)[:,]? "
    r"(?=(?:add|ask|avoid|build|calculate|check|choose|compare|consider|create|decide|"
    r"estimate|find|gather|get|identify|keep|list|make|open|pay|plan|put|read|"
    r"reduce|review|save|set|start|take|talk|track|update|write)\b)", re.I)

_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_SPOKEN = (r"zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
           r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
           r"(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[ -](?:one|two|three|four|five|six|seven|eight|nine))?")
_OTHER_NUMBER = re.compile(rf"\b(?:{_SPOKEN}|hundred|thousand|million|billion|point)\b", re.I)
_VAGUE = {"it", "it's", "they", "that", "that's", "this", "there", "there's", "here", "here's"}
_MEASURE = re.compile(
    r"(?<!\S)(?:(?:about|around|roughly|almost|approximately|nearly|at least|at most|"
    r"up to|more than|less than|over|under|as much as) )?"
    r"(?P<value>(?:(?:minus|negative|positive|plus) |[+−-] ?)?"
    rf"(?:[$£€] ?[+−-]?{_NUMBER}(?: ?(?:million|billion|thousand|[kmb]))?|"
    rf"{_NUMBER} ?%|(?:{_NUMBER}|{_SPOKEN}) (?:percent(?:age points?)?|basis points?|days?|weeks?|months?|years?|"
    r"(?:(?:thousand|million|billion) )?(?:dollars?|euros?|pounds?))))(?= |$)", re.I)


def _phrases(line, keywords):
    """Yield kind, source label, display text and anchor character offset."""
    if BANNED.search(line) or _UNSAFE.search(line):
        return
    caveat = _CAVEAT.search(line)
    if not caveat:
        steps = list(_STEP.finditer(line))
        if steps:
            for i, step in enumerate(steps):
                stop = steps[i + 1].start() if i + 1 < len(steps) else len(line)
                action = line[step.end():stop].rstrip(",;:")
                if len(action) <= 32 and _PHRASE.fullmatch(_MEASURE.sub("value", action, count=1)):
                    yield "step", step["label"], action, step.start("label")
            return

        metric = _MEASURE.search(line)
        if metric:
            label = re.sub(r" (?:is|are)$", "", line[:metric.start()].strip(), flags=re.I)
            # Keep units, signs, modifiers and the entire trailing context.
            text = line[metric.start():]
            tail = line[metric.end():].strip()
            if (len(label) <= 28 and len(text) <= 32 and label.lower() not in _VAGUE
                    and _PHRASE.fullmatch(label) and not _OTHER_NUMBER.search(label + " " + tail)
                    and (not tail or _PHRASE.fullmatch(tail))):
                yield "metric", label, text, metric.start("value")
                return

    for pattern in (None if caveat else keywords, _TOPIC):
        match = pattern and pattern.search(line)
        if match:
            yield "topic", "", match[0], match.start()
            return


def _sentences(words):
    """Keep original spelling and punctuation alongside each token's clock."""
    tokens, starts = [], []
    previous_start = previous_end = 0
    for word in words:
        start, end = float(word["s"]), float(word["e"])
        if not (math.isfinite(end) and previous_start <= start <= end):
            raise ValueError("Invalid word timing")
        if tokens and (start - previous_end > 1.25 or tokens[-1].endswith((".", "!", "?"))):
            yield " ".join(tokens).rstrip(".!"), starts
            tokens, starts = [], []
        for token in word["w"].split():
            tokens.append(token)
            starts.append(start)
        previous_start, previous_end = start, end
    if tokens:
        yield " ".join(tokens).rstrip(".!"), starts


def _invitation(line):
    """Quote short meeting questions verbatim. Only allow digits as durations."""
    return (len(line) <= 46 and line.endswith("?")
            and re.match(r"(?:do|would|could|can|are|will|when|how|what|is)\b", line, re.I)
            and re.search(r"\b(?:minutes?|mins?|meet|meeting|call|coffee|chat|talk|connect|available|free)\b", line, re.I)
            and _PHRASE.fullmatch(re.sub(r"\b\d{1,2}(?= (?:minutes?|mins?)\b)", "time", line[:-1], flags=re.I))
            and not re.search(r"\b(?:returns?|yield|profit|income|account|fees?|percent|dollars?)\b", line, re.I))


def _checklist_row(phrase):
    """Shorten common outreach concepts, otherwise require the complete spoken item."""
    if re.fullmatch(r"(?:a )?pain (?:they|the (?:prospect|reader|client)) (?:already )?feels?", phrase, re.I):
        return "A pain they feel"
    if re.fullmatch(r"(?:an? )?idea they (?:haven['’]t|have not|never) considered", phrase, re.I):
        return "A new idea"
    if re.fullmatch(r"(?:a )?(?:call to action|ask) that (?:doesn['’]t|does not) feel like one", phrase, re.I):
        return "A low-pressure ask"
    if len(phrase) <= 22 and _PHRASE.fullmatch(phrase) and not _CAVEAT.search(phrase):
        return phrase[0].upper() + phrase[1:]


def _story_cues(lines, dur):
    """Recognize independent advice beats. Every reveal belongs to a spoken phrase."""
    cues = []

    def add(kind, start, end, text, label="", marks=None):
        start, end = max(0.0, start), min(dur, end)
        if end - start < 1.4:
            return
        if BANNED.search(text) or BANNED.search(label) or _UNSAFE.search(text):
            return
        cue = {"kind": kind, "start": start, "end": end, "label": label, "text": text}
        if marks:
            if marks[0] < start or marks[-1] > end - 0.4 or any(a >= b for a, b in zip(marks, marks[1:])):
                return
            cue["marks"] = marks
        # Silence trimming shortens the gap between thoughts. Reduce only the
        # previous card's trailing hold, never cut through a scheduled reveal.
        if cues and start < cues[-1]["end"] + 0.06:
            prev = cues[-1]
            stop = start - 0.06
            if stop - prev["start"] < 1.4 or (prev.get("marks") and stop < prev["marks"][-1] + 0.5):
                return
            prev["end"] = stop
        cues.append(cue)

    for i, (line, times) in enumerate(lines):
        if len(cues) >= MAX_CUES:
            break
        nxt, nt = lines[i + 1] if i + 1 < len(lines) else ("", [dur])
        # A named channel gives context for DMs, never use it as display copy.
        channel = re.search(r"\bLinkedIn\b", line, re.I)
        if _UNSAFE.search(line) or BANNED.search(re.sub(r"\bLinkedIn\b", "", line, flags=re.I)):
            continue
        nearby = bool(nxt) and nt[0] - times[-1] <= 2 and not (_UNSAFE.search(nxt) or BANNED.search(nxt))
        pair = line + " " + nxt if nearby else line
        medium = re.search(r"\b(?:DMs?|direct messages?|messages?|e-?mails?)\b", line, re.I)
        first = re.search(r"\b(?:first|opening) (?:line|sentence)\b", line, re.I)
        last = re.search(r"\b(?:last|final|closing) (?:line|sentence|one)\b", pair, re.I)
        if medium and first and last and first.start() < last.start():
            claim = pair if last.start() > len(line) else line
            claim = re.sub(r"(?:\bnever|\bnot|n['’]t) (?:get |be )?(?:fail|ignored|unread|unanswered)\b", "", claim, flags=re.I)
            if not re.search(r"\b(?:fails?|ignored|unread|unanswered|no replies)\b", claim, re.I):
                continue
            mail = medium[0].lower().startswith("e")
            noun = "emails" if mail else ("DMs" if channel or medium[0].lower().startswith("d") else "messages")
            times_both = times + nt
            marks = [times_both[pair.count(" ", 0, m.start())] for m in (first, last)]
            after_index = i + (2 if last.start() > len(line) else 1)
            after = lines[after_index][1][0] if after_index < len(lines) else dur
            add("hook", times[0], min(after - 0.08, marks[1] + 1.1), f"Why {noun}\nget ignored.",
                "OUTREACH", marks)
        if channel:
            continue

        if nearby and _invitation(line) and _invitation(nxt):
            # Keep the first bubble visible while the second question is read.
            words = len(times) + len(nt) + 2
            end = max(nt[-1] + 1.65, times[0] + 1.25 + words / 3.3, nt[0] + 1.25 + words / 6.6)
            add("messages", times[0], end, line + "\n" + nxt, "YOUR MESSAGE", [times[0], nt[0]])

        request = re.search(r"\b(?:sales (?:request|pitch)|meeting request|cold pitch)\b", line, re.I)
        if (request and not _CAVEAT.search(line[:request.start()])
                and re.search(r"\b(?:unknown sender|stranger|never met|don['’]t know|unfamiliar sender)\b", line, re.I)):
            mark = times[line.count(" ", 0, request.start())]
            add("inbox", mark - 0.45, min(mark + 4.2, times[-1] + 2.5),
                request[0].capitalize() + "\nUnknown sender", "THEIR INBOX")

        count = re.search(r"\b(two|three|2|3) (parts|steps|elements|ingredients|pieces|priorities|goals|tips)\b", line, re.I)
        if count and nearby and not _CAVEAT.search(line):
            # Require a complete list and an exact count. This also handles
            # non-outreach material, e.g. "Here are three steps. ...".
            parts = list(re.finditer(r"(?:^|[,;] | and )(?:and )?([^,;]+?)(?=[,;] | and |$)", nxt))
            rows = [_checklist_row(p[1]) for p in parts]
            if len(rows) == (2 if count[1].lower() in ("two", "2") else 3) and all(rows):
                marks = [nt[nxt.count(" ", 0, p.start(1))] for p in parts]
                end = nt[-1] + 1.4
                if i + 2 < len(lines) and re.search(r"\b(?:last|third|second) (?:part|step)\b", lines[i + 2][0], re.I):
                    end = min(nt[-1] + 3.2, lines[i + 2][1][-1] + 0.3)
                if re.search(r"\b(?:reply|response|replies|responses)\b", line, re.I):
                    title = "What gets\n" + ("a response?" if "response" in line.lower() else "a reply?")
                else:
                    title = count[1].capitalize() + "\n" + count[2].lower()
                add("checklist", times[0] - 0.18, end, "\n".join(rows), title, marks)

        calendar = re.search(r"\b(their|your|my) calendar\b", line, re.I)
        curiosity = re.search(r"\b(their|your|my) curiosity\b", pair, re.I)
        if (calendar and curiosity and calendar.end() < curiosity.start()
                and re.search(r"\bnot\b|n['’]t\b|avoid", line[:calendar.start()], re.I)
                and not re.search(r"\b(?:not|never)\b|n['’]t\b", pair[calendar.end():curiosity.start()], re.I)):
            start = max(times[0] - 0.25, times[line.count(" ", 0, calendar.start())] - 1.45)
            reveal = (times + nt)[pair.count(" ", 0, curiosity.start())]
            pivot = max(start + 1.5, nt[0] if curiosity.start() > len(line) else reveal - 0.25)
            add("calendar", start, pivot - 0.08, calendar[1].capitalize() + "\ncalendar")
            add("curiosity", pivot, reveal + 2.75, curiosity[1].capitalize() + "\ncuriosity")

        focus = re.search(r"\b(?:make it about|focus on|open door.{0,18}about) ((?:their|your) (?:problem|needs|goals|challenge))\b", line, re.I)
        if focus and not _CAVEAT.search(line[:focus.start(1)]):
            mark = times[line.count(" ", 0, focus.start())]
            add("door", mark - 0.36, times[-1] + 1.2, "Make it about\n" + focus[1].lower() + ".")
    return cues


def plan(words: list[dict], dur: float, *, light: bool = False, keywords: list | None = None) -> list[dict]:
    """Return a bounded chronological overlay plan in seconds, or [] for captions alone."""
    if not words or not math.isfinite(dur) or dur <= 0:
        return []
    try:
        sentences = list(_sentences(words))
    except (KeyError, AttributeError, TypeError, ValueError, OverflowError):
        # Never join the words on either side of a missing or invalid ASR token.
        return []
    special = _story_cues(sentences, dur)
    if light and len(special) > 2:
        main = [c for c in special if c["kind"] in ("hook", "checklist", "door")]
        special = main or special[:2]
    cards = _cards(sentences, dur, light, keywords)
    for card in cards:
        if all(card["end"] <= other["start"] or card["start"] >= other["end"] for other in special):
            special.append(card)
    return sorted(special, key=lambda c: c["start"])[:MAX_CUES // 2 if light else MAX_CUES]


def _cards(sentences, dur, light, keywords):
    terms = [re.escape(k) for k in (keywords or [])[:20]
             if isinstance(k, str) and 3 <= len(k) <= 32 and _PHRASE.fullmatch(k) and not _CAVEAT.search(k)]
    preferred = re.compile(r"(?<![\w'-])(?:" + "|".join(terms) + r")(?![\w'-])", re.I) if terms else None
    cues = []
    lead = 0.0
    for line, starts in sentences:
        for kind, label, text, offset in _phrases(line, preferred):
            start = starts[line.count(" ", 0, offset)]
            # Match mograph's reading check, including the 0.25s outro.
            hold = max(2.0, 1.25 + len((label + " " + text).split()) / 3.3)
            if start + hold > dur or any(c["text"].lower() == text.lower() for c in cues):
                continue
            gap = 0.15 if kind == "step" else (4.0 if light else 0.3)
            if cues and start < cues[-1]["end"] + gap:
                last = cues[-1]
                shortage = last["end"] + gap - start
                # Preserve numbered steps. A preceding figure can enter a
                # fraction earlier within its phrase without cutting its hold.
                if kind == "step" and last["kind"] == "metric" and shortage <= lead:
                    last["start"] -= shortage
                    last["end"] -= shortage
                elif last["kind"] != "step" and (kind == "step" or last["kind"] == "topic" and kind == "metric"):
                    cues.pop()
                elif kind == last["kind"] == "step" and shortage <= 0.9 and start + shortage + hold <= dur:
                    start += shortage
                else:
                    continue
            free = cues[-1]["end"] + gap if cues else 0.0
            lead = min(0.45, start - max(starts[0], free))
            cues.append({"kind": kind, "start": start, "end": start + hold, "label": label, "text": text})
            if len(cues) == (MAX_CUES // 2 if light else MAX_CUES):
                return cues
    return cues
