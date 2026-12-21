"use client";

import { drawLayer, type CoverExtras } from "./shared";
import { inkOn, mix, rgba, type Fonts } from "@/lib/thumbs/kit";
import { HYPOTHETICAL_NOTE, type Infographic } from "../infographic-spec";
import { PALETTES, accentOf, cover, drawBand, spaced, spacedWidth, wrap, type Byline, type EditorialPalette } from "../editorial";

/**
 * The refined sports-weekly cover: a tiny letter-spaced strap across the very top over a hairline, the cover title
 * as a giant serif masthead with the advisor's head and shoulders standing in front of it, the photo bright and
 * full bleed. The crop is built around the person: their head rises into the masthead, and the words take the
 * free side. Low on the photo the headline pairs an italic serif lead with huge serif capitals, a small italic
 * byline sits under it, and one figure is tucked under the masthead as a cover line. Legibility comes from soft
 * shadows and small local shading, never a murky fade.
 */

const W = 1080;

/**
 * Playfair's default figures are old-style (3, 4, 5, 7, 9 drop below the line), which wobble at cover size.
 * The same file registered again with lining figures switched on; until it has loaded, the figure uses Playfair as is.
 */
const LINING = "Cover Playfair Lining";
let lining: "idle" | "loading" | "ready" | "failed" = "idle";
function loadLining() {
  if (lining !== "idle" || typeof document === "undefined" || typeof FontFace === "undefined") return;
  lining = "loading";
  const face = new FontFace(LINING, "url(/fonts/PlayfairDisplay_700Bold.ttf)", { weight: "700", featureSettings: '"lnum" 1' });
  face
    .load()
    .then((loaded) => {
      document.fonts.add(loaded);
      lining = "ready";
    })
    .catch(() => (lining = "failed"));
}
loadLining();

/** A figure is the value alone: anything after a separator ("$450K · may get taxed") is commentary, not the number. */
const figureOnly = (v: string) => v.trim().split(/\s+[·•|–—]\s+|\s+-\s+|:\s+/)[0].trim();

/** The one figure a cover carries and a few words, or two for a comparison. */
function coverLine(i: Infographic): { figure: string; label: string; versus?: { figure: string; label: string } } | null {
  const top = (list: Infographic["series"]) => list.reduce((a, b) => (b.value > a.value ? b : a), list[0]);
  if (i.layout === "stat" && i.stat) return { figure: figureOnly(i.stat.value), label: i.stat.label };
  if (i.layout === "compare" && i.compare) return { figure: figureOnly(i.compare.left.value), label: i.compare.left.title, versus: { figure: figureOnly(i.compare.right.value), label: i.compare.right.title } };
  if ((i.layout === "bars" || i.layout === "donut") && i.series.length) {
    const t = top(i.series);
    return { figure: figureOnly(t.display), label: t.label };
  }
  if (i.layout === "line" && i.series.length) {
    const last = i.series[i.series.length - 1];
    return { figure: figureOnly(last.display), label: i.takeaway || last.label };
  }
  if (i.layout === "steps" && i.steps.length) return { figure: String(i.steps.length).padStart(2, "0"), label: i.takeaway || "steps to take" };
  return null;
}

/** Wraps to at most maxLines at the largest size from `from` down to `to` that fits; the last line ends on a whole word with an ellipsis if it still runs over. */
function fitLines(ctx: CanvasRenderingContext2D, text: string, font: (px: number) => string, maxW: number, maxH: number, from: number, to: number, leading: number, maxLines: number) {
  for (let px = Math.round(from); px >= to; px -= 2) {
    ctx.font = font(px);
    const lines = balance(ctx, text, maxW);
    if (lines.length <= maxLines && lines.length * px * leading <= maxH && lines.every((l) => ctx.measureText(l).width <= maxW)) return { px, lines, lh: px * leading };
  }
  ctx.font = font(to);
  const lines = wrap(ctx, text, maxW);
  if (lines.length > maxLines) {
    lines.length = maxLines;
    let last = lines[maxLines - 1];
    while (last.includes(" ") && ctx.measureText(`${last}…`).width > maxW) last = last.slice(0, last.lastIndexOf(" "));
    lines[maxLines - 1] = `${last.replace(/[,;:.]?$/, "")}…`;
  }
  return { px: to, lines, lh: to * leading };
}

