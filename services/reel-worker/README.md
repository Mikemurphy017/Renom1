# Renom reel worker

Finishes every recorded take automatically, so there's no Edit step.

**Every customer take is edited by the motion-graphics skill**
([`vendor/motion-graphics`](../../vendor/motion-graphics), the `/motion-graphics`
Renom.video editor). `director.py` runs the skill's own procedure, unattended:

1. **Understand the story**: `transcribe.py` (local faster-whisper, the baked-in
   `WHISPER_MODEL`) and `analyze.py` (sentences, pauses, fillers, false starts, face track).
2. **Plan**: Claude (`REEL_DIRECTOR_MODEL`, default `claude-opus-5-5`) gets the
   skill's `SKILL.md` and `references/` as its instructions, plus the transcript and
   analysis, and writes the edit spec: beats, cuts, captions, zooms and
   data-accurate motion graphics, fixing misheard words.
3. **Check and preview**: through tools, Claude runs `mograph.py check` (timing,
   layout, faces and financial accuracy) and looks at the `mograph.py stills`
   contact sheet, revising until check passes, then submits.
4. **Render**: `mograph.py render` makes the vertical 1080×1920 MP4, the edit
   decision list (`GET /jobs/<id>/edl`) and a QC report (summarised in `metrics.edl`).

The worker owns what must never change, whatever the spec says: the file paths,
the 9:16 format, pause tightening and captions as the advisor chose, no
approved or hypothetical figures (every number on screen must be spoken), no
media the advisor didn't supply (images, logos, screenshots, collages), and no
product, platform or company names, promises or guarantees on screen.
`edit: "light"` asks for 2–4 graphics; `edit: "captions"` skips Claude and
renders captions and cuts only. A colour picked in the app (`grade:warm` …) is
applied over the finished video.

**Fallback.** If the skill can't run (no `ANTHROPIC_API_KEY`, Claude fails, the
check never passes, the engine errors), the take is edited with the older
reel-effects recipe below instead, so the customer always gets a video;
`metrics.engine` says which ran and `metrics.fallback` why. Send
`"engine": "reel-effects"` to ask for that recipe directly.

The fallback wraps [`vendor/reel-effects`](../../vendor/reel-effects) (MIT, see its
`LICENSE`; upstream commit in `vendor/reel-effects.UPSTREAM_COMMIT`), which
uses FFmpeg, faster-whisper (words), OpenCV YuNet (face) and MediaPipe (the
person's outline, so effects sit behind their head).

## The reel-effects recipe (fallback)

## What it does to a take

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
POST   /jobs            {"video_url": "https://…", "options": {"engine": "motion-graphics|reel-effects",
                         "edit": "ai|light|captions", "captions_style": "auto|shadow|clean|bold|pill|grey|none",
                         "trim_pauses": true, "effects": ["pop-word", "grade:warm"], "keywords": ["Roth"], "sfx": false}}
                        -> 202 {"id", "status": "queued"}
GET    /jobs/<id>       -> {"status": queued|processing|done|failed, "stage", "error", "metrics"}
GET    /jobs/<id>/output-> the finished video
GET    /jobs/<id>/edl   -> the motion-graphics edit decision list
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
   `WORKER_CONCURRENCY` (default 1), `WHISPER_MODEL` (build-time, default `small`),
   `REEL_DIRECTOR_MODEL` (the motion-graphics editor, default `claude-opus-5-5`),
   `REEL_DIRECTOR_TURNS` (default 10) and `REEL_DIRECTOR_BUDGET_SEC` (default 600) to bound planning.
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

## Tests

```
python -m unittest discover services/reel-worker/tests
```
