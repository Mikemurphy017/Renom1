# Edit spec reference (engine v2)

One JSON file. Paths are relative to the spec. **All times are source-video seconds**: read them from words.json.
The engine applies cuts first and maps every time onto the output timeline itself.

```json
{
  "input": "talk.mp4",
  "output": "talk_edit.mp4",
  "words": "talk.words.json",
  "style": "executive_minimalist",
  "brand": {"accent": "#1F6FEB", "logo": "logo.png"},
  "format": {"aspect": "9:16"},
  "tighten_pauses": {"max_gap": 0.6, "keep": 0.3},
  "cuts": [[13.40, 13.84]],
  "approved_figures": ["$2,400", {"figure": "30%", "hypothetical": true}],
  "captions": {"style": "highlight"},
  "logo": {"position": "top-right"},
  "progress_bar": false,
  "disclosures": [{"text": "For educational purposes only. Not tax advice.", "start": 0, "end": 4}],
  "audio": {"normalize": true, "lufs": -16},
  "scenes": [ ... ]
}
```

## Top-level keys
| key | default | meaning |
|---|---|---|
| input / output | - / `<input>_edit.mp4` | source and final video |
| words | none | words.json (or .srt). Drives captions, speech-synced cues, EDL spoken_text and the accuracy check |
| style | executive_minimalist | `executive_minimalist`, `financial_intelligence`, `cinematic_editorial`, `high_retention_social` or `contextual_editorial` |
| brand | {} | design-token overrides: `bg`, `panel`, `panel_alpha`, `accent`, `text`, `muted`, `negative`, `positive`, `neutral`, `font_display`, `font_bold`, `font_semibold`, `font_regular`, `radius`, `logo`, plus motion tokens `intro`, `outro`, `stagger`, `reveal` (mask, word, pop), `transition` (dissolve, cut), `transition_time`, `zoom_scale`, `caption_style`, `headline_size` |
| format | source | `{"aspect": "9:16"/"16:9"/"1:1"/"4:5"}` or `{"width", "height"}`, optional `fps`. A different aspect triggers a face-centred reframe |
| tighten_pauses | off | shortens every silence over `max_gap` to `keep` seconds, trims lead-in silence, and trims the tail to `tail` (0.6 s) after the last word |
| cuts | [] | `[[a, b], …]` source ranges to remove (fillers, false starts, true repetition) |
| zooms | [] | extra punch-ins `{start, end, scale, mode: cut/smooth, focus: [x, y]}` (scenes can carry `zoom` instead) |
| approved_figures | [] | numbers the creator explicitly supplied or approved. Strings, or `{figure, hypothetical: true}` |
| captions | on when words exist | `false`, or `{style: highlight/box/reveal/plain/strip, max_words, uppercase, size, position (centre-y fraction), stroke, color, active_color, font, highlight (strip only)}`. `strip` is a forest bar per line with ivory serif text and phrase replacement, the default in contextual_editorial |
| logo | off | `true`, or `{path, position, height, opacity}`. Hidden automatically during full-screen scenes |
| progress_bar | off | `true`, or `{position: top/bottom, height, color}` |
| disclosures | [] | persistent footnotes `{text, start, end, position: bottom/top, size}` |
| audio | normalize to -16 LUFS | `{normalize: false}` to keep the levels untouched |
| speaker_y | 0.40 | where the face centre sits vertically after reframing (0.5–0.6 opens space above). It only moves within the crop's vertical room. Per scene too |
| face_detect / face_track | auto | `false` to skip, or a path to an existing `.faces.json` |
| words_verified | false | set to true after you spot-check timings against the audio |

## Scenes
```json
{"scene_id": "balance_vs_spendable", "start": 5.35, "end": 12.2,
 "layout": "full_screen", "component": "number_decomposition",
 "purpose": "Separate account balance from spendable wealth.",
 "accuracy_notes": "No tax rate stated; conceptual split.",
 "params": { ... }, "cues": "inside params",
 "hypothetical": false, "data_source": null,
 "caption_behavior": "show", "zoom": null,
 "position": "auto", "scale": null, "transition": "dissolve", "background": null,
 "intro": null, "outro": null, "speaker_side": "left"}
```
- **layout** is one of:
  - `talking_head`: no graphic; may carry `zoom`.
  - `overlay`: a card over the speaker. `position: "auto"` keeps it off the face and away from the captions; you can also name a spot (`center-right`, `upper`, `lower`, `top-left`, `above-captions` …) or give `[x, y]` fractions.
  - `full_screen`: opaque background with the speaker's audio continuing. Dissolves in and out (`transition: cut` for a hard cut).
  - `split_screen`: the speaker moves to one half (`speaker_side`: left/right on 16:9, top/bottom on 9:16), and the graphic fills the other half. On vertical video the captions move to the seam automatically.
