# Design language, pacing and style presets

## Principles
- Graphics should feel intentionally designed, not automatically generated: strong hierarchy, generous negative space,
  consistent alignment, one accent colour.
- Use visual storytelling, not decoration. Each graphic must make the spoken point easier to grasp or to remember.
- Use the creator's brand colours and fonts when provided (`brand`). Otherwise the presets' neutral charcoal, white type
  and a restrained gold or blue accent.
- Don't use cartoon icons, stock imagery, glow, heavy gradients, 3D, spins, bounces, glitch effects or template-style transitions. The exceptions are the two
  social-reel styles (`sage_proof`, `grid_stack`), which use a soft bloom on keywords and captions and, in sage_proof, blur-through
  and one-frame negative-flash cuts on purpose. Keep those effects inside those styles.
- Never use colour alone to carry financial meaning. Every bar, segment and highlight has a text label (the engine enforces bar labels).
- Keep text short. Write the minimum words the viewer must read, never the transcript. Captions already carry the speech.
- Keep graphics off faces and clear of the captions (the engine does this automatically; `check` warns about the rest).

## Animation
- Reveal information progressively, in the order the speaker introduces it (`cues` from words.json).
- The default motion is the masked rise: text slides up from behind an invisible edge with expo-out easing, plus subtle
  scale, position and opacity changes. Related parts stagger by 0.07–0.16 s.
- Entrances take 0.3–0.6 s and exits 0.25–0.45 s, depending on the preset. Hold important information long enough to read, and extend
  the hold for dense graphics rather than speeding up.
- Nothing moves while the viewer needs to study numbers. Counters and line draws settle, then hold still.
- Don't use rapid flashing, aggressive zooms, distracting bounce or constant motion.

## Pacing and composition
- For short-form, consider a meaningful visual change every 4–7 s, but never force one. Changes can be closer together or much
  further apart when the content calls for it.
- Alternate talking head, overlay, split-screen and full-screen. Return to the speaker for credibility, personality,
  emotion and direct address (the hook's payoff, the personal story, the CTA delivery).
- Use full-screen when it substantially improves comprehension (decompositions, comparisons, charts, flows). The speaker's
  audio continues; come back at a natural beat.
- Use split-screen when the face matters *and* there's something to build (checklists, timelines).
- Use cut zooms (about 1.1–1.2×) to mark emphasis or hide a jump cut. Alternate the framing and never stack identical zooms.
- Pause tightening: shorten silences over 0.6 s to about 0.3 s. Cut fillers and false starts. Keep pauses that are
  doing rhetorical work (before a reveal, after a hard truth).
- Reading time: about 0.3 s per word plus 1 s, and at least 1 s of hold after the last reveal. Mobile-first legibility means type that looks
  "too big" on a laptop is usually right.

## Style presets (internal creative options; never ask the creator to pick)
| preset | character | use for |
|---|---|---|
| `executive_minimalist` (default) | restrained motion, elegant type, charcoal and gold, dissolves | trusted-advisor commentary, executive audiences |
| `financial_intelligence` | the same restraint, data-forward, slightly brighter accent | tax, equity compensation, investing, retirement education |
| `cinematic_editorial` | near-black, larger statements, slower reveals, longer dissolves, plain captions | personal stories, insights, thought leadership |
| `high_retention_social` | Black weight type, word-pop reveals, box captions, hard cuts, 1.18 zooms | short social clips with a strong hook |

| `sage_proof` | near-black green, sage keywords with a soft bloom, designed captions instead of running captions, money counters, crumpled-paper boards, growth charts, glass proof frames, blur-through and negative-flash cuts | creator proof-of-results reels (income, client wins, case studies). Follow `style-social-reels.md` |
| `grid_stack` | speaker in a rounded 16:9 card on a white or black grid board, 1–3 word Montserrat Black captions beside the card, product screen recordings stacked below, hard cuts between light and dark boards | product/demo ads, software walkthroughs, B2B explainers. Follow `style-social-reels.md` |
| `contextual_editorial` | forest/ivory/gold, high-contrast serif keywords, heavy-sans and italic pairings, monospace figures, caption strips, 150–350 ms scale-ins, hard cuts, ivory cards over footage | creator-style reels, art-directed thought leadership. Follow `style-contextual-editorial.md` |

Contextual Editorial timing: text 150–300 ms (ease-out cubic), cards 200–400 ms (ease-out quart), logos 200–300 ms (slight back),
counters 0.5–1.2 s, line draws 0.2–0.5 s, staggers 60–120 ms, exits 100–200 ms, interruption phrases 250–800 ms with hard cuts.
Never animate every word. Pick the one word or phrase that carries the sentence.

Social-reel timing (`style-social-reels.md`): sage_proof keywords 0.25–0.3 s rise or 0.32 s scatter, tail words every 0.15–0.25 s
as spoken, counters 1.0 s (expo-out), chart draws 2–3 s, polaroids 0.36 s each about 0.5 s apart, blur-throughs 0.2–0.3 s;
grid_stack captions replace every 0.35–0.7 s with an 80–100 ms pop, everything else hard cuts.

Blend only when the presets share a design language (for example executive_minimalist with financial_intelligence components).
Avoid sacrificing trust for retention.

## The 401(k) example (from the playbook)
Dialogue: "You might have a million dollars in your 401(k), but that doesn't mean you have a million dollars to spend."
→ a full-screen `number_decomposition`. No rate was spoken, so use the **conceptual** version: total "$1,000,000", part
"Potential taxes" with `amount: null`, and the result "After-tax value" ("Depends on your situation"). Cue the total on
"million", the parts on "but"/"doesn't", and the result on the second "million". The numeric version
(30%, $300,000, $700,000) only goes in when the creator supplied or approved the hypothetical. Then mark the scene
`hypothetical: true`, add `approved_figures`, and include the disclosure "Hypothetical 30% effective tax rate. Actual taxes vary."
