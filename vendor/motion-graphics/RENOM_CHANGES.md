# Renom changes to the motion-graphics engine

This folder is a copy of the `motion-graphics` skill (Renom.video's own engine),
run by `services/reel-worker/mograph_engine.py` as the back end of the AI edit.

Changes made here:

- **Motion 19** (`scripts/mg_motion19.py`) registers the readout, step and
  topic component `motion19` and the multi-part `motion19_story`. The latter
  draws the editorial headline, message pair, envelope, checklist and closing
  icons. The worker supplies text and absolute reveal times in `params.cues`.
  The layout engine accounts for the face track, caption band and bottom
  controls on vertical video. All type and shapes render locally.

- **Zoom mode `out`** (`scripts/mograph.py`: `seg_crop`, `base_filters`,
  `base_frame_pil`; documented in `references/spec.md`): a pull-back that starts at
  `scale` and eases to 1.0 over `ramp`, the reverse of `smooth`. Renom's edits mix
  punch-ins, push-ins and pull-backs so videos don't all move the same way.

- **Bounded memory on long videos** (`scripts/mg_core.py`: `detect_faces`;
  `scripts/mograph.py`: `segment_input`, `apply_cuts`, `base_filters`, `render`):
  face detection reads frames from ffmpeg one at a time instead of loading the whole
  video, and each kept segment gets its own seeked ffmpeg input instead of one
  `split` into many `trim`s (which buffered decoded frames for the whole video).
  On a 90 s video peak memory fell from about 11 GB to 1.8 GB with frame-identical
  output. Encoder threads are capped by `MOGRAPH_THREADS` (default 8).

- **Text never blends into the background** (`scripts/mograph.py`: `legibility_pass`, run before
  every render and still; `scripts/mg_core.py`: `rel_lum`, `contrast`, `fit_contrast`, `add_halo`;
  `scripts/mg_components.py`: element `halo`, `retone`, per-phrase caption colours, disclosure shadow).
  Every graphic that draws text straight onto the picture (captions, panel-less overlays such as
  stat captions, disclosures) is drawn on the real frames behind it and each line of text is scored
  for contrast against the pixels under it. Below 3:1 it is recoloured for that background (dark ink
  on light, light text on dark; accents darkened or lightened with their hue kept), and if the
  background is mixed and it still doesn't read it gets a soft contrasting backing. Captions are
  judged per run of phrases, since the background changes under them. `MOGRAPH_LEGIBILITY=0` turns
  it off. Each change is logged as `[mograph] legibility: ...`.

- **Captions never sit on a graphic** (`scripts/mograph.py`: `keep_captions_clear`, end of `build`).
  For every stretch where an overlay graphic would cover a caption track (explicit positions, and on
  grid_stack boards, where captions follow the speaker card), the captions move to the nearest clear
  spot for that stretch: above the card, then just below or above the graphic, never over the face.
  With no clear spot they stay hidden until the graphic leaves.

- **Enterprise caption standard** (caption audit; `scripts/mg_text.py` new, `scripts/mg_components.py`:
  `Captions` rewritten, `scripts/mg_core.py`: `add_shadow`, `glow_text`, style tokens,
  `scripts/mograph.py`: `keep_captions_clear`, `check_captions`, safe zone, overlay clamp, `split_area`,
  `scripts/mg_social.py`: `CanvasFrame`).
  - One caption identity in every look ("Advisor Standard"): Inter Display Bold, sentence case (no
    auto-uppercase), white with a soft shadow stack instead of a hard black outline, the spoken word
    cross-fades to the accent, phrases fade and rise in over 0.16 s with no per-word bounce; 64 px on
    9:16 / 48 on 16:9, at 70% / 86% down, at most 72% of the width (inside the 13% right rail that
    platform buttons cover). `reveal` is retired (draws as `highlight`); sage_proof and
    high_retention_social use the house style; `stack` without a board draws as `highlight`.
    Strip: 64 px serif on a 92% bar with padding from real letter bounds. Box: accent box sized to
    the letters, normal word spacing. `keywords` stay in the accent colour.
  - Phrasing (`mg_text`): words are cleaned first (401 (k) joined, um/uh dropped, stutters
    collapsed, finance spellings such as IRA and Roth), then broken by a small dynamic program:
    phrases end at punctuation and pauses, never on a function word, never split "$1.5 million" or
    a name, hold at least 0.8 s (no blank flicker between phrases), and wrap to two balanced lines;
    a word too long for the box shrinks the phrase instead of overflowing.
  - Glow fix: `glow_text` blurred straight RGBA, which turned a white glow grey; it now blurs the
    alpha mask under a solid colour.
  - Calm placement: `keep_captions_clear` widens each stretch to whole phrases (no mid-sentence
    jump), merges stretches under 2.5 s apart, holds a moved caption at least 2 s, picks the nearest
    clear spot, and treats disclosures, the logo, the speaker card and (on boards) full-screen and
    split graphics as obstacles. A hidden stretch is a WARN, not silent.
  - Caption QA gate (`check_captions`, part of `check`): spoken words with no caption, captions on
    a graphic, captions outside the safe zone, flashed and very fast phrases.
  - Graphics with an explicit position are kept inside the frame; split-screen on a grid board no
    longer hides the speaker, and a board with the card switched off no longer covers them.

Everything else is as shipped by the skill. When the skill is updated, copy the new
version over this folder and re-apply the changes above.
