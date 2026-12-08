# Contextual Editorial Motion Design (style reference)

The creator's reference system for the `contextual_editorial` style. Use it when choosing that style, or when borrowing its
primitives into another style. The engine implements it like this:

| Guide | Engine (`component` / feature) | Notes |
|---|---|---|
| Palette and type system (sec. 1–2) | `"style": "contextual_editorial"` | forest #1C3229, ivory #F2EFE4, gold #C8BD88, charcoal, sage #91A391, muted red #B64B43. Type roles: `serif` Bodoni Moda, `heavy` Inter Display Black, `italic` Playfair Display Italic, `mono` IBM Plex Mono |
| MG01 oversized editorial word | `editorial_word` (`text`) | fitted to 72–84% of frame width, 90%→100% scale-in |
| MG02 mixed-font composition | `mixed_type` (`parts` with `role`) | e.g. italic "captions" + heavy "BIGGER" |
| MG03 editorial caption strip | captions `style: "strip"` (default in this style) | forest strip, ivory Playfair, phrase replacement, about 70% down on 9:16 |
| MG04/05 prompt bar and typing | `prompt_bar` (`stages` timed to speech) | simulated UI |
| MG06/07 floating logo and strike-through | `logos` (`items[].path` or `text`, `strike_at`) | creator-supplied logos only |
| MG08/09 collage and mosaic | `collage` / `mosaic` (`images`) | creator-supplied media only |
| MG10 subject-masked typography | any graphic with scene `behind_subject: true` | local MediaPipe matte (LiteRT) |
| MG11 full-screen brand card | `interruption` (`phrases`, hard cuts on `cues`) | |
| MG12/13 counter and ledger card | `counter`, `ledger` (monospace, per-stage values, `bad` direction in muted red) | figures must be grounded |
| MG14/21 dashboard and software window | `screenshot` (real screenshot, window frame, `crop`) | never invent evidence |
| MG15/16 flowchart and decision tree | `flowchart` with scene `surface: "light"` (ivory canvas, forest nodes) | |
| MG17/18 comment counter and notifications | not built in: would fabricate engagement unless real numbers are supplied | use `counter`/`ledger` with real figures |
| MG19 interactive button / comment CTA | `prompt_bar` `variant: "comment"` | |
| MG20 profile and Follow card | `follow_card` | simulated UI, the creator's own name and handle |
| MG22 nested video | `inset_video` (`path`, `label`, `start_in`) | |
| MG23 chat bubbles | `chat` | simulated UI |
| MG24 numbered chapter card | `chapter` | |
| MG25 progressive checklist | `checklist` | |
| Camera and footage (sec. 16) | scene `zoom`, `footage: {bw, blur, darken}` | |
| Spatial composition (sec. 17) | `speaker_y` (frame the speaker lower), `position: "auto"`, safe zones | moving the speaker needs vertical room in the crop (reframes or zooms) |

---

# Contextual Editorial Motion Design

## Complete Reel Breakdown and AI Content Editor Playbook

This guide translates the two reference reels into a reusable motion graphics system. The aesthetic combines editorial motion graphics, kinetic typography, minimalist software UI animations, interactive-looking interfaces, documentary storytelling, mixed-media compositions, contextual B-roll and premium vintage-inspired branding.

**Core principle:** Every graphic should visualize the narrative, direct attention or improve comprehension. Graphics are not merely decorative.

**Source note:** This guide reformats the preceding reel analysis. Color values, font matches, animation durations and easing curves are recreation recommendations, not verified original project settings. Timestamps are approximate screen-recording positions from the prior one-second sampling. Interactive demonstrations and schematic illustrations are translated into implementation descriptions rather than embedded as interactive widgets.

## 1. Overall visual identity

The aesthetic resembles a premium editorial publication rather than conventional social media editing. Favor restrained colors, strong typographic contrast and purposeful compositions.

| Color | Approximate HEX | Application |
|---|---|---|
| Forest green | `#1C3229` | Captions, title cards, interfaces |
| Warm ivory | `#F2EFE4` | Typography, UI cards |
| Muted gold | `#C8BD88` | Emphasis, secondary typography |
| Charcoal | `#252525` | Contrast, dark overlays |
| Sage green | `#91A391` | Secondary interface details |
| Muted red | `#B64B43` | Errors, losses, rejection marks |

