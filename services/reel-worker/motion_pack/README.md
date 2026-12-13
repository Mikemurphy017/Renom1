# Motion Pack

Twelve animated graphics for Renom videos, kept apart from the existing edit, caption and
render code. Nothing in the worker uses this module yet. It will be switched on in a later
phase, behind `MOTION_PACK_ENABLED` (off by default).

## Status

Phase 1: standalone HTML previews. There is no app integration and no renderer yet.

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
| 01 | `01-karaoke-captions.html` | 9:16 | `text` or `words` [{w, s, e}], `highlight`, `textColor`, `outline`, `position` |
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
An `avatar` or `cover` image must be the customer's own.

## How a template works (for the Phase 2 renderer)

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
- **Some frames can differ by a pixel or two between renders.** Large soft shadows can come
  out a few levels different. Chrome's deterministic raster settings remove nearly all of it;
  Phase 2 will pin these settings in the renderer.
