"""Caption text (Renom): clean the recognised words, then break them into phrases a viewer can read.

normalize_words(words) -> words   joins split tokens (401 (k), don 't), drops filler (um, uh), collapses
                                  stutters (the the), fixes finance spellings, and keeps the punctuation
                                  in "_p" for phrasing while the shown text loses , ; : and a final period.
chunk(words, fits, ...) -> [[w..]] breaks words into phrases with a small dynamic program instead of
                                  "every N words": phrases end at punctuation or pauses, never on a
                                  function word ("the", "your", "and"), never split "$1.5 million" or a
                                  name, and stay on screen long enough to read.
two_lines(widths, ...) -> k       where to break a phrase into two balanced lines (no one-word widow).
"""
import re

FILLER = {"um", "uh", "uhm", "erm", "er", "ah", "hmm", "mm", "mhm"}
# a phrase or a line should not end on these: they lead into the next word
FUNCTION = {"a", "an", "the", "to", "of", "is", "are", "was", "were", "be", "and", "or", "but", "nor", "so", "if",
            "your", "my", "our", "their", "his", "her", "its", "this", "that", "these", "those", "in", "on", "at",
            "for", "with", "from", "by", "as", "into", "than", "then", "about", "over", "under", "per", "not",
            "i", "you", "we", "they", "it", "he", "she", "can", "will", "would", "should", "could", "do", "does",
            "did", "have", "has", "had", "just", "very", "more", "most", "less", "what", "which", "who", "how",
            "when", "where", "because", "while", "every", "each", "some", "any", "no", "all", "both", "s", "near",
            "like", "around", "through", "after", "before", "until", "onto", "without", "within", "between",
            "among", "across", "toward", "towards", "against", "via", "whose", "whom", "am", "being", "been"}
UNITS = {"million", "millions", "billion", "billions", "thousand", "trillion", "percent", "%", "k", "bps",
         "basis", "points", "years", "year", "months", "dollars", "x", "times"}
# spellings speech recognisers get wrong in advisor videos (lower-case key -> shown form)
FINANCE = {"401k": "401(k)", "401 k": "401(k)", "403b": "403(b)", "403 b": "403(b)", "457b": "457(b)", "roth": "Roth",
           "ira": "IRA", "iras": "IRAs", "rmd": "RMD", "rmds": "RMDs", "etf": "ETF", "etfs": "ETFs", "s&p": "S&P",
           "cfp": "CFP", "ria": "RIA", "rias": "RIAs", "finra": "FINRA", "hsa": "HSA", "fsa": "FSA",
           "irs": "IRS", "cpa": "CPA", "esg": "ESG", "aum": "AUM", "ytd": "YTD", "llc": "LLC", "qcd": "QCD", "qcds": "QCDs"}
ABBREV = re.compile(r"^(?:[A-Za-z]\.){2,}$|^(?:mr|mrs|ms|dr|st|vs|etc|inc|co|jr|sr|u\.s)\.$", re.I)
EDGE = re.compile(r"^[\"'“‘(\[]+|[\"'”’)\]]+$")


def bare(t):
    """Lower-case word with punctuation stripped (for lookups)."""
    return re.sub(r"[^\w%&$']", "", str(t)).lower().strip("'")


def _num(t):
    return bool(re.search(r"\d", t))


def normalize_words(words):
    """words: [{word, start, end, ...}] in time order. Returns new dicts with "text" (shown) and "_p" (the
    punctuation that ended the spoken word: '.', '?', '!', ',', ';', ':' or '')."""
    src = [dict(w) for w in words if str(w.get("word", "")).strip()]
    out = []
    for w in src:
        t = str(w["word"]).strip()
        prev = out[-1] if out else None
        # pieces the recogniser split off: "401" "(k)", "don" "'t", "well" "-being"
        if prev and (re.match(r"^\(?[a-z]\)$", t, re.I) and _num(prev["word"]) or re.match(r"^['’]\w{1,2}$", t) or
                     (t.startswith("-") and len(t) > 1) or (prev["word"].endswith("-") and not prev["word"].endswith("--"))):
            prev["word"] = prev["word"] + t; prev["end"] = max(prev["end"], w["end"]); continue
        b = bare(t)
        if b in FILLER and not re.search(r"[?!]$", t):
            if prev and re.search(r"[.?!,;:]$", t) and not re.search(r"[.?!,;:]$", prev["word"]):
                prev["word"] += t[-1]   # keep the punctuation the filler carried
            continue
        if prev and b and b == bare(prev["word"]) and w["start"] - prev["end"] < 0.6 and not _num(b):
            prev["end"] = max(prev["end"], w["end"])   # stutter: "the the" -> "the"
            if re.search(r"[.?!,;:]$", t) and not re.search(r"[.?!,;:]$", prev["word"]): prev["word"] += t[-1]
            continue
        out.append(dict(w, word=t))
    for w in out:
        t = w["word"]; m = re.search(r"([.?!,;:…]+)[\"'”’)\]]*$", t)
        p = m.group(1)[-1] if m else ""
        if p == "…": p = ","
        abbrev = p == "." and bool(ABBREV.match(t))
        if abbrev: p = ""
        core = t[:m.start()] if m else t
        if m and m.group(0) != m.group(1): core += m.group(0)[len(m.group(1)):]   # keep a closing quote
        key = bare(core)
        if key in FINANCE: core = FINANCE[key]
        if re.fullmatch(r"401\(?k\)?", core, re.I): core = "401(k)"
        shown = core + (p if p in "?!" else "")
        if abbrev: shown = t   # "U.S.", "Dr." keep their periods and are not sentence ends
        w["text"], w["_p"] = shown, p
        w["end"] = max(w["end"], w["start"] + 0.06)
    return out