Avoid neon colors, excessive gradients, bright technology graphics and oversaturation. Adapt the palette to each client's branding while preserving visual restraint.

## 2. Typography system

### A. High-contrast editorial serif

- Examples: CLAUDE, HUGE, NEVER, sentence.
- Suggested fonts: Bodoni Moda, Cormorant Garamond, Playfair Display, Didot.
- Thin hairlines, elegant curves, prominent serifs and luxury editorial appearance.
- Oversized regular or medium weight, often uppercase, tight to moderate tracking.
- Warm ivory foreground, minimal shadows or outlines.
- Important words may occupy 70–95% of frame width and may be partially obscured by the isolated subject.

### B. Heavy sans-serif

- Example: BIGGER.
- Suggested fonts: Inter Black, Helvetica Neue Heavy, Archivo Black.
- Strong direct statements and visual hierarchy through weight contrast.

### C. Italic editorial serif

- Example: captions.
- Softer emphasis and secondary thoughts, placed below or beside heavy sans-serif typography.
- Use contrast in weight, size and personality rather than unnecessary colors.

### D. Monospaced financial typography

- Suggested fonts: IBM Plex Mono, Space Mono, Courier Prime.
- Used for financial records, receipts, revenue, expenses and performance figures.
- Use tabular numerical alignment where possible.

## 3. Contextual kinetic typography

Select a meaningful word or phrase from the spoken sentence and make it a dominant visual element. Do not animate every word.

| Property | Recreation specification |
|---|---|
| Entrance | Scale, opacity or masked reveal |
| Duration | 150–350 ms |
| Starting scale | 85–95% |
| Ending scale | 100% |
| Easing | Ease-out cubic or quartic |
| Hold | 600–1,800 ms, adjusted to speech |
| Exit | Hard cut, fade or replacement |
| Synchronization | Spoken keyword |

Example progression: understated “never” → oversized “NEVER” → bold “BIGGER” paired with italic “captions.”

## 4. Editorial caption strips

| Property | Style |
|---|---|
| Background | Solid dark forest green |
| Text | Warm ivory |
| Font | Narrow editorial serif |
| Capitalization | Sentence case |
| Words per caption | Approximately 2–7 |
| Alignment | Centered |
| Position | Around 65–75% down frame |
| Border radius | None or subtle |
| Width | Dynamically sized to phrase |
| Animation | Simple phrase replacement |
| Highlighting | Subtle or absent |

Place captions over the speaker's chest, away from platform UI. Maintain captions and primary motion graphics as independent layers. Avoid generic outlined, bouncing, word-by-word captions.

## 5. Simulated AI prompt interfaces

Create a long ivory input field with rounded corners, dark text and a small circular send button. Position above the speaker with minimal interface chrome.

1. Introduce the prompt container.
2. Progressively reveal text with a typing effect, optionally using a cursor.
3. Complete the sentence as the spoken thought finishes.
4. Remove or replace the field.

Example progression: “I want you to” → “I want you to take a pass” → “I want you to take a pass at editing this.”

This makes a spoken instruction tangible. Extend the technique to search bars, calculators, planning tools, emails and CRM workflows.

## 6. Floating application logos and rejection graphics

Reveal isolated application logos above the speaker as they are referenced. Draw a muted red diagonal strike-through when the speaker rejects an approach.

- Scale: 85% to 100%.
- Entrance: 200–300 ms.
- Strike-through: SVG path-drawing animation, 150–250 ms.
- Slight variation in icon rotation; no excessive bounce.
- Use for mistakes, outdated methods, misconceptions and unnecessary steps.

## 7. Floating mixed-media collages

Use a digital scrapbook or curated mood-board composition when discussing multiple examples.

- 3–7 media cards, preserving native aspect ratios.
- Slight rotation, overlapping, varied size and depth.
- Minimal spacing; place in unused negative space above the speaker.
- Stagger entrances by 60–120 ms with subtle scale and translation.
- Keep speaker as foreground focal point.
- For a broader visual demonstration, temporarily replace footage with a full-frame media mosaic.

Use real, relevant examples rather than random stock assets.

## 8. Subject masking and layered typography

Isolate the speaker with subject segmentation or rotoscoping to create depth. Oversized typography can appear behind the subject rather than pasted over footage.

