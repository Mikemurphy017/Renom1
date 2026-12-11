# Financial accuracy and compliance guardrails

## Rules (from the Renom playbook)
- Don't introduce unsupported statistics, projections, returns, guarantees, testimonials, tax rates or claims.
- Preserve the distinctions between pre-tax and after-tax, nominal and real, hypothetical and actual, and balance and income.
- Use only source-grounded or explicitly authorized numbers. Label assumptions and hypotheticals prominently.
- Check calculations, units, axes, dates, proportions, labels and rounding before rendering.
- Don't visually imply guarantees, imply that hypothetical results are actual, or show credentials or experience not in the source.
- Keep approved disclosures intact and readable. Never crop, obscure or shorten them in a way that changes meaning.
- Flag misleading or unverifiable source claims for human review. Editing checks are not regulatory approval.
- Write the designation as "CFP®" in graphics.

## What `mograph.py check` enforces
| Check | Severity |
|---|---|
| Every figure in a graphic (text and numeric fields) must match a value spoken in the transcript ("a million" = $1,000,000; "thirty percent" = 30%), an `approved_figures` entry, or a scene `data_source` | error |
| A scene using a hypothetical approved figure, or marked `hypothetical`, must have `params.disclosure` | error |
| In a number decomposition, the parts may not exceed the total, and amounts may not be negative. The remainder is always computed, never typed | error |
| Bar charts: every bar is labeled, values are non-negative, and the baseline is always zero | error |
| Line chart with a non-zero y_min | warning (label it clearly) |
| Reading time and hold after the last reveal | warning |
| A graphic covering the speaker's face, overlapping graphics, leaving the safe zone, or an empty full screen | warning |

Simulated interfaces (`prompt_bar`, `chat`, `follow_card`) are labeled in the EDL as illustrative. Never show fabricated engagement
(comment counts, follower numbers, reviews) or put words in a real person's mouth. Logos, screenshots, collages and inset
videos must be the creator's own or supplied, and are never invented. Timecodes like "1:05" and zero values aren't treated as figures.

Product and form names are ignored as figures: 401(k), 403(b), 457(b), 529, 1031, 1035, 1040, 1099, W-2, "Form …", "Section …".
Years on line-chart axes are allowed. Derived values (the decomposition remainder, chart axis ticks) aren't checked,
because the engine computes them from checked inputs.

## When check fails
- An unsupported figure: remove it, use the spoken wording, or ask for approval only when the figure is essential. Otherwise use
  the conceptual treatment and move on.
- A claim the speaker makes that looks unverifiable or misleading (for example "guaranteed returns"): don't amplify it
  with a graphic. Note it in the scene's `accuracy_notes` and in the delivery notes for human review.
- Never pass `--force` to get past an accuracy error.
