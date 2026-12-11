# Renom changes to the motion-graphics engine

This folder is a copy of the `motion-graphics` skill (Renom.video's own engine),
run by `services/reel-worker/mograph_engine.py` as the back end of the AI edit.

Changes made here:

- **Zoom mode `out`** (`scripts/mograph.py`: `seg_crop`, `base_filters`,
  `base_frame_pil`; documented in `references/spec.md`): a pull-back that starts at
  `scale` and eases to 1.0 over `ramp`, the reverse of `smooth`. Renom's edits mix
  punch-ins, push-ins and pull-backs so videos don't all move the same way.

Everything else is as shipped by the skill. When the skill is updated, copy the new
version over this folder and re-apply the change above.
