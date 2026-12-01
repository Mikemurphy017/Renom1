# Renom reel worker

Finishes every recorded take automatically, so there's no Edit step: cuts the
pauses, adds word-by-word captions, and adds any effects the advisor picked.
It wraps [`vendor/reel-effects`](../../vendor/reel-effects) (MIT, see its
`LICENSE`; upstream commit in `vendor/reel-effects.UPSTREAM_COMMIT`), which
uses FFmpeg, faster-whisper (words), OpenCV YuNet (face) and MediaPipe (the
person's outline, so effects sit behind their head).

## What it does to a take

1. **Trim pauses** (`trim.py`): jump cuts on silences over 0.4 s, keeping a short breath.
2. **Words** (`words.py`): faster-whisper `small`, int8, on CPU.
3. **Render** (`fx.py --plan`): captions (`clean` by default) and effects, one pass at 1080p, H.264.

Default recipe for every video: trim pauses + `clean` captions.

Effects are placed automatically from the words (nothing to time by hand):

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
3. Variables on the worker: `WORKER_KEY` (a long random secret). Optional:
   `WORKER_CONCURRENCY` (default 1), `WHISPER_MODEL` (build-time, default `small`).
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
