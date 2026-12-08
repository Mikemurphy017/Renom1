#!/usr/bin/env python3
"""
transcribe.py - local word-level transcription for captions (no outside APIs).

    python3 transcribe.py VIDEO_OR_AUDIO [-o <video>.words.json] [--model small.en] [--srt out.srt]

Uses faster-whisper (preferred) or openai-whisper, running on this machine. The model weights are
downloaded once from Hugging Face the first time; after that it works offline. In a sandbox that
blocks Hugging Face, use an existing transcript instead (see references/captions.md).

Output: {"words": [{"word": "Most", "start": 0.62, "end": 0.84}, ...], "text": "..."}
"""
import argparse, json, os, subprocess, sys, tempfile

def extract_audio(src):
    wav = tempfile.mktemp(suffix=".wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
    return wav

def with_faster_whisper(wav, model_name):
    from faster_whisper import WhisperModel
    model = WhisperModel(model_name, device="auto", compute_type="int8")
    segs, _ = model.transcribe(wav, word_timestamps=True, vad_filter=True)
    out = []
    for s in segs:
        for w in s.words or []:
            out.append({"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)})
    return out

def with_openai_whisper(wav, model_name):
    import whisper
    m = whisper.load_model(model_name.replace(".en", "") if model_name.startswith("large") else model_name)
    r = m.transcribe(wav, word_timestamps=True)
    return [{"word": w["word"].strip(), "start": round(w["start"], 3), "end": round(w["end"], 3)}
            for s in r["segments"] for w in s.get("words", [])]

def to_srt(words, max_words=7):
    def ts(t):
        h, r = divmod(t, 3600); m, s = divmod(r, 60); return f"{int(h):02}:{int(m):02}:{s:06.3f}".replace(".", ",")
    out, cue, n = [], [], 1
    for i, w in enumerate(words):
        cue.append(w)
        if len(cue) >= max_words or w["word"].endswith((".", "?", "!")) or i == len(words) - 1:
            out.append(f"{n}\n{ts(cue[0]['start'])} --> {ts(cue[-1]['end'])}\n{' '.join(x['word'] for x in cue)}\n"); n += 1; cue = []
    return "\n".join(out)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("media"); ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--model", default="small.en", help="tiny.en / base.en / small.en / medium.en / large-v3")
    ap.add_argument("--srt", help="also write an .srt file")
    a = ap.parse_args()
    a.out = a.out or os.path.splitext(a.media)[0] + ".words.json"
    wav = extract_audio(a.media)
    words = None
    for fn in (with_faster_whisper, with_openai_whisper):
        try:
            words = fn(wav, a.model); break
        except ImportError:
            continue
    os.remove(wav)
    if words is None:
        sys.exit("No local speech model installed. Run: pip install faster-whisper  (or: pip install openai-whisper)")
    words = [w for w in words if w["word"] and any(ch.isalnum() for ch in w["word"])]
    json.dump({"words": words, "text": " ".join(w["word"] for w in words)}, open(a.out, "w"), indent=1)
    if a.srt: open(a.srt, "w").write(to_srt(words))
    print(f"{len(words)} words -> {a.out}")

if __name__ == "__main__":
    main()
