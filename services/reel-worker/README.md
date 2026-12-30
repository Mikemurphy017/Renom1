# Renom reel worker

Finishes every recorded take automatically, so there's no Edit step: cuts the
pauses, adds word-by-word captions, and adds any effects the advisor picked.
It wraps [`vendor/reel-effects`](../../vendor/reel-effects) (MIT, see its
`LICENSE`; upstream commit in `vendor/reel-effects.UPSTREAM_COMMIT`), which
uses FFmpeg, faster-whisper (words), OpenCV YuNet (face) and MediaPipe (the
person's outline, so effects sit behind their head).

## Motion 19

Send `{"motion19": true, "edit": "ai"}` in the job options. The worker uses
the trimmed take's word timings even when visible captions are off. The optional
light edit favors the opening, checklist and close. Explicit manual effects
and captions-only mode take precedence. A colour grade is compatible.

- `motion19.py` recognizes English phrases for outreach, meeting questions,
  short lists, action steps, financial topics and qualified amounts. It keeps
  units and signs together. A phrase with no supported cue can pass untouched.
- `mograph_engine.py` sends these cues through the existing figure, face and
  caption checks. Wide shots use overlays. Portrait edits put the speaker
  above the graphics. The planner uses no external language model or history.
- Review shows the number of surviving scenes from `metrics.plan` when
  `metrics.look` is `motion19`. Zero means the edit ran with no eligible graphics.
  On renderer failure the effects engine can still apply captions and the
  selected grade. Review reports the unavailable look separately.

From the repository root, run `npm run test:motion19` and
`python -m unittest discover services/reel-worker/tests` with the worker
dependencies installed. Deploy the updated worker before enabling the feature
in the app. An older worker can ignore the new option. The existing worker
URL and key are sufficient. No migration or new provider is needed.

## The motion-graphics engine (the AI edit)

The default AI edit (`edit: "ai"` or `"light"`) goes through the
[`motion-graphics`](../../vendor/motion-graphics) engine first (`mograph_engine.py`):

1. `analyze.py` reads the trimmed take: loudness, sentences, pauses and where the face is.
2. Claude (`REEL_PLANNER_MODEL`, default `claude-opus-5-5`) gets the engine's own
   guide (SKILL.md, spec, design, captions and compliance references, prompt-cached)
   plus Renom's rules, and writes the whole edit as a spec: beats, cuts, zooms in
   and out every 3-6 s, captions, and graphics (kinetic type, counters, comparisons,
   charts, timelines, checklists, flowcharts, editorial words behind the speaker…).
3. The spec is cleaned before use, because nobody reviews it: Renom sets the paths,
   no outside media (images, logos, screenshots, other videos, handles), no
   platform or brand names, and `approved_figures` is always empty, so a number
   can only appear if the advisor says it.
4. `mograph.py check` runs. Errors, or a graphic over the face, go back to Claude
   for one revision; scenes that still fail are dropped.
5. `mograph.py render` makes the video, with an edit decision list and QC report beside it.

The style rotates across the seven presets (executive minimalist, financial
intelligence, cinematic editorial, high-retention social, contextual editorial,
sage proof, grid stack) and skips the advisor's last three, so videos in a row
look different. A `grade:` effect colours the footage first (baked into a LUT, so
the graphics keep their colours). Explicitly picked effects (`pop-word` etc.),
`REEL_ENGINE=effects`, no `ANTHROPIC_API_KEY`, or **any failure** use the
reel-effects engine described below instead; the reason is in `metrics.fallback`.

## What it does to a take (the reel-effects engine)

1. **Trim pauses** (`trim.py`): jump cuts on silences over 0.4 s, keeping a short breath.
2. **Words** (`words.py`): faster-whisper `small`, int8, on CPU.
3. **Render** (`fx.py --plan`): captions (`clean` by default) and effects, one pass at 1080p, H.264.

**Every video gets the AI edit** (`edit: "ai"`, the default). After the words
are found, Claude (`planner.py`, `REEL_PLANNER_MODEL`, default `claude-opus-5-5`)
reads the transcript and plans the whole edit, like the reel-effects "full
edit" recipe: an effect every 2.5-4 s from a brand- and compliance-safe set of
35 (two-line words behind the head, info cards, a typed client question,
topic chips, number sliders, big words, headline cards, magazine cover, checklists, toggles, tier list,
graphs and number callouts on numbers actually said, stamps, punch-ins, push-ins,
spotlight, LED sign and more), all in the advisor's own words; plus the caption
style and a colour grade, with quiet sound effects. The plan is checked before
rendering: unknown effects, missing words, brand names (Claude, Instagram…),
view or follower counts, overlapping big effects and repeats are dropped, and
sample text built into effects is always overridden. `edit: "light"` adds only
a few effects; `edit: "captions"` none. Explicit `captions_style` or a `grade:`
effect override the AI's choice.

Without `ANTHROPIC_API_KEY` (or if Claude fails), effects are placed
automatically from the words instead:

| Option | Where it lands |
|---|---|
| `pop-word` | A number, or else the strongest word, early on, popping in behind the head |
| `lean-in` | A quick punch-in on stressed words and numbers (about one per 15 s) |
| `slow-push` | A slow push-in over the opening seconds |
| `spotlight` | The room dims for the last line (the call to action) |
| `grade:warm` / `cool` / `pop` / `bw` / `moody` | A colour grade over the whole video |

`logo-link` is **disabled** (third-party trademarks; compliance), and so are
effects that need the creator's own reels, screenshots or social handle, or
that name other products. API callers can also send explicit
`{"fx", "start", "end", "text"}` items from a short allow-list (see `pipeline.py`).

## API

All calls but `/health` need `Authorization: Bearer $WORKER_KEY`.

```
POST   /jobs            {"video_url": "https://…", "options": {"captions_style": "clean|bold|pill|grey|none",
                         "trim_pauses": true, "effects": ["pop-word", "grade:warm"], "keywords": ["Roth"], "sfx": false}}
                        -> 202 {"id", "status": "queued"}
GET    /jobs/<id>       -> {"status": queued|processing|done|failed, "stage", "error", "metrics"}
GET    /jobs/<id>/output-> the finished _effects.mp4
DELETE /jobs/<id>
GET    /health
```

Jobs run one at a time (`WORKER_CONCURRENCY`), so memory stays bounded. Files
are kept 24 h (`KEEP_HOURS`). Renom polls the job, copies the output into its
own storage, then deletes the job.

## Deploy on Railway

1. New service → from this GitHub repo, branch as the app.
2. Settings: **Root Directory** `/` (the image needs `vendor/`), and the variable
   `RAILWAY_DOCKERFILE_PATH=services/reel-worker/Dockerfile`.
3. Variables on the worker: `WORKER_KEY` (a long random secret) and
   `ANTHROPIC_API_KEY` (a reference to the app's, e.g. `${{Renom1.ANTHROPIC_API_KEY}}`). Optional:
   `WORKER_CONCURRENCY` (default 1), `WHISPER_MODEL` (build-time, default `small`).
   Time limits (seconds): `JOB_LIMIT_SEC` (whole job, default 3600), `EDIT_LIMIT_SEC`
   (the edit/render step, default 1800), `STEP_LIMIT_SEC` (any other step, default 900),
   `WRITE_LIMIT_SEC` (writing the edit plan, default 900). A step that runs over is
   stopped and the job fails with a clear error; each step's time and peak memory is
   logged as `[job xxxxxxxx] step …`.
4. Give it a private domain (or public), and at least **2 GB RAM, 2+ vCPU**.
5. Variables on the **Renom app**:
   - `REEL_WORKER_URL` – the worker's URL, e.g. `http://reel-worker.railway.internal:8080`
   - `REEL_WORKER_KEY` – the same secret as `WORKER_KEY`
   - `REEL_SOURCE_BASE` – optional: the app's address as the worker should reach it
     (defaults to `APP_URL`), e.g. `http://renom.railway.internal:8080`

Without `REEL_WORKER_URL`/`REEL_WORKER_KEY`, Renom uses takes as recorded (no trim, no captions).

## Measured (sample run)

A 26 s vertical (1080×1920, 30 fps) talking-head take, 4 vCPU, `OMP_NUM_THREADS=2`:

| Recipe | Trim | Words | Render | Total | Peak memory |
|---|---|---|---|---|---|
| Default (trim + clean captions) | 13.6 s | 7.3 s | 48.6 s | **69.6 s** | **769 MB** |
| Everything (bold captions, 4 effects, warm grade) | 14.6 s | 7.3 s | 88.5 s | **110.4 s** | **769 MB** |

The take came out at 16.7 s (9.3 s of pauses removed). Render time scales with
the finished length: roughly 3× real time for captions only, 5× with effects.
Image size is about 2.7 GB (most of it MediaPipe, OpenCV and the whisper model).

A 30 s take through the motion-graphics engine (6 scenes, one revision round,
film grade, 4 vCPU): trim 26 s, words 12 s, analysis + spec + render 67 s
(not counting Claude's answer time); peak memory 768 MB.

## Tests

```
python -m unittest discover services/reel-worker/tests
```