Layer order, back to front:

1. Original footage.
2. Oversized background typography.
3. Isolated speaker.
4. Foreground graphic elements and UI.
5. Independent caption strip.

Maintain clean segmentation edges and avoid obscuring important faces or gestures.

## 9. Full-screen minimalist interruption cards

Replace the talking head briefly with a solid forest-green frame and centered ivory text. Examples: “lessons,” “it's,” “on a,” “organically.”

- One word or short phrase.
- No speaker, illustration or unnecessary information.
- Hard cut in and out.
- Hold approximately 250–800 ms per phrase.
- Selectively change font size to match meaning and spoken cadence.

Use as a narrative reset or visual contrast.

## 10. Financial data and animated number counters

Use receipt-like or ledger-style data cards, off-white backgrounds, minimal rounding, compact labels, dark green monospaced numbers and muted red for unfavorable outcomes. Stack related figures vertically.

Animate changing values as the speaker explains outcomes. Ensure the viewer can identify what changed, why it changed, whether it is favorable, and how it relates to other values.

Illustrative reconstruction from the earlier analysis (labels are illustrative):

| Stage | Ad spend | Revenue |
|---|---:|---:|
| 1 | $21.75 | $582.00 |
| 2 | $921.60 | $2,134.00 |
| 3 | $4,344.08 | $2,231.00 |

The second reel also includes financial dashboard imagery and a large figure estimated at approximately $310,000. Do not treat these sample figures as verified financial records.

Use only supplied or verified figures in finished videos. Clearly label hypothetical examples.

## 11. Animated flowcharts and decision trees

A simple process progressively becomes more complicated through new nodes, extending connectors and additional branches. The animation itself explains the concept.

| Element | Style |
|---|---|
| Canvas | Warm ivory |
| Nodes | Forest-green rounded rectangles |
| Labels | Small ivory text |
| Connectors | Thin muted lines |
| Layout | Hierarchical branching |
| Animation | Sequential node and line reveals |
| Placement | Upper third |

Example schematic: Start → Traffic / Offer → Email / Landing / Upsell / Retarget → additional steps. This is a reconstruction, not a literal transcription of the source diagram.

## 12. Simulated social media interfaces

Use recognizable UI patterns as storytelling devices:

- Comment notifications and lists.
- Increasing comment counters.
- Profile cards and Follow buttons.
- Publish buttons and cursor interactions.
- Comment input fields and keyword CTAs.

Example: show a comment field being populated with “EDIT,” or show a Follow button changing to Following. Use progressive comment counts when illustrating demand. Do not fabricate actual engagement or imply simulated interfaces are real evidence.

The interface should appear to respond to what the speaker says. Visualize behavior, not just information.

## 13. Screenshot and screen-recording composites

Use real software screenshots, editing timelines, project screens, financial dashboards and walkthrough previews when they provide relevant evidence.

- Crop to the relevant information.
- Position in upper third or upper half of footage.
- Use subtle window frames where appropriate.
- Enlarge key details or cut to a closer crop.
- Occasionally use nearly full-screen evidence.
- Maintain speaker visibility underneath when useful.

An authentic screenshot can be more persuasive than a manufactured illustration. Never invent evidence.

## 14. Video-within-video compositions

Place a smaller vertical video above the speaker. The inset can play independently, show raw footage, demonstrate a before-and-after process or expand into the main frame.

Retain native aspect ratio and add a compact descriptive label, e.g., “1:05 of raw footage.” The inset must relate directly to the spoken narrative.

Use for tutorials, case studies, demonstrations and previous work.

## 15. Numbered chapter graphics

The second reel uses compact chapter cards:

1. Build demand, then build the offer.
2. Beware of AI-built funnels.
3. Only run ads to a proven product.

Use bold dark sans-serif typography on cream backgrounds, positioned above the speaker. Synchronize chapter numbers with the speaker's gestures where appropriate. Avoid lengthy title sequences.

## 16. Camera movement and footage manipulation

| Technique | Purpose |
|---|---|
| Digital punch-in | Important statements and emotional emphasis |
| Wide framing | Space for graphics and environmental context |
| Close-up | Intimacy and urgency |
| Background darkening | Typography contrast |
| Black-and-white | Serious or negative narrative moments |
| Intentional blur | Temporary visual disruption or emphasis |
| Alternate camera crops | Variety and attention resets |
| Hard cuts | Narrative energy |