/** Wraps, then narrows the measure while the line count holds, so stacked lines come out even rather than one long and one short. */
function balance(ctx: CanvasRenderingContext2D, text: string, maxW: number) {
  const first = wrap(ctx, text, maxW);
  if (first.length < 2) return first;
  let best = first;
  for (let w = maxW - 10; w > maxW * 0.5; w -= 10) {
    const next = wrap(ctx, text, w);
    if (next.length !== first.length) break;
    best = next;
  }
  return best;
}

/** The largest size from `from` down to `to` at which one line fits maxW, or null when it doesn't fit even at `to`. */
function sizeFor(ctx: CanvasRenderingContext2D, text: string, font: (px: number) => string, maxW: number, from: number, to: number) {
  for (let px = from; px >= to; px -= 2) {
    ctx.font = font(px);
    if (ctx.measureText(text).width <= maxW) return px;
  }
  return null;
}

/**
 * Where the head starts in a cutout (fractions of its size), looking only between x0 and x1: the topmost solid row
 * there. A person box can start below the head when the cutout leaves a gap at the neck; this finds the real top.
 */
const tops = new WeakMap<HTMLCanvasElement, Map<string, { top: number; cx: number } | null>>();
function headOf(cut: HTMLCanvasElement, x0 = 0, x1 = 1) {
  const key = `${x0.toFixed(3)}:${x1.toFixed(3)}`;
  const memo = tops.get(cut) ?? new Map<string, { top: number; cx: number } | null>();
  tops.set(cut, memo);
  if (memo.has(key)) return memo.get(key) ?? null;
  let found: { top: number; cx: number } | null = null;
  try {
    const w = 120;
    const h = Math.max(1, Math.round((cut.height * w) / Math.max(1, cut.width)));
    const t = document.createElement("canvas");
    t.width = w;
    t.height = h;
    const g = t.getContext("2d", { willReadFrequently: true });
    if (g) {
      g.drawImage(cut, 0, 0, w, h);
      const d = g.getImageData(0, 0, w, h).data;
      const solid = (x: number, y: number) => d[(y * w + x) * 4 + 3] > 128;
      const a = Math.max(0, Math.floor(x0 * w));
      const b = Math.min(w, Math.ceil(x1 * w));
      let top = -1;
      for (let y = 0; y < h && top < 0; y++) {
        let n = 0;
        for (let x = a; x < b; x++) if (solid(x, y)) n++;
        if (n >= 2) top = y;
      }
      if (top >= 0) {
        let sx = 0;
        let n = 0;
        for (let y = top; y < Math.min(h, top + Math.ceil(h * 0.06)); y++)
          for (let x = a; x < b; x++)
            if (solid(x, y)) {
              sx += x;
              n++;
            }
        found = { top: top / h, cx: n ? (sx / n + 0.5) / w : 0.5 };
      }
    }
  } catch {
    found = null;
  }
  memo.set(key, found);
  return found;
}

/** A light italic word or two before the capitals, the way "Taking FLIGHT" reads: the lead and the capitals' words. */
function splitHeadline(head: string): { lead: string; caps: string } {
  const words = head.split(/\s+/).filter(Boolean);
  if (words.length < 2) return { lead: "", caps: head };
  let tail = Math.min(3, Math.max(1, Math.round(words.length * 0.45)));
  // Never leave an article hanging at the end of the lead.
  while (tail < Math.min(4, words.length - 1) && /^(a|an|the)$/i.test(words[words.length - tail - 1])) tail++;
  return { lead: words.slice(0, words.length - tail).join(" "), caps: words.slice(words.length - tail).join(" ") };
}

