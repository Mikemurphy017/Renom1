# Motion Pack

Twelve animated graphics for Renom videos, kept apart from the existing edit, caption and
render code. The worker calls it from one place, only when `MOTION_PACK_ENABLED` is set
(off by default).

## Status

- Phase 1: standalone HTML previews.
- Phase 2: renderer (`render.py`) and ffmpeg overlay (`composite.py`), proven with #10 Name Tag.
- Phase 3: #02–#12 render and composite on 9:16 and 16:9 test clips; inputs are checked
  (`templates.clean_params`).
- Phase 4: #01 Karaoke captions for a whole video, from the existing word timestamps
  (`karaoke.py`).
- Phase 5: one hook in `server.py` behind `MOTION_PACK_ENABLED` (off by default); Chromium in
  the worker image.

## Turning it on

1. On the `reel-worker` service in Railway, add the variable `MOTION_PACK_ENABLED` = `true`.
   Without it (the default) the worker never imports this module and behaves exactly as before.
2. A job asks for graphics in its options (the app doesn't send this yet):

   ```json
   {"captions_style": "none",
    "motion_pack": {
      "karaoke": true,
      "graphics": [{"template": "name-tag", "start": 1.5,
                    "params": {"name": "Alex Morgan", "title": "Financial Advisor"}}]}}
   ```

   - `graphics`: up to 8, each `{template, start, params, duration?}`.
   - `karaoke`: `true` or an object of #01 inputs (`highlight`, `textColor`...). Only with
     `captions_style: "none"`; it pauses while another Motion Pack graphic is on screen.
3. The hook runs after the normal edit. It never fails a job: on any error the normal edit's
   video is delivered and the reason is in the job's metrics under `motion_pack.error`.
   Metrics also show what was requested, whether it was applied, and how long it took.

The worker image installs Playwright 1.63.0 and its headless Chromium shell under
`/opt/pw-browsers`, and the build fails if Chromium doesn't start or the module doesn't load.

## Render and composite

Needs `pip install playwright` and its Chromium (`python -m playwright install chromium`), plus ffmpeg.

```
cd services/reel-worker
python -m motion_pack list
python -m motion_pack render name-tag /tmp/tag.mov --aspect 16:9 --param name="Alex Morgan" --param title="Financial Advisor"
python -m motion_pack apply in.mp4 out.mp4 --graphic name-tag@2.0 --param name="Alex Morgan"
```

- `render.py` loads the page in render mode, seeks the paused timeline to each frame (`frame / fps`),
  screenshots with a transparent background and pipes PNGs into ffmpeg: ProRes 4444 `.mov`
  (yuva444p, real alpha) or VP9 `.webm` with alpha. Every non-`file:` request is blocked.
  About 19 s for a 4 s, 1080p, 30 fps graphic.
- `composite.py` probes the video, renders at the nearest of the four aspects with a pixel scale
  that matches the video (max 2x), scales the graphic to fit without stretching, centres it, and
  shows it only between its start and end. Audio is copied untouched; the video is re-encoded
  once with the worker's own final settings (libx264 veryfast, CRF 17, yuv420p, faststart).
- `apply()` raises on failure; the Phase 5 hook will catch that and keep the original video.

Tests: `python -m unittest motion_pack.tests.test_motion_pack` (the browser test skips when
Playwright is not installed).

## Open the previews

Open `previews/index.html` in a browser; it works straight from disk. Each page has:

- a scrubber;
- aspect buttons for 9:16, 4:5, 1:1 and 16:9;
- an "All" link back to the gallery.

You can pass inputs in the address, either one at a time:

```
previews/10-name-tag.html?name=Jane%20Doe&title=CFP&aspect=9:16
```

or all at once as JSON:

```
previews/05-stats-bento.html?p={"stats":[{"label":"Clients","value":420}]}
```

## The 12 graphics

| # | File | Default size | Main inputs |
|---|------|--------------|-------------|
| 01 | `01-karaoke-captions.html` | 9:16 | `text` or `words` [{w, s, e, g}], `highlight`, `textColor`, `outline`, `position` |
| 02 | `02-follow-button.html` | 4:5 | `label`, `done`, `accent` |
| 03 | `03-title-slam.html` | 4:5 | `words` (1–4), `ink`, `accent`, `paper` |
| 04 | `04-creator-card.html` | 4:5 | `handle`, `followers`, `followersLabel`, `label`, `accent` |
| 05 | `05-stats-bento.html` | 4:5 | `stats` [{label, value, delta}], `accent`, `series` |
| 06 | `06-now-playing.html` | 4:5 | `title`, `artist`, `colors`, `elapsed`, `total`, `cover` |
| 07 | `07-before-after.html` | 4:5 | `headline`, `brand`, `cta`, `beforeLabel`, `afterLabel`, `colors` |
| 08 | `08-comment-to-dm.html` | 4:5 | `user`, `comment`, `reply`, `linkTitle`, `linkDomain`, `accent` |
| 09 | `09-timeline-edit.html` | 4:5 | `project`, `clips` [{label, color, track, start, end}] |
| 10 | `10-name-tag.html` | 16:9 | `name`, `title`, `avatar`, `initials`, `accent` |
| 11 | `11-logo-draw.html` | 1:1 | `letter` (1–3 of A–Z, 0–9, &), `from`, `to` |
| 12 | `12-terminal-build.html` | 4:5 | `command`, `steps`, `done`, `title`, `accent`, `ok` |

Inputs every graphic accepts:

- `aspect`: one of `9:16`, `4:5`, `1:1`, `16:9`.
- `bg`: `scene` or `none`.
  - `scene` is the stand-in backdrop shown in previews.
  - `none` makes the graphic transparent for overlaying on video.
- `duration`: length in seconds; the default is 4.

Defaults are neutral and advisor-safe: no platform names or logos, and placeholder names.
An `avatar` or `cover` image must be the customer's own, and must already be a local file (or a
`data:` image): web addresses are refused.