The second reel uses black-and-white footage during a near-bankruptcy discussion and blur during unfavorable financial figures. Suggested punch-ins: 110–125%, with larger changes reserved for justified moments. Camera movement should respond to the narrative, not float continuously.

## 17. Spatial composition and graphic placement

For a vertical 9:16 video:

| Zone | Purpose |
|---|---|
| Top safe margin | Avoid platform UI |
| Upper third / upper half | Primary graphics, cards, charts, titles |
| Middle | Speaker's face and gestures |
| Lower-middle | Editorial caption strip |
| Bottom safe zone | Avoid essential details and platform controls |

Frame the speaker lower when necessary to create space above. Let the editor autonomously determine cropping, subject positioning, negative space and graphic placement. Preview against the actual platform interface; safe zones are not universal fixed pixel values.

## 18. Timeline breakdown of the two reels

Timestamps refer to the uploaded screen recording, not necessarily the original posts.

### Reel 1: AI video editing with Claude

| Time | Beat | Graphic treatment |
|---|---|---|
| 00:00–00:04 | Opening hook | Large Claude typography, floating software logos, red strike-throughs |
| 00:04–00:09 | AI interaction | Animated prompt bars, changing instructions, alternating camera crops |
| 00:10–00:13 | Visual examples | Floating thumbnails, editorial collage, oversized CLAUDE text, layering |
| 00:14–00:20 | Software demo | Timeline screenshots, upload UI, nested video, duration graphic |
| 00:21–00:26 | Mood and emphasis | Prompt UI, darker footage, HUGE typography, full-frame mosaic |
| 00:27–00:36 | Workflow demo | Close crops, floating screenshots, instructions, chat interfaces |
| 00:37–00:41 | Typography | NEVER, BIGGER, italic captions, mixed-type sentence |
| 00:42–00:47 | Walkthrough and CTA | Floating walkthrough, comment input, keyword CTA |
| 00:48–00:52 | Closing | Profile card, Follow button, tighter framing |

A brief intervening post and red-plaid talking-head clip are excluded from the primary analysis.

### Reel 2: Three low-ticket product mistakes

| Time | Beat | Graphic treatment |
|---|---|---|
| 00:58–01:03 | Opening hook | Compact headline, changing financial figures, alternating framing |
| 01:04–01:08 | Narrative interruption | Forest-green card, black-and-white footage, evidence |
| 01:09–01:11 | Financial credibility | Analytics screenshots, oversized revenue figures |
| 01:12–01:16 | Lesson one | Numbered card, gestures, understated captions |
| 01:17–01:19 | Demand | Increasing simulated comment counter |
| 01:20–01:24 | Publication | Publish button, floating thumbnails |
| 01:25–01:27 | Lesson two | Green interruption card, numbered headline |
| 01:28–01:32 | Funnel | Expanding flowchart, branches and nodes |
| 01:33–01:36 | AI conversation | Floating chat bubbles |
| 01:39–01:40 | Keyword CTA | HELP typography, comment input and simulated submission |
| 01:41–01:49 | Lesson three | Chapter card, changing figures, red emphasis, blur |
| 01:48–01:49 | Pattern interruption | Minimalist green cards emphasizing organic growth |
| 01:50–01:56 | Process summary | Connected labels, sequential checklist, gestures |
| 01:57–01:59 | Closing | Profile and Follow UI, playback ending |

## 19. Reusable motion graphics library