export function drawEditorialCover(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, pal: EditorialPalette, photo: HTMLImageElement, byline: Byline, H: number, s: number, pad: number, band: number, extras: CoverExtras = { subject: null, masthead: "", person: null }): void {
  // A light palette has no dark to shade the photo with: the photo takes the forest shade, the band keeps the palette.
  const light = inkOn(pal.bg[0], "#000000") !== "#FFFFFF";
  const p = light ? PALETTES[0] : pal;
  const shade = mix(p.bg[0], "#000000", 0.45);
  const accent = accentOf(p);
  const bottom = H - band;
  const square = H < 1200;
  const margin = 44 * s;
  const colW = W - margin * 2;

  loadLining();
  ctx.save();
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";

  const soft = (on: boolean, blur = 18, a = 0.45) => {
    ctx.shadowColor = on ? `rgba(0,0,0,${a})` : "transparent";
    ctx.shadowBlur = on ? blur * s : 0;
    ctx.shadowOffsetY = on ? 2 * s : 0;
  };
  const rule = (x0: number, x1: number, y: number, colour: string, weight = 1.2) => {
    ctx.fillStyle = colour;
    ctx.fillRect(x0, Math.round(y), x1 - x0, Math.max(1, weight * s));
  };

  // ── the strap: the kicker in tiny spaced capitals, the issue month opposite, a hairline beneath ──
  const kicker = i.kicker.trim();
  let title = extras.masthead.trim();
  let strap = kicker.toUpperCase();
  if (!title && kicker) {
    // No cover title: the kicker becomes the masthead and the strap carries the issue.
    title = kicker.charAt(0).toUpperCase() + kicker.slice(1);
    strap = "";
  }
  const issue = new Date().toLocaleString("en-US", { month: "long", year: "numeric" }).toUpperCase();
  const strapPx = 15 * s;
  const track = strapPx * 0.42;
  const strapBase = 46 * s;
  const strapRule = strapBase + 15 * s;

  // ── the masthead: one or two lines of big serif, each set to the full measure (capped), lines tight ──
  const mastFont = (px: number) => `700 ${px}px ${f.playfair}`;
  const mastTop = strapRule + 22 * s;
  const words = title.split(/\s+/).filter(Boolean);
  let mastLines: string[] = title ? [title] : [];
  ctx.font = mastFont(100);
  const oneW = title ? ctx.measureText(title).width : 0;
  if (words.length > 1 && (colW / Math.max(1, oneW)) * 100 < (square ? 150 : 170) * s) {
    // Too small on one line: two lines, broken where they come out closest in width.
    let best = 1;
    let gap = Infinity;
    for (let k = 1; k < words.length; k++) {
      const d = Math.abs(ctx.measureText(words.slice(0, k).join(" ")).width - ctx.measureText(words.slice(k).join(" ")).width);
      if (d < gap) [gap, best] = [d, k];
    }
    mastLines = [words.slice(0, best).join(" "), words.slice(best).join(" ")];
  }
  const mastCap = (square ? 176 : 214) * s * (mastLines.length > 1 ? 1 : 1.12);
  const mast = mastLines.map((t) => {
    ctx.font = mastFont(100);
    const m = ctx.measureText(t);
    const ink = m.actualBoundingBoxLeft + m.actualBoundingBoxRight || m.width;
    const px = Math.min(mastCap, (colW / Math.max(1, ink)) * 100);
    ctx.font = mastFont(px);
    const mm = ctx.measureText(t);
    return { t, px, asc: mm.actualBoundingBoxAscent, desc: mm.actualBoundingBoxDescent, left: mm.actualBoundingBoxLeft, w: mm.actualBoundingBoxLeft + mm.actualBoundingBoxRight };
  });
  // Line one's baseline sits its cap height below the top; line two tucks in under line one's descenders.
  const baselines: number[] = [];
  let yy0 = mastTop;
  mast.forEach((m, n) => {
    yy0 += n === 0 ? m.asc : Math.max(m.asc * 0.92, m.px * 0.74) + Math.min(mast[n - 1].desc, mast[n - 1].px * 0.08) + 4 * s;
    baselines.push(yy0);
  });
  const mastBottom = mast.length ? baselines[baselines.length - 1] + Math.min(mast[mast.length - 1].desc, 8 * s) : strapRule;
  const mastH = mastBottom - mastTop;

  // ── the photo, built around the person: head into the lower half of the masthead, body to one side if it can ──
  const pw = photo.naturalWidth || 1;
  const ph = photo.naturalHeight || 1;
  const base = Math.max(W / pw, bottom / ph);
  const person = extras.person;
  let head: { top: number; cx: number } | null = null;
  if (person) {
    // The person box's own top, or higher if the cutout shows more of them straight above their head.
    const reach = Math.max(0.04, (person.x1 - person.x0) * 0.3);
    const above = extras.subject ? headOf(extras.subject, person.headX - reach, person.headX + reach) : null;
    head = { top: Math.max(0, Math.min(person.headY - person.headR, above && above.top < person.y0 + 0.02 && above.top > person.y0 - 0.25 ? above.top : 1)), cx: person.headX };
  } else if (extras.subject) head = headOf(extras.subject);
  // Which side the person takes: where they already stand in the photo.
  const side: "left" | "right" | "centre" = !person ? "centre" : person.headX > 0.58 ? "right" : person.headX < 0.42 ? "left" : "centre";
  let dw = pw * base;
  let dh = ph * base;
  let dx = (W - dw) * 0.5;
  let dy = (bottom - dh) * 0.3;
  if (head) {
    const target = mast.length ? mastTop + mastH * 0.42 : mastTop + 40 * s;
    let z = 1;
    while (z < 1.5 && target + (1 - head.top) * ph * base * z < bottom) z += 0.02;
    dw = pw * base * z;
    dh = ph * base * z;
    dy = Math.min(0, Math.max(bottom - dh, target - head.top * dh));
    const want = side === "right" ? W * 0.73 : side === "left" ? W * 0.27 : W / 2;
    dx = Math.min(0, Math.max(W - dw, want - head.cx * dw));
  }
  // The person on the card: their box, for keeping the words off them.
  const box = person ? { x0: dx + person.x0 * dw, x1: dx + person.x1 * dw } : null;

  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, W, bottom);
  ctx.clip();
  cover(ctx, photo, dx, dy, dw, dh, 0.5, 0.3);

  // Small local shading only: a breath at the top for the strap and masthead.
  const fade = (y0: number, y1: number, a: number) => {
    const g = ctx.createLinearGradient(0, y0, 0, y1);
    g.addColorStop(0, rgba(shade, a));
    g.addColorStop(0.45, rgba(shade, a * 0.55));
    g.addColorStop(1, rgba(shade, 0));
    ctx.fillStyle = g;
    ctx.fillRect(0, Math.min(y0, y1), W, Math.abs(y1 - y0));
  };
  fade(0, mastBottom + 40 * s, 0.34);

  // Masthead, behind the person.
  if (mast.length) {
    ctx.fillStyle = "#FFFFFF";
    if (!extras.subject) {
      // No cutout to stand in front of it: the title thins out across the middle, where the head usually is.
      const g = ctx.createLinearGradient(0, 0, W, 0);
      g.addColorStop(0, "rgba(255,255,255,0.97)");
      g.addColorStop(0.3, "rgba(255,255,255,0.97)");
      g.addColorStop(0.4, "rgba(255,255,255,0.3)");
      g.addColorStop(0.6, "rgba(255,255,255,0.3)");
      g.addColorStop(0.7, "rgba(255,255,255,0.97)");
      g.addColorStop(1, "rgba(255,255,255,0.97)");
      ctx.fillStyle = g;
    }
    soft(true, 26, 0.28);
    mast.forEach((m, n) => {
      ctx.font = mastFont(m.px);
      ctx.fillText(m.t, margin + m.left + (colW - m.w) / 2, baselines[n]);
    });
    soft(false);
  }
  if (extras.subject) drawLayer(ctx, extras.subject, photo, dx, dy, dw, dh, 0.5, 0.3);
  ctx.restore();

  // Strap over everything.
  ctx.font = `600 ${strapPx}px ${f.sans}`;
  ctx.fillStyle = "#FFFFFF";
  soft(true, 8, 0.4);
  const issueW = spacedWidth(ctx, issue, track);
  if (strap) {
    let kick = strap;
    const room = colW - issueW - 40 * s;
    // Whole words only: drop words from the end until it fits.
    while (kick.includes(" ") && spacedWidth(ctx, `${kick}…`, track) > room && spacedWidth(ctx, kick, track) > room) kick = kick.slice(0, kick.lastIndexOf(" "));
    if (kick !== strap) kick = `${kick.replace(/[,;:.]?$/, "")}…`;
    spaced(ctx, kick, margin, strapBase, track);
    ctx.fillStyle = "rgba(255,255,255,0.78)";
    spaced(ctx, issue, W - margin, strapBase, track, "right");
  } else {
    spaced(ctx, issue, W / 2 - issueW / 2, strapBase, track);
  }
  soft(false);
  rule(margin, W - margin, strapRule, "rgba(255,255,255,0.75)", 1.2);

  // ── the words' column: the free side of the person, or the full measure when they stand in the middle ──
  const textLeft = side !== "left";
  let colX0 = margin;
  let colX1 = W - margin;
  if (box && side === "right") colX1 = Math.max(W * 0.5, Math.min(W - margin, box.x0 - 24 * s));
  if (box && side === "left") colX0 = Math.min(W * 0.5, Math.max(margin, box.x1 + 24 * s));
  const textW = colX1 - colX0;
  const edge = textLeft ? colX0 : colX1;
  const align: CanvasTextAlign = textLeft ? "left" : "right";

  // ── the bottom stack, from the floor up: small print, byline, capitals, italic lead ──
  const note = [i.hypothetical ? HYPOTHETICAL_NOTE : "", i.source ? `Source: ${i.source}` : ""].filter(Boolean).join("  ·  ");
  const notePx = 15 * s;
  ctx.font = `400 ${notePx}px ${f.sans}`;
  const noteLines = note ? wrap(ctx, note, side === "centre" ? colW : Math.max(textW, colW * 0.62)).slice(0, 2) : [];
  const noteLh = notePx * 1.45;
  const floor = bottom - 30 * s;
  const noteTop = floor - noteLines.length * noteLh;

  const by = byline.name.trim();
  const byPx = 27 * s;
  const byBase = noteTop - (noteLines.length ? 22 * s : 4 * s);
  const capsBottom = by ? byBase - byPx * 1.25 : byBase;

  const headline = i.headline.trim() || "Your headline";
  const { lead, caps } = splitHeadline(headline);
  const capsFont = (px: number) => `700 ${px}px ${f.playfair}`;
  const leadFont = (px: number) => `italic 600 ${px}px ${f.serif}`;

  // ── the cover line: tucked under the masthead, on the words' side (the right when the person is centred) ──
  const line = coverLine(i);
  const lineTop = Math.max(mastBottom, strapRule) + (square ? 30 : 44) * s;
  const lineW = Math.min((square ? 300 : 330) * s, side === "centre" ? Infinity : textW);
  const lineRight = side === "centre" || !textLeft;
  const lineEdge = side === "centre" ? W - margin : edge;
  const lineAlign: CanvasTextAlign = lineRight ? "right" : "left";
  const figFace = lining === "ready" ? `"${LINING}", ${f.playfair}` : f.playfair;
  const figFont = (px: number) => `700 ${px}px ${figFace}`;
  const labelFont = (px: number) => `italic 500 ${px}px ${f.serif}`;
  let lineBottom = lineTop;
  type Piece = { text: string; font: string; colour: string; y: number };
  const pieces: Piece[] = [];
  if (line) {
    let yy = lineTop + 10 * s;
    // A label in at most `max` whole lines; anything that won't fit ends on a whole word.
    const labelLines = (text: string, max: number, from: number) => {
      const lab = fitLines(ctx, text, labelFont, lineW, max * from * 1.3, from, 20 * s, 1.24, max);
      lab.lines.forEach((l) => {
        yy += lab.lh;
        pieces.push({ text: l, font: labelFont(lab.px), colour: "rgba(255,255,255,0.94)", y: yy - lab.lh * 0.22 });
      });
    };
    if (line.versus) {
      const sides = [line, line.versus];
      let px: number | null = (square ? 58 : 66) * s;
      for (const v of sides) px = px === null ? null : sizeFor(ctx, v.figure, figFont, lineW, px, 34 * s);
      sides.forEach((v, k) => {
        if (k) {
          yy += 40 * s;
          pieces.push({ text: "versus", font: labelFont(26 * s), colour: "rgba(255,255,255,0.9)", y: yy });
          yy += 12 * s;
        }
        if (px !== null) {
          yy += px * 0.76;
          pieces.push({ text: v.figure, font: figFont(px), colour: k ? accent : "#FFFFFF", y: yy });
          yy += 8 * s;
          labelLines(v.label, 1, 25 * s);
        } else {
          // The values are words, too long to set as figures: set them as italic lines instead.
          labelLines(`${v.figure}${v.label ? `, ${v.label}` : ""}`, 2, 28 * s);
        }
      });
    } else {
      const px = sizeFor(ctx, line.figure, figFont, lineW, (square ? 104 : 128) * s, 48 * s);
      if (px !== null) {
        yy += px * 0.74;
        pieces.push({ text: line.figure, font: figFont(px), colour: accent, y: yy });
        yy += 18 * s;
        labelLines(line.label, 3, 29 * s);
      } else {
        labelLines(`${line.figure} ${line.label}`.trim(), 4, 30 * s);
      }
    }
    lineBottom = yy;
  }

  // The headline gets whatever height lies between the cover line and the byline.
  const room = capsBottom - Math.max(lineBottom + 40 * s, mastBottom + 60 * s);
  const capsMax = (square ? 132 : 156) * s;
  const capsLines = side === "centre" ? 2 : 3;
  let leadFit = { px: 0, lines: [] as string[], lh: 0 };
  let capsFit = fitLines(ctx, caps.toUpperCase(), capsFont, textW, room, capsMax, 44 * s, 0.98, capsLines);
  let sameLine = false;
  if (lead) {
    // Lead and capitals on one line first ("Taking FLIGHT"), else the lead above in one or two lines.
    const leadPx = Math.max(36 * s, Math.min(64 * s, capsFit.px * 0.46));
    ctx.font = leadFont(leadPx * 1.25);
    const leadOne = ctx.measureText(lead).width;
    ctx.font = capsFont(capsFit.px);
    if (capsFit.lines.length === 1 && lead.split(/\s+/).length <= 2 && leadOne + 22 * s + ctx.measureText(capsFit.lines[0]).width <= textW) {
      sameLine = true;
      leadFit = { px: leadPx * 1.25, lines: [lead], lh: 0 };
    } else {
      leadFit = fitLines(ctx, lead, leadFont, textW * 0.94, Math.max(leadPx * 1.2, room * 0.36), leadPx, 28 * s, 1.14, side === "centre" ? 2 : 3);
      const left = room - leadFit.lines.length * leadFit.lh - 12 * s;
      if (capsFit.lines.length * capsFit.lh > left) capsFit = fitLines(ctx, caps.toUpperCase(), capsFont, textW, left, capsFit.px, 40 * s, 0.98, capsLines);
    }
  }
  const capsH = capsFit.lines.length * capsFit.lh;
  const capsTop = capsBottom - capsH;
  const leadTop = capsTop - (sameLine ? 0 : leadFit.lines.length * leadFit.lh + 12 * s);
  const stackTop = Math.min(capsTop, leadTop);

  // A soft pool of shade under the headline, leaning to its side, and a lighter one behind the cover line.
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, W, bottom);
  ctx.clip();
  fade(bottom, stackTop - 120 * s, side === "centre" ? 0.62 : 0.5);
  if (side !== "centre") {
    const x0 = textLeft ? 0 : W;
    const x1 = textLeft ? colX1 + 80 * s : colX0 - 80 * s;
    // Shade toward the words' edge, feathered in from below the masthead so the title keeps its white.
    const sc = document.createElement("canvas");
    sc.width = W;
    sc.height = Math.max(1, Math.ceil(bottom));
    const g2 = sc.getContext("2d");
    if (g2) {
      const g = g2.createLinearGradient(x0, 0, x1, 0);
      g.addColorStop(0, rgba(shade, 0.34));
      g.addColorStop(1, rgba(shade, 0));
      g2.fillStyle = g;
      g2.fillRect(Math.min(x0, x1), 0, Math.abs(x1 - x0), bottom);
      const v = g2.createLinearGradient(0, mastBottom - 10 * s, 0, lineTop + 80 * s);
      v.addColorStop(0, "rgba(0,0,0,0)");
      v.addColorStop(1, "rgba(0,0,0,1)");
      g2.globalCompositeOperation = "destination-in";
      g2.fillStyle = v;
      g2.fillRect(0, 0, W, bottom);
      ctx.drawImage(sc, 0, 0);
    }
  }
  if (line) {
    const cx = lineRight ? lineEdge - lineW / 2 : lineEdge + lineW / 2;
    const cy = (lineTop + lineBottom) / 2;
    const r = Math.max(lineW, lineBottom - lineTop) * 0.85;
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
    g.addColorStop(0, rgba(shade, 0.3));
    g.addColorStop(1, rgba(shade, 0));
    ctx.fillStyle = g;
    ctx.fillRect(cx - r, cy - r, r * 2, r * 2);
  }
  ctx.restore();

  // Cover line: an accent hairline, then the figure and its italic label.
  if (line) {
    rule(lineRight ? lineEdge - 64 * s : lineEdge, lineRight ? lineEdge : lineEdge + 64 * s, lineTop, accent, 2.4);
    ctx.textAlign = lineAlign;
    for (const pc of pieces) {
      ctx.font = pc.font;
      ctx.fillStyle = pc.colour;
      soft(true, 14, 0.5);
      ctx.fillText(pc.text, lineEdge, pc.y);
    }
    soft(false);
  }

  // Headline: the italic lead in the accent, the capitals in white.
  soft(true, 22, 0.5);
  ctx.textAlign = align;
  const capsBase = (n: number) => capsTop + capsFit.px * 0.74 + n * capsFit.lh;
  if (sameLine && leadFit.lines.length) {
    // One line: lead then capitals, measured together so either alignment holds.
    ctx.textAlign = "left";
    ctx.font = leadFont(leadFit.px);
    const lw = ctx.measureText(leadFit.lines[0]).width;
    ctx.font = capsFont(capsFit.px);
    const cw = ctx.measureText(capsFit.lines[0]).width;
    const x = textLeft ? edge : edge - (lw + 22 * s + cw);
    ctx.font = leadFont(leadFit.px);
    ctx.fillStyle = accent;
    ctx.fillText(leadFit.lines[0], x, capsBase(0));
    ctx.font = capsFont(capsFit.px);
    ctx.fillStyle = "#FFFFFF";
    ctx.fillText(capsFit.lines[0], x + lw + 22 * s, capsBase(0));
  } else {
    ctx.font = capsFont(capsFit.px);
    ctx.fillStyle = "#FFFFFF";
    capsFit.lines.forEach((l, n) => ctx.fillText(l, edge, capsBase(n)));
    if (leadFit.lines.length) {
      ctx.font = leadFont(leadFit.px);
      ctx.fillStyle = accent;
      leadFit.lines.forEach((l, n) => ctx.fillText(l, edge, leadTop + leadFit.px * 0.8 + n * leadFit.lh));
    }
  }
  soft(false);
  ctx.textAlign = "left";

  // The byline, small: an italic "by" and the name in spaced capitals.
  if (by) {
    ctx.font = `italic 500 ${byPx}px ${f.serif}`;
    const lw = ctx.measureText("by ").width;
    ctx.font = `600 ${byPx * 0.82}px ${f.sans}`;
    const trackBy = byPx * 0.08;
    let name = by.toUpperCase();
    const maxName = Math.max(textW, colW * 0.6) - lw;
    if (spacedWidth(ctx, name, trackBy) > maxName) {
      // Drop trailing words (credentials first) rather than cut a word.
      const parts = name.split(/\s+/);
      while (parts.length > 1 && spacedWidth(ctx, parts.join(" "), trackBy) > maxName) parts.pop();
      name = parts.join(" ").replace(/,$/, "");
    }
    const total = lw + spacedWidth(ctx, name, trackBy);
    const x = textLeft ? edge : edge - total;
    soft(true, 10, 0.5);
    ctx.font = `italic 500 ${byPx}px ${f.serif}`;
    ctx.fillStyle = "rgba(255,255,255,0.94)";
    ctx.fillText("by ", x, byBase);
    ctx.font = `600 ${byPx * 0.82}px ${f.sans}`;
    spaced(ctx, name, x + lw, byBase, trackBy);
    soft(false);
  }

  if (noteLines.length) {
    ctx.font = `400 ${notePx}px ${f.sans}`;
    ctx.fillStyle = "rgba(255,255,255,0.8)";
    ctx.textAlign = textLeft ? "left" : "right";
    soft(true, 6, 0.6);
    noteLines.forEach((l, n) => ctx.fillText(l, textLeft ? margin : W - margin, noteTop + notePx + n * noteLh));
    soft(false);
    ctx.textAlign = "left";
  }
  ctx.restore();
  ctx.textAlign = "left";
  drawBand(ctx, f, pal, byline, W, H, pad, s);
}
