# Renom's changes to reel-effects

Upstream: https://github.com/adamgodigital/claude-reel-effects (commit in ../reel-effects.UPSTREAM_COMMIT), MIT (see LICENSE).

- `scripts/fx.py`: a `shadow` caption style (plain white heavy sans with a soft
  shadow, 1-3 words, the line swaps in at once, a keyword on a brick-red rounded
  box), Renom's house caption style. Search for "Renom" in the file.

- `scripts/fx.py`: five effects matched to the studio's reference reel, in the
  "Renom additions" section: `duo-words` (two lines behind the head, accent
  second line, bold/mono/serif, optional outline), `info-card` (label, title,
  up to three points, top third behind the head), `question-bar` (a client's
  question types out, the send button lights up), `topic-chip` (an icon drawn
  in code plus a word, above the head) and `slider-panel` (sliders glide to
  numbers said, counting up).

Everything else is as upstream. The logo-link effect is not removed here; Renom's
worker (services/reel-worker) refuses it.

## Graphics never hide behind the head (Dec 2026)
On tightly framed talking heads (the head near the top of the frame) graphics set "behind you" were mostly
swallowed by the head. `fx.py` now test-draws each effect once it is fully on screen (`plan_layout`), finds the
parts the head would hide (plus anything touching them, like a crayon or a strike line), and moves that group as
one to the clearest space around the person: beside the head, or in front of the chest just under the chin.
Moved graphics over the body are drawn in front, and the captions drop below them (`c.cardbot`). Scatter and
full-scene effects (`NO_MOVE`) are left alone. Tests: `services/reel-worker/tests/test_layout.py`.

## Variety: looks, grades and camera moves (Dec 2026)
- New camera moves: `punch-cut` (a hard cut to a tighter shot, left/right/centre, like a second camera),
  `zoom-out` (starts close, pulls back to wide) and `drift` (a slow continuous zoom in or out).
- New grades: `film` (teal and orange), `bright` (clean, airy) and `natural` (barely there); the `moody`
  effect's vignette is lighter for bright and natural.
- The worker's planner picks one of seven looks per video (cinematic, bold, editorial, clean, film, mono,
  natural), each with its own grade, caption style, accent colour, lead graphics and camera moves, and avoids the
  advisor's last three looks and their recently used graphics. A camera pass keeps the framing changing every few
  seconds, starting moves on new spoken lines.

- **Captions on light backgrounds** (`scripts/fx.py`: `light_behind`, `cap_word_imgs(dark=)`): the
  clean, bold and shadow caption styles look at the frame behind each caption line when it first
  shows; if it is mostly light, that line uses near-black letters with a soft white glow (keywords
  in a dark gold) instead of white letters with a dark shadow.

- **One caption look in the fallback engine** (`scripts/fx.py`: `fx_captions`, `cap_blocks`,
  `cap_word_imgs`, `cap_pill`): clean, bold and pill are retired and draw as the house style
  (white sans, sentence case, soft shadow, keywords in the gold accent, centred at 70% down on 9:16
  and never into the platform-button band); grey stays as the minimal option at 54 px. Blocks no
  longer break at every comma or end on "the"/"your"/"and" when cut for length.