Inputs are checked before they reach the page (`templates.PARAMS`): anything a graphic doesn't
list is dropped, text is cut to 120 characters, colours must be `#rgb`/`#rrggbb`, and lists hold
at most 12 items. A bad value raises `ParamError`.

### On video

Rendered with `bg` left out, every graphic is transparent except #03 Title slam, which brings
its own paper backdrop and fills the frame for its 4 seconds. Over video, #08's arrow turns white
and #11's outline gets thicker with a light edge, so both read on any footage.

Measured render plus overlay time for one 4-second graphic on an 8-second 1080p clip (this
sandbox, software rendering): 20–45 s. Slowest: #04 Creator card and #06 Now playing (3D turn,
glass), #09 Timeline edit.

## #01 Karaoke captions on a finished video

`karaoke.plan(output, work_dir, duration, (w, h))` builds the spec; `apply()` renders it.
It only reads what the pipeline already wrote and changes none of it:

- **Words:** `mg.words.json` (the editor's copy) if present, else the newest `*.words.json` in
  the job folder. Both are timed to the take that was edited.
- **Cuts:** `<output>.edl.json` → `cuts_source_s`. Word times are moved onto the finished
  video's timeline the same way the editor's own time map does (a test checks they agree);
  words inside a cut are dropped. No edit list (the effects engine): times are used as they are.
- **Phrases:** at most 3 words, a new phrase after a 0.45 s pause, after `.`/`!`/`?`/`,`, or
  when a phrase would run past 1.8 s. Each phrase shows on its own, the yellow box jumping word
  to word as it's spoken.
- **Stays out of the way:** no phrase during scenes marked to hide captions (end cards, calls to
  action) or while a graphic sits in the caption band.
- **One caption system at a time:** karaoke is refused unless the job's captions style is
  `none`, so it never stacks on the house captions.

The page reports the strip it draws in (`__mp.bounds`), so the renderer captures only that
strip (1080×560 instead of 1080×1920) and the overlay puts it back in place. An 18-second video
took about 33 s to render here. Long words shrink to fit the width, and a phrase never wraps past
two lines.

## How a template works

Each page follows the HyperFrames composition format:

- `#stage` carries `data-composition-id`, `data-width`, `data-height` and `data-duration`.
- The animation is one paused GSAP timeline, registered as `window.__timelines[id]`.

`lib/mp.js` also exposes `window.__mp`:

```
{ id, width, height, fps: 30, duration, params, ready: Promise, seek(t) }
```

Render mode (`?render=1`, or `window.__MP_RENDER = true` before load):

- The page is shown at its native size with a transparent background and no controls.
- The background defaults to `none`, except #03, whose paper is part of the design.
- Inputs can be injected with `window.__MP_PARAMS`.
- Wait for `__mp.ready`, then call `__mp.seek(frame / fps)` for each frame and screenshot it.
- Nothing reads the wall clock. Every moving part is on the timeline, and random choices use a seeded generator.

## Offline by design

Everything loads from `previews/lib/`: no CDNs, no web fonts and no outside APIs.

- `gsap.min.js`: GSAP 3.14.2, under GSAP's standard no-charge license.
- `fonts/`: Inter, Inter Display, Anton and IBM Plex Mono as woff2, all under the SIL OFL 1.1.
  - Converted from the fonts already vendored in `vendor/`.
  - License texts are in `fonts/`; see also `vendor/motion-graphics/assets/fonts/LICENSE.txt`.
- `glyphs.js`: Inter Display Black letter outlines for #11, generated with fontTools.

## Known limits

- **Glass doesn't blur the video behind it.** A transparent overlay is rendered separately
  from the video, so the frosted cards (#02, #06, #10) use a tinted panel instead. That keeps
  them readable on any footage.
- **#08 uses ↓ instead of 👇.** The worker image has no emoji font.
- **A frame can differ very slightly between two renders.** The renderer pins Chrome's
  repeatable-raster settings, which leaves only large soft shadows: two back-to-back 4:5 renders
  differed in one frame of #12 (window glow while it slides in, at most 21/255) and three
  frames of #08 (33 pixels, at most 7/255). This can't be seen in playback.
