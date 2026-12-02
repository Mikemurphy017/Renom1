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
