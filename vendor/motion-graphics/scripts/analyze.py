#!/usr/bin/env python3
"""
analyze.py - source analysis for the editor (local only).

    python3 analyze.py VIDEO [--words words.json] [--out analysis.json]

Writes:
  <video>.faces.json   face track (YuNet, bundled) used for face-safe layouts, reframing and split-screen
  analysis.json        media facts, loudness, timestamped sentences, pauses, filler words, repeated phrases /
                       false starts with their source time ranges (candidate cuts), face presence summary.

Read analysis.json before planning beats. It proposes nothing editorial; it gives you the evidence.
"""
import argparse, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mg_core import probe, load_words, detect_faces

FILLERS = {"um", "uh", "erm", "er", "ah", "uhm", "hmm", "mm"}

def sentences(words):
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w); nxt = words[i + 1] if i + 1 < len(words) else None
        if re.search(r"[.!?]$", w["word"]) or nxt is None or (nxt["start"] - w["end"] > 0.9):
            out.append({"start": cur[0]["start"], "end": cur[-1]["end"], "text": " ".join(x["word"] for x in cur)}); cur = []
    return out

def repeats(words, maxn=4):
    norm = [re.sub(r"[^\w']", "", w["word"].lower()) for w in words]; found = []
    for n in range(maxn, 0, -1):
        for i in range(len(words) - 2 * n + 1):
            if norm[i:i + n] == norm[i + n:i + 2 * n] and all(norm[i:i + n]):
                if n == 1 and norm[i] in ("that", "had", "very", "really"): continue
                if any(f["start"] <= words[i]["start"] < f["end"] for f in found): continue
                found.append({"text": " ".join(w["word"] for w in words[i:i + 2 * n]), "start": words[i]["start"],
                              "end": words[i + 2 * n - 1]["end"], "suggest_cut": [words[i]["start"], words[i + n]["start"]]})
    return sorted(found, key=lambda f: f["start"])

def loudness(path):
    e = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    I = re.findall(r"I:\s+(-?[\d.]+) LUFS", e); P = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e)
    return {"integrated_lufs": float(I[-1]) if I else None, "true_peak_dbtp": float(P[-1]) if P else None}

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video"); ap.add_argument("--words"); ap.add_argument("--out", default=None); ap.add_argument("--no-faces", action="store_true")
    a = ap.parse_args()
    info = probe(a.video); res = {"media": info}
    if info["has_audio"]: res["audio"] = loudness(a.video)
    wp = a.words or (os.path.splitext(a.video)[0] + ".words.json")
    words = load_words(wp) if os.path.isfile(wp) else []
    if words:
        res["transcript"] = {"words": len(words), "speech_start": words[0]["start"], "speech_end": words[-1]["end"],
                             "words_per_minute": round(len(words) / max(1e-6, (words[-1]["end"] - words[0]["start"]) / 60), 1)}
        res["sentences"] = [{**s, "start": round(s["start"], 2), "end": round(s["end"], 2)} for s in sentences(words)]
        res["pauses_over_0.6s"] = [{"after": w0["word"], "start": round(w0["end"], 2), "end": round(w1["start"], 2), "gap": round(w1["start"] - w0["end"], 2)}
                                   for w0, w1 in zip(words, words[1:]) if w1["start"] - w0["end"] > 0.6]
        res["fillers"] = [{"word": w["word"], "start": w["start"], "end": w["end"]} for w in words if re.sub(r"[^\w]", "", w["word"].lower()) in FILLERS]
        res["repeats_false_starts"] = repeats(words)
    else:
        res["transcript"] = None; res["note"] = "no words.json found: run transcribe.py first (or pass --words)"
    if not a.no_faces:
        try:
            samples = detect_faces(a.video); fp = os.path.splitext(a.video)[0] + ".faces.json"
            json.dump({"samples": samples}, open(fp, "w"))
            hits = [s for s in samples if s[1] is not None]
            res["faces"] = {"track": fp, "present_ratio": round(len(hits) / max(1, len(samples)), 2)}
            if hits:
                med = [sorted(h[i] for h in hits)[len(hits) // 2] for i in range(1, 5)]
                res["faces"]["median_box_norm"] = med
                res["faces"]["note"] = ("face centred" if 0.35 < med[0] + med[2] / 2 < 0.65 else "face off-centre") + \
                                       f", face height {med[3] * 100:.0f}% of frame"
        except Exception as e:
            res["faces"] = {"error": f"{type(e).__name__}: {e}", "note": "pip install opencv-python-headless for face-aware layouts"}
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.video)), "analysis.json")
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("sentences",)}, indent=1)[:3000])
    if words:
        print("\nSENTENCES"); [print(f"  {s['start']:7.2f}-{s['end']:7.2f}  {s['text']}") for s in res["sentences"]]
    print(f"\n-> {out}")

if __name__ == "__main__":
    main()
