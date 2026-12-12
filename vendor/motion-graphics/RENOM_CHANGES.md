# Renom changes to the motion-graphics engine

This folder is a copy of the `motion-graphics` skill (Renom.video's own engine),
run by `services/reel-worker/mograph_engine.py` as the back end of the AI edit.

Changes made here:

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

Everything else is as shipped by the skill. When the skill is updated, copy the new
version over this folder and re-apply the changes above.
