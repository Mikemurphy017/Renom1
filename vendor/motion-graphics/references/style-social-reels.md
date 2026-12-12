# Social-reel styles: Sage Proof and Grid Stack (style reference)

Two creator-reel looks taken frame by frame from two reference screen recordings (Dec 9, 2026). Use this file whenever a spec
uses `"style": "sage_proof"` or `"style": "grid_stack"`, or borrows their primitives. Measurements are taken from the recordings
and scaled to a 1080×1920 frame. Colours were sampled from the frames and then rounded to clean values, so treat them as
recreation values, not the original project settings.

| Reference | What it is | Engine style |
|---|---|---|
| Reel A (≈28 s, 9:16, "Before & After" showcase of a talking-head edit about selling AI websites) | Proof-of-results edit: designed captions, money counters, paper boards with photo cards, a growth chart, a "cash collected" proof frame | `sage_proof` |
| Reel B (≈45 s, 9:16 ad for an AI appointment-setting product) | Product ad: speaker in a rounded card on a grid board, word-by-word heavy captions, product screen recordings stacked under the speaker | `grid_stack` |

## Engine map

| Guide | Engine (`component` / feature) | Notes |
|---|---|---|
| SP01 lead + keyword + typed tail ("nobody / **believes me** / when I tell them that they…") | `stat_caption` (`key_reveal: rise`) | overlay at chest height, `position: [0.5, 0.6]` |
| SP02 scattered-letter keyword ("selling / **AI websites**", "to / **pool companies**") | `stat_caption` (`key_reveal: scatter`) | letters land in random order, then the bloom arrives |
| SP02b count-up keyword ("like Steven, who made / **$20,000**") | `stat_caption` (`key_reveal: count`) | figure must be spoken or approved |
| SP02c eyebrow counter ("MAKING / **$10,000** / a month") | `stat_caption` full_screen: `lead_upper`, `lead_tracking: 6`, `key_reveal: count`, `tail_align: right`, `align: center` | over a dark bg or a creator-supplied money B-roll |
| SP03 pill caption ("LET ME BE [CLEAR] WITH YOU", "SELLING [AI WEBSITE] SYSTEMS") | `pill_caption` | the pill wipes open, then its word lands |
| SP04 polaroid board ("such as" + Roofing / HVAC / Plumbing cards) | `polaroids` | creator-supplied photos only |
| SP04b keyword on paper ("selling / **AI websites**" in dark green) | `stat_caption` full_screen with scene `background: "paper"` | the key turns `ink_accent` on light surfaces |
| SP04c website mockup + AI chat widget on paper | `screenshot` (real) + `chat` (simulated) over `background: "paper"` | never invent a client's website |
| SP05 growth chart ("I've made $1,400,000", 6 months / **12 months** / all time) | `growth_chart` | needs `data_source` (the creator's real dashboard) |
| SP06 glass proof frame + deposit notification ("cash collected", "+$20,000.00") | `proof_frame` + scene `footage: {bw, darken}` | simulated UI; real, approved amount only |
| SP07 B-roll lower caption ("local businesses") | `stat_caption` with only `lead`, or `kinetic_text` small | small lowercase, bottom third |
| SP08 blur-through cut | spec `transitions: [{at, type: "blur"}]` | speaker footage only |
| SP09 one-frame negative flash | spec `transitions: [{at, type: "invert"}]` | at hard topic cuts, at most 2–3 per reel |
| SP10 iris / box wipe | not built (use a cut, SP08 or SP09) | |
| GS01 grid board + speaker card | spec `canvas` (+ scene `card_y`, `card_width`, `card_zoom`, `card: false`) | `CanvasFrame` draws the board with a rounded window |
| GS02 light/dark board flip | scene `canvas_mode: "dark"` | hard cut, usually when the topic turns to the product |
| GS03 stacked word captions | captions `style: "stack"` (grid_stack default), scene `caption_side: above/below` | Montserrat Black, 1–3 words |
| GS04 product screen recording under the speaker | `screenshot` or `inset_video` overlay at `position: [0.5, 0.66]`, `width: 0.86` | real recordings only |
| GS05 full-bleed product pan (dashboard, calendar) | `inset_video` full width, or `image` full_screen of a real recording | caption_behavior `hide` |
| GS06 hook split around the card ("i can't" above / "lie to" below) | two short scenes: `caption_side: above`, then `below` | |
| GS07 accumulating caption ("in the last" / "7-days" / "alone.") | not built; approximate with `caption_side` flips | |

---

# Part 1: Sage Proof (reel A)

## 1. Identity

A calm, premium "receipts" edit. The speaker stays the anchor; every few seconds a designed caption, a number or a piece of proof
takes over. Running captions stay on in the house caption style (Renom) with the sage accent; the words that matter are also set as type.

| Colour | HEX | Use |
|---|---|---|
| Near-black green | `#0E1310` | full-screen backgrounds (counters, charts) |
| Sage | `#B8D4AC` | keywords, counters, active chip, polaroid label chips, notification icon |
| Soft white | `#F4F6F1` | lead-in and tail words, chart line |
| Muted sage grey | `#9AA79A` | axis labels, inactive chips, notification titles |
| Cream | `#E9EEE4` | pill fill |
| Ink | `#111A17` | pill text, chip text |
| Forest ink | `#2E4A36` | keywords on paper |
| Paper | `#D9D2C5` | crumpled-paper boards |

Type: Inter Display Bold for keywords and figures (tight, slightly condensed feel), Inter Medium for small words, Inter SemiBold
uppercase for pill captions. One bloom: keywords and counters carry a soft same-colour glow (radius ≈14 px, ≈55% strength).

## 2. Designed captions (SP01–SP03)

The caption is a three-tier block, left-aligned, sitting on the speaker's chest (centre ≈ 58–62% down the frame):

| Tier | Size (1080 wide) | Behaviour |
|---|---|---|
| Lead-in ("nobody", "selling", "in the last", "like Steven, who made") | 34–40 px, white, sentence case | fades up as it is spoken |
| Keyword ("believes me", "AI websites", "one year", "first month", "pool companies") | 120–160 px, sage, bloom | rise: 92%→100% scale, 0.28 s, ease-out quart. Scatter: letters land in random order over ≈0.32 s, each from 125% scale, then the bloom |
| Tail ("when I tell them that they could be") | 34–40 px, white | typed one word at a time exactly as spoken, no animation beyond a 80 ms fade |

Rules:
- One keyword per sentence. The keyword is the payoff word, never a filler ("believes me", not "nobody").
- Use scatter for product or category names (AI websites, pool companies), rise for emotional phrases, count for figures.
- Pill captions (SP03) are the alternative for an instruction or a definition: uppercase SemiBold ≈52 px, white, with one word or
  short phrase in a cream pill. The pill wipes open in ≈0.2 s, then the word lands. Use them for "LET ME BE CLEAR" moments.
- Captions replace each other with hard cuts. Never two designed captions on screen at once.

## 3. Numbers (SP02c, SP05)

- **Eyebrow counter**: tracked caps eyebrow ("MAKING", +6 px tracking), the figure counting from $0 to its value in ≈1.0 s
  (expo-out), then a small right-aligned suffix ("a month") once it lands. Sits on a dark money B-roll in the reference; on
  `#0E1310` when no B-roll is supplied.
- **Growth chart**: eyebrow "I've made", a large counter, period chips (6 months / **12 months** / all time, active chip sage),
  a thin white line with a sage glow and a soft sage area fading to the baseline, a glowing head dot, axis labels on the right
  ($375K, $750K, $1.1M, $1.5M) and month initials along the bottom. The counter tracks the line's head and lands exactly on the
  final figure when the line reaches December. Draw time 2–3 s.
- Every number on screen is grounded: spoken in the video, in `approved_figures`, or covered by the scene's `data_source`.

## 4. Proof (SP04, SP06)

- **Polaroid board**: crumpled-paper background, a small centred title ("such as"), then 2–4 photo cards in a zigzag (left, right,
  left), each tilted 2–4°, with a sage label chip ("Roofing") and a muted "01 · local business" line. Each card drops in from a
  blur (≈22 px → 0) and 114% scale over 0.36 s, about 0.5 s apart, timed to each example as it is said.
- **Proof frame**: the footage goes black and white and darker, a thin white glass rectangle scales in (105%→100%) over the
  evidence with a small white tag ("cash collected") on its top edge, then a dark rounded notification slides up from the bottom
  (sage "$" icon, "BANK", "Deposit received", the amount). Simulated UI: it illustrates a real, creator-confirmed number and is
  labelled in the EDL.

## 5. Transitions and rhythm

- Hard cuts by default. Two accents: a **blur-through** (0.2–0.3 s defocus into the next shot) when moving between speaker and
  B-roll or boards, and a **one-frame negative flash** on the biggest topic turns (2–3 per reel at most).
- The reference changes visual state every 1.5–3 s. The speaker returns between every graphic beat.
- The reel loops: its last beat cuts back into the opening line ("nobody believes me…") so the replay feels continuous. When the
  script allows, end on a line that leads into the hook.

## 6. Reel A timeline (approximate, from the recording)

| Time | Beat | Treatment |
|---|---|---|
| 0.0–1.6 | "such as" roofing, HVAC | polaroid board, cards drop in from blur |
| 1.7–2.3 | cut to speaker | blur-through |
| 2.3–3.6 | "nobody believes me when I tell them that they…" | SP01 rise, tail typed |
| 3.7–6.3 | "making $10,000 a month" | blur to dark money B-roll, MAKING eyebrow counter $0→$10,000, "a month" |
| 6.3–7.9 | "selling AI websites" | paper board: forest keyword, website mockup, AI chat widget typing |
| 8.0 | | one-frame negative flash |
| 8.3–9.3 | "let me be clear with you" | pill caption, pill on CLEAR |
| 9.7–10.4 | "in the last one year" | SP01 rise |
| 10.5–13.3 | "I've made $1.4M" | iris wipe to dark, growth chart with tracking counter |
| 13.7–14.7 | "selling AI websites" | SP02 scatter |
| 15.0–16.0 | "local businesses" | night storefront B-roll, small lower caption |
| 16.3–19.0 | "such as roofing, HVAC, plumbing" | paper board slides in, three polaroids |
| 19.3–21.0 | "like Steven, who made $20,000" | blur-in to speaker, tail typed, $9,760→$20,000 count |
| 21.3–23.9 | proof | negative flash, B&W cash B-roll, glass frame "cash collected", deposit notification +$20,000.00 |
| 24.0–25.3 | "in his first month" | blur-in, SP01 rise |
| 25.7–27.3 | "selling AI website systems" | pill caption with a two-word pill |
| 27.3–28.7 | "to pool companies" | box wipe, SP02 scatter |
| 29.0 | loop | blur back into the opening |

---

# Part 2: Grid Stack (reel B)

## 7. Identity

A clean product-ad board. The speaker never fills the frame: he lives in a rounded 16:9 card on a graph-paper grid, with the
caption beside the card and the product underneath it. The board flips between white and black when the talk turns to the product.

| Element | Light board | Dark board |
|---|---|---|
| Background | `#FFFFFF`, soft white fade top and bottom | `#050505` |
| Grid | `#ECECEC`, 2 px lines, ≈132 px cells | `#2E2E2E`, 2 px lines |
| Speaker card | 16:9, ≈86% of frame width, corner radius ≈30 px, soft drop shadow | same, shadow invisible |
| Captions | `#0B0B0B` with a white halo | `#FFFFFF` with a soft white bloom |

Type: Montserrat Black (bundled), centred, ≈84–92 px, sentence case exactly as spoken (the hook may stay lowercase: "i can't").

## 8. Layouts (GS01–GS06)

| Layout | Card centre | Caption | Below the card |
|---|---|---|---|
| Talk | 0.40–0.46 | below the card, ≈40 px gap | empty grid |
| Hook split | 0.46 | first words above, the rest below | |
| Product (usually dark) | 0.20–0.24 | between card and product | product screen recording, 86% wide, ≈0.66 |
| Full-bleed proof | no card | hidden | calendar or dashboard recording filling the frame, slow pan |

Captions: 1–3 words, replace every 0.35–0.7 s, pop in at 88%→100% over ≈0.1 s, no per-word highlight. Everything is a hard cut:
card position, board colour and layout change on the beat with no transition.

## 9. Reel B timeline (approximate, from the recording)

| Time | Beat | Treatment |
|---|---|---|
| 0.0–2.0 | proof first | phone calendar recording full of booked meetings, scrolling |
| 2.5–3.0 | "i can't / lie to" | card centred, hook split above/below |
| 3.5–6.5 | | back to the calendar scroll |
| 7.0–8.0 | "has been / astonishing." | light board, card centre, caption above then below |
| 8.5–14.0 | "this AI agent got rid of my setters, closers, even more headache" | dark board: card top, caption middle, product UI below |
| 14.0–15.0 | "the amount of / we've been" | light board, card 0.38, caption below |
| 15.5–17.5 | results | full-bleed dashboard recording, slow pan across KPI cards |
| 18.0–20.0 | "in the last 7-days alone." | caption builds around the card |
| 20.0–25.0 | "it'll have a genuine full-on conversation with the prospect" | light board: card top, caption, CRM conversation below |
| 25.5–34.0 | "based on what they filled out… I pay way less for way more efficiency." | light board, card centre, captions below |
| 34.5–39.5 | "I have 3 times the booked calls…" | dark board, analytics recording below |
| 40.0–44.5 | "It connects directly to TikTok ads, Facebook ads, Google ads. It's just insane." | light board, captions below |
| 45.5–47.0 | loop | the opening hook and calendar again |

---

# Part 3: Using them for Bluestone / Renom clients

- **Sage Proof** suits advisor proof and story reels: client outcomes, "what changed after we did X", a planning win told as a
  story. Swap money B-roll for the advisor's own footage; keep every figure approved and add disclosures (`references/compliance.md`).
  Never show client account numbers, names or real statements without written permission; a proof frame needs a real, approved
  document. Income claims in advisor marketing usually need compliance review: flag them in the delivery notes.
- **Grid Stack** suits product and process explainers: TextTonality campaign walkthroughs, a CRM or dashboard demo, "how the
  outreach works". The canvas works with any landscape talking-head source; vertical sources are cropped to the card around the face.
- Both are social looks. For executive commentary keep `executive_minimalist`; never trade trust for retention.

## Recipes

Sage Proof beat (spec fragments):
```json
{"start": 2.3, "end": 3.6, "component": "stat_caption", "layout": "overlay", "position": [0.5, 0.6],
 "params": {"lead": "nobody", "key": "believes me", "tail": "when I tell them", "cues": [2.3, 2.45, 2.9, 3.05, 3.2, 3.35]}}
{"start": 21.6, "end": 24.0, "component": "proof_frame", "layout": "overlay", "position": [0.5, 0.45],
 "footage": {"bw": true, "darken": 0.35},
 "params": {"label": "cash collected", "toast": {"title": "Bank", "line": "Deposit received", "amount": "+$20,000.00"}, "cues": [22.0, 23.3]}}
"transitions": [{"at": 1.7, "type": "blur"}, {"at": 8.0, "type": "invert"}]
```

Grid Stack board:
```json
"style": "grid_stack", "format": {"aspect": "9:16"},
"canvas": {"mode": "light", "y": 0.42, "width": 0.86},
"scenes": [
  {"start": 7.0, "end": 8.0, "layout": "talking_head", "card_y": 0.46, "caption_side": "above"},
  {"start": 8.5, "end": 14.0, "layout": "talking_head", "card_y": 0.22, "canvas_mode": "dark"},
  {"start": 8.5, "end": 14.0, "component": "inset_video", "layout": "overlay", "position": [0.5, 0.68], "width": 0.86,
   "params": {"path": "product_demo.mp4"}}
]
```
Complete examples: `assets/examples/sage-proof-9x16.json` and `assets/examples/grid-stack-9x16.json`.