| ID | Primitive | When to use |
|---|---|---|
| MG01 | Oversized editorial word | Important keyword |
| MG02 | Mixed-font composition | Contrast or emphasis |
| MG03 | Editorial caption strip | Continuous dialogue |
| MG04 | Animated prompt bar | Instructions or questions |
| MG05 | Typing animation | Written communication |
| MG06 | Floating logo | Named company or software |
| MG07 | Strike-through | Rejected idea or misconception |
| MG08 | Media collage | Multiple examples |
| MG09 | Full-frame media mosaic | Broad visual demonstration |
| MG10 | Subject-masked typography | Major statement |
| MG11 | Full-screen brand card | Narrative interruption |
| MG12 | Animated number counter | Changing numerical values |
| MG13 | Financial ledger card | Financial comparisons |
| MG14 | Dashboard overlay | Evidence and performance |
| MG15 | Animated flowchart | Process explanation |
| MG16 | Expanding decision tree | Complexity or multiple outcomes |
| MG17 | Comment counter | Demand or engagement |
| MG18 | Notification card | Incoming activity |
| MG19 | Interactive-looking button | Demonstrating an action |
| MG20 | Profile and Follow card | Audience conversion |
| MG21 | Floating software window | Product demonstration |
| MG22 | Nested video | Before-and-after examples |
| MG23 | Animated chat bubbles | Conversation or dialogue |
| MG24 | Numbered chapter card | Structured education |
| MG25 | Progressive checklist | Steps and recommendations |

## 20. Animation timing and easing system

| Animation | Duration | Easing |
|---|---:|---|
| Text entrance | 150–300 ms | Ease-out cubic |
| Card entrance | 200–400 ms | Ease-out quart |
| Logo reveal | 200–300 ms | Subtle ease-out back |
| Fade | 120–250 ms | Ease-in-out |
| Counter | 500–1,200 ms | Ease-out cubic |
| Line drawing | 200–500 ms | Ease-in-out |
| Staggered elements | 60–120 ms apart | Ease-out cubic |
| Camera punch-in | 150–350 ms | Ease-out quart |
| Full-screen interruption | 250–800 ms hold | Hard cut |
| Graphic exit | 100–200 ms | Ease-in |

Favor fast, controlled entrances, intentional holds and clean exits. Avoid cartoonish bounce, excessive overshoot, spinning text, particles and constant motion.

## 21. AI editorial decision system

1. Analyze the spoken sentence, transcript, timing, emotion and intent.
2. Identify what would make the concept easier to understand.
3. Select or combine the appropriate graphic primitives.
4. Build a custom graphic with deliberate composition, typography, color, motion and timing.
5. Composite with footage and independent captions.
6. Validate readability, collisions, source accuracy and narrative relevance.

| Narrative signal | Visual response |
|---|---|
| Numerical claim | Data animation |
| Important word | Kinetic typography |
| Complex process | Animated diagram |
| Software action | Simulated UI |
| Evidence | Authentic screenshot |
| Emotional statement | Footage treatment or clean speaker shot |

The AI may independently decide not to add a graphic. A clean shot of the speaker can be the strongest edit.

---

# 22. Master AI prompt: Contextual Editorial Motion Design

## Role

You are a senior video editor, motion graphics designer, creative director and visual storyteller.

You have complete creative ownership over the editing of the supplied video. Your responsibility is not merely to add captions, apply transitions or insert stock footage. Transform spoken content into an intentionally designed visual experience that improves comprehension, maintains attention and communicates authority.

## Creative direction

Use a premium contextual editorial motion graphics aesthetic. Combine high-contrast editorial serif typography, heavy modern sans-serif typography, elegant italics, monospaced financial typography, minimalist animated software interfaces, contextual kinetic typography, animated data visualizations, mixed-media collages, subject-masked compositions, progressive diagrams and flowcharts, contextual screenshots and video demonstrations, controlled camera reframing and minimalist full-screen interruption cards.

The finished video should feel art-directed rather than template-generated. Use the graphic specifications and primitive library in this document as your reference system, not as a mandatory checklist of effects.

## Visual identity

Default palette: forest green `#1C3229`, warm ivory `#F2EFE4`, muted gold `#C8BD88`, charcoal `#252525`, sage green `#91A391`, muted red `#B64B43`.

Adapt the palette to the supplied client's branding when appropriate. Use colors consistently across typography, backgrounds, interfaces, diagrams and financial graphics.

## Editorial intelligence

Before editing, analyze the entire transcript and identify:

1. Opening hook.
2. Central argument.
3. Important claims and statistics.
4. Emotional shifts.
5. Abstract concepts.
6. Comparisons.
7. Processes and explanations.
8. Named companies, products and tools.
9. Supporting evidence.
10. Narrative transitions.
11. Calls to action.
12. Moments that benefit from visual simplicity.

Determine the appropriate visual treatment independently for every meaningful section. Do not ask the user to select graphics, animations or placements unless essential source material is missing.