def _joined(a, b):
    """True when a phrase must not break between words a and b."""
    ta, tb = a["text"], b["text"]
    if ta in ("$", "#") or ta.endswith("$"): return True
    if _num(ta) and bare(tb) in UNITS: return True                       # "$1.5 million", "10 percent"
    if bare(ta) in ("mr", "mrs", "ms", "dr", "st"): return True
    if bare(ta) in ("basis",) and bare(tb) == "points": return True
    # Two capitalised words inside a sentence are a name ("Morgan Stanley"); not after a sentence end
    if (ta[:1].isupper() and tb[:1].isupper() and len(bare(ta)) > 1 and len(bare(tb)) > 1 and not a["_p"]
            and bare(ta) not in FINANCE and bare(tb) not in FINANCE and a.get("_mid")): return True
    return False


def chunk(words, fits, max_words=5, min_dur=0.8, max_dur=5.0, target=4, hard_gap=0.6, lone=2.5):
    """Break normalised words into phrases. fits(list_of_words) -> True if the phrase fits the caption box.
    Minimises a cost per phrase over all ways to break (dynamic programming, O(n * max_words))."""
    n = len(words)
    if not n: return []
    for i, w in enumerate(words):   # mid-sentence words (for name detection)
        w["_mid"] = i > 0 and not words[i - 1]["_p"] in (".", "?", "!")
    INF = float("inf"); best = [INF] * (n + 1); back = [0] * (n + 1); best[0] = 0.0
    for j in range(1, n + 1):
        for k in range(1, max_words + 1):
            i = j - k
            if i < 0: break
            ph = words[i:j]
            # a long pause inside the phrase is never allowed
            if any(ph[q + 1]["start"] - ph[q]["end"] > hard_gap for q in range(k - 1)): break
            if k > 1 and not fits(ph): break
            if best[i] == INF: continue
            c = 1.0 + 0.45 * abs(k - target)
            last = ph[-1]; nxt = words[j] if j < n else None
            gap = (nxt["start"] - last["end"]) if nxt else 9.0
            p = last["_p"]
            if p in (".", "?", "!"): c -= 3.0
            elif p in (",", ";", ":"): c -= 2.0
            if gap >= 0.25: c -= min(2.5, 1.0 + gap * 2)
            if nxt and bare(last["text"]) in FUNCTION and gap < 0.25 and p == "": c += 10.0
            if nxt and _joined(last, nxt): c += 40.0
            for q in range(k - 1):   # a sentence end inside the phrase reads as two thoughts
                if ph[q]["_p"] in (".", "?", "!"): c += 5.0
                elif ph[q]["_p"] in (",", ";", ":"): c += 0.8
            dur = last["end"] - ph[0]["start"]
            if dur < min_dur and gap < 0.4: c += 3.0 * (min_dur - dur) / min_dur + (0.8 * lone if k == 1 else 0)
            if dur > max_dur: c += 2.0 * (dur - max_dur)
            chars = sum(len(w["text"]) for w in ph) + k - 1
            cps = chars / max(0.3, dur + min(gap, 0.5))
            if cps > 17: c += (cps - 17) * 0.35
            if k == 1 and nxt and gap < 0.25 and p == "": c += lone       # a lone word mid-sentence
            if best[i] + c < best[j]: best[j] = best[i] + c; back[j] = i
    out, j = [], n
    while j > 0:
        i = back[j]; out.append(words[i:j]); j = i
    out.reverse()
    for w in words: w.pop("_mid", None)
    return out


def two_lines(texts, widths, space, maxw):
    """Index where line 2 starts (0 = one line) for words with these widths. One line whenever it fits;
    otherwise the most even split that does not end line 1 on a function word or leave a widow."""
    total = sum(widths) + space * (len(widths) - 1)
    if total <= maxw or len(widths) < 2: return 0
    best, at = None, 0
    for k in range(1, len(widths)):
        w1 = sum(widths[:k]) + space * (k - 1); w2 = sum(widths[k:]) + space * (len(widths) - k - 1)
        cost = abs(w1 - w2) / max(1.0, maxw) + (3.0 if max(w1, w2) > maxw else 0.0)
        if bare(texts[k - 1]) in FUNCTION: cost += 0.6
        if min(w1, w2) < 0.4 * max(w1, w2): cost += 0.4
        if best is None or cost < best: best, at = cost, k
    return at
