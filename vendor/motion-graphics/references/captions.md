# Captions without a captions API

The captions element needs word-level timings. You can get them three ways, in this order of preference:

1. **Local transcription** (best): `python3 scripts/transcribe.py talk.mp4` (writes `talk.words.json`)
   - This runs faster-whisper (or openai-whisper) on the machine itself, with no API key and no per-minute cost.
   - Install once with `pip install faster-whisper` (add `--break-system-packages` in sandboxes).
   - The model downloads from Hugging Face on first use and is cached after that. On a server such as Renom on Railway,
     bake it into the image or a volume so cold starts don't re-download it. `small.en` is the speed/accuracy sweet spot
     for clear English speech; use `medium.en` for heavy accents or jargon.
   - If Hugging Face is blocked (some sandboxes block it), say so and use option 2 or 3.
2. **An existing transcript with timing**: a words.json from an earlier run or another tool, or an `.srt`/`.vtt`
   the user already has (convert VTT to SRT first). Point `"words"` at the .srt in the spec. Words are spread
   across each cue by length. That's accurate enough for phrase captions, but the active-word highlight will drift a little.
3. **A script plus audio, with no timing**: ask the user for an SRT, or for permission to install a local model. Don't invent
   timings.

## Fix the transcript before rendering
Whisper gets names, firm names and finance terms wrong. Read words.json and correct the `word` fields
(keep the times), for example "CFP" → "CFP®", "Roth" capitalised, client and company names, tickers and dollar figures.
Fix wording only. Keep the original times and don't delete entries: the engine maps everything through `cuts` itself, so cut fillers with `cuts`, not by editing words.json.

## Words.json format
```json
{"words": [{"word": "Most", "start": 0.62, "end": 0.84}, {"word": "business", "start": 0.86, "end": 1.21}]}
```
Times are seconds in the source video. Caption styles and layout: see `references/spec.md` (`captions`).
