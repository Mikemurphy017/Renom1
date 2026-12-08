# Renom's copy of the motion-graphics skill

This folder is the `/motion-graphics` skill (Renom.video AI content editor and motion graphics director),
vendored so the reel worker (`services/reel-worker`) can run it on every customer take. `SKILL.md` and
`references/` are the instructions Claude follows there (see `services/reel-worker/director.py`), and
`scripts/` is the engine it checks and renders with. Keep it in step with the skill: when the skill
changes, copy the new version over this folder and re-apply the changes below.

## Changes
- `scripts/mg_components.py`, `number_decomposition`: a row whose label and value don't fit on one line
  (for example "After-tax value" + "Depends on your situation" on a 9:16 frame) now puts the value on its
  own line under the label instead of drawing the two over each other. Search for "Renom".