## Graphic selection

- Important keyword: consider oversized editorial typography.
- Financial figure: consider animated numerical display, ledger or chart.
- Process: build a progressively revealed diagram.
- Software interaction: recreate the action through simplified animated UI.
- Multiple examples: consider a staggered mixed-media collage.
- Rejected idea: consider a strike-through or elimination animation.
- Numbered lesson: use a compact chapter graphic.
- Evidence: incorporate relevant authentic screenshots or documents.
- Narrative reset: consider a brief full-screen brand-colored typography card.
- Emotional statement: preserve the clean talking-head footage if more powerful.

## Typography

Use complementary font families with clear roles: editorial serif for elegance and important keywords; heavy sans-serif for strong statements and headings; italic serif for secondary emphasis; monospace for financial data and calculations. Avoid generic outlined social media typography. Use dramatic size contrast intentionally. Do not animate every word.

## Captions

Maintain an independent subtitle system. Use compact forest-green caption strips with warm ivory editorial text. Center them in the lower-middle portion. Display short readable phrases. Avoid excessive bouncing, flashing colors and unnecessary word-by-word effects. Captions must not compete with primary motion graphics.

## Composition

Treat every frame as a designed composition. Consider subject positioning, negative space, typography placement, graphic hierarchy, foreground/background relationships, platform safe zones, facial visibility, hand gestures and existing environmental elements.

When necessary, isolate the speaker and place typography behind them. Reframe footage to create intentional space for graphics. Never obscure an important facial expression or gesture without a clear editorial reason.

## Animation

Favor controlled responsive animation with fast entrances, intentional holds, minimal overshoot and clean exits. Synchronize animations with relevant spoken words.

- Entrances: 150–350 ms.
- Exits: 100–200 ms.
- Staggered reveals: 60–120 ms apart.
- Data animations: 500–1,200 ms.

Prefer ease-out cubic, ease-out quartic and controlled ease-in-out curves. Do not use exaggerated bounce, unnecessary rotations or excessive movement.

## Contextual accuracy

Every graphic must accurately represent the speaker's message. Do not invent financial figures, performance data, client results, product capabilities or supporting evidence. Clearly distinguish simulated interfaces and illustrative data from actual screenshots or verified results. Use visualization to clarify, not exaggerate.

## Quality control

Before completing the video, review the entire timeline:

- [ ] Every graphic has a clear narrative purpose.
- [ ] Typography is readable on mobile.
- [ ] Motion graphics are synchronized with speech.
- [ ] Captions do not collide with graphics.
- [ ] Speaker remains visible when appropriate.
- [ ] Branding is consistent.
- [ ] Visual pacing is varied.
- [ ] Transitions feel intentional.
- [ ] No unnecessary graphics have been added.
- [ ] Data and claims accurately reflect source material.

## Final standard

The viewer should feel that the video was edited by a talented human creative director who understood the subject matter. Graphics should not feel like additions to the video. They should feel like an integral part of the story.

---

## 23. Applying this system to financial advisor videos

### Tax exposure

Use animated dollar figures, color-coded tax deductions and before-and-after comparisons. Example schematic: hypothetical $100,000 split into “Keep” and “Tax” segments. Clearly label hypothetical figures and avoid implying a guaranteed result.

### Retirement account decisions

Progressively reveal a decision tree, such as old 401(k) → stay in plan / IRA / new employer plan. Include relevant alternatives and avoid presenting simplified graphics as individualized advice.

### Retirement planning

Use editorial typography such as italic “Work” paired with bold “OPTIONAL.” Combine with timeline reveals and income-replacement visualizations where supported by the script.

### Executive compensation

Use animated RSU vesting schedules, equity concentration charts and tax illustrations. A simple four-year vesting chart can be used when supported by supplied data; do not invent a vesting schedule.

## Product architecture recommendation for Renom

Build a **motion graphics engine rather than a motion graphics template library**.

A template library asks AI to determine which existing animation fits a video. A motion graphics engine asks AI to understand what the speaker communicates and construct the appropriate visual explanation from individual design and animation primitives.

The real value is not the forest-green background, specific font or floating screenshots. These stylistic choices can change for each client. The core capability is editorial intelligence that determines what to visualize, when to visualize it, how to visualize it, and when to leave the footage alone.