- **zoom**: `true` (uses the style's `zoom_scale`) or `{scale, mode: "cut"|"smooth", ramp, focus}`. Cut zooms keep the face at about 40% height. Graphics never zoom.
- **cues**: absolute source times (from words.json) at which each part reveals. If you omit them, parts reveal on an even default stagger. Always set them for lists, timelines, decompositions and comparisons.
- **scale**: overrides automatic sizing (overlays ≈0.78 landscape / 1.0 vertical; full and split screens grow to fill the space).
- **caption_behavior**: `show` (the default; full-screen graphics keep clear of the caption band) or `hide`. End cards hide captions by default.
- **hypothetical**: marks illustrative numbers. Requires `params.disclosure`.
- **footage**: `{"bw": true, "blur": 6, "darken": 0.35}` changes the speaker footage for this scene (black-and-white for serious moments, blur for disruption, darken for type contrast).
- **surface**: `dark` (the style's dark panels) or `light` (ivory card with forest ink). Overlays in contextual_editorial default to `light`. Use `light` with full_screen for an ivory canvas (for example a flowchart).
- **behind_subject**: `true` draws the graphic behind the speaker, who is matted on top. It needs `ai-edge-litert`, and falls back to drawing in front with a warning.
- **data_source**: says where creator-supplied chart data came from. It authorizes that scene's numbers and is recorded in the EDL.

## Components (params)
Every params object accepts `cues`. Text fields are short: write the words the viewer must read, not the transcript.

**kinetic_text** (aliases `headline`, `question`, `statement`): `text`, `kicker`, `emphasis` [words in the accent colour, underlined after the reveal],
`underline` (true), `align` (center/left), `size`, `max_lines`, `reveal` (mask, word or pop; defaults from the style), `stroke`. Cues: one per line.

**counter** (alias `stat`): `value` ("$1.5B", "37%", "2,400"; counts up, keeping prefix, suffix and decimals), `count` (true; false for values that shouldn't count, like "2 years"),
`count_time` (1.2), `label`, `sublabel`, `disclosure`, `size`.

**number_decomposition**: `total {label, display, amount}`, `parts [{label, amount|null, display?, tone: negative|neutral}]`,
`result {label, display?, note?}`, `disclosure`. Cues: [total, bar, each part, result].
- *Conceptual* (any amount null): shows "− Potential taxes: Varies" and "= After-tax value: Depends on your situation", with no proportional bar. Use this when the speaker gave no rate.
- *Numeric* (every amount given): shows an exactly proportional bar, and the remainder is computed for you. The numbers must be spoken or approved, and a disclosure is required if they're hypothetical.

**comparison**: `baseline`, `left {title, value, points[]}`, `right {…}`, `highlight` (left/right), `highlight_label`, `difference`.
Cues: [baseline, left, right, highlight+difference]. It stacks vertically on narrow frames.

**bar_chart**: `title`, `data [{label, value, display?, highlight?}]`, `value_format` (template such as "$0M", "0%", "$0.0K"), `orientation`
(auto/vertical/horizontal), `source_note`. Bars always grow from a zero baseline, and every bar is labeled. Cues: one per bar.

**line_chart**: `title`, `points [{x, y, display?}]`, `y_format`, `y_min` (0), `y_max` (auto, rounded), `area` (true), `annotate_last` (true),
`annotations [{index, text}]`, `draw_time`, `source_note`.

**timeline**: `title`, `items [{label, detail}]`, `orientation` (auto). Cues: one per milestone.

**cards**: `title`, `items [{title, body}]`, `numbered` (true), `columns` (auto). Cues: one per card.

**checklist** (alias `bullets`): `title`, `items []`, `marker` (check, number or dot). Cues: one per item.

**flowchart**: `nodes [{id, label, kind: step|decision|end}]`, `edges [{from, to, label}]`, `direction` (auto/right/down). Nodes reveal level by level, and arrows draw into each node as it appears. Cues: one per node in reveal order.

**definition**: `term`, `part`, `definition`, `example`.

**image**: `path`, `caption`, `border` (none, accent or a colour), `radius`.

**lower_third** (overlay element): `name`, `title`, `style` (bar or clean), `name_size`, `title_size`; scene `position` (bottom-left).

**callout** (overlay element): `label`, `target [x, y]` as frame fractions, `size`.

**end_card**: `headline`, `subline`, `button`, `logo` (true). Always full-screen.

### Contextual Editorial primitives (any style; they inherit its tokens)
**editorial_word**: `text` (one keyword, fitted to `width`, default 0.72 landscape / 0.84 vertical; uppercase serif) or **mixed_type**: `parts [{text, role: serif|heavy|italic|mono|sans, size?, upper?, color?}]`. Cues: one per part. Optional `shadow` (units).

**interruption**: `phrases [{text, size?, role?}]` (or `text`). Cues: one per phrase (hard cut on each). Always full-screen with a hard cut. Hold each phrase 0.25–0.8 s.

**prompt_bar**: `stages [{text, at}]` (the cumulative text, fully typed by source time `at`) or `text`, `type_start`, `send_at`, `placeholder`, `label`, `variant` (prompt or comment), `size`.

**logos**: `items [{path | text, strike_at?}]`, `height` (130), `tilt` (1.0). Cues: one per item.

**ledger**: `title`, `stage_labels []`, `rows [{label, values [one per stage], format ("$0", "$0.00"), bad ("up"|"down"), total?}]`, `count_time`, `disclosure`. Cues: the source time of stage 2, 3 … (stage 1 shows on entrance).

**chapter**: `number`, `title`, `label` (for example "Lesson").

**chat**: `messages [{from: user|ai, text, at}]`, `typing` (true: dots before replies).

**follow_card**: `name`, `handle`, `avatar` (path), `follow_at`, `labels` (["Follow", "Following"]).

**collage**: `images [paths]` (3–7, creator-supplied), `stagger` (0.09). **mosaic** (or collage + `mosaic: true`) is a full-frame grid.

**screenshot**: `path`, `caption`, `crop [x0, y0, x1, y1]` fractions, `window` (true).

**inset_video**: `path`, `label` (for example "1:05 of raw footage"), `start_in` (s). The clip plays muted inside the frame.

## Outputs of `render`
- `<output>.mp4`: H.264, AAC 48 kHz, loudness-normalized, `+faststart`.
- `<output>.edl.json`: one row per scene **and** per uncovered talking-head stretch, with the EDL fields from the playbook, plus
  `cuts_source_s`, the caption band, frame, durations and every issue raised by `check`.
- `<output>.qc.json` + `<output>_qc/qc_contact_sheet.png`: the automated checks, and frames from each graphic for visual review.
