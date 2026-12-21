"use client";

import { inkOn, mix, rgba, type Fonts } from "@/lib/thumbs/kit";
import { HYPOTHETICAL_NOTE, type Infographic } from "../infographic-spec";
import { PALETTES, accentOf, cover, drawBand, spaced, spacedWidth, wrap, type Byline, type EditorialPalette } from "../editorial";

/**
 * The premium business cover (Forbes, Fortune, TIME, Barron's): the photo full bleed inside a thin inset frame,
 * a slim folio across the top (the kicker and the issue month between hairline rules), a refined serif headline
 * centred beneath it, and one cover line low down: a large serif figure over a hairline rule and an italic label.
 * Restraint over loudness; the photo carries the card.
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

/** The one figure a cover carries and a few words, or two for a comparison. */
function coverLine(i: Infographic): { figure: string; label: string; versus?: { figure: string; label: string } } | null {
  const top = (list: Infographic["series"]) => list.reduce((a, b) => (b.value > a.value ? b : a), list[0]);
  if (i.layout === "stat" && i.stat) return { figure: i.stat.value, label: i.stat.label };
  if (i.layout === "compare" && i.compare) return { figure: i.compare.left.value, label: i.compare.left.title, versus: { figure: i.compare.right.value, label: i.compare.right.title } };
  if ((i.layout === "bars" || i.layout === "donut") && i.series.length) {
    const t = top(i.series);
    return { figure: t.display, label: t.label };
  }
  if (i.layout === "line" && i.series.length) {
    const last = i.series[i.series.length - 1];
    return { figure: last.display, label: i.takeaway || last.label };
  }
  if (i.layout === "steps" && i.steps.length) return { figure: String(i.steps.length).padStart(2, "0"), label: i.takeaway || "steps to take" };
  return null;
}

/** Wraps to at most maxLines at the largest size from `from` down to `to` that fits; the last line gets an ellipsis if it still runs over. */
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

/** Wraps, then narrows the measure while the line count holds, so centred lines come out even rather than one long and one short. */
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

/** Shrinks one line until it fits maxW. */
function shrink(ctx: CanvasRenderingContext2D, text: string, font: (px: number) => string, maxW: number, from: number, to: number) {
  let px = from;
  ctx.font = font(px);
  while (px > to && ctx.measureText(text).width > maxW) ctx.font = font((px -= 2));
  return px;
}

export function drawEditorialCover(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, pal: EditorialPalette, photo: HTMLImageElement, byline: Byline, H: number, s: number, pad: number, band: number): void {
  // A light palette has no dark to fade the photo into: the photo takes the forest shade, the band keeps the palette.
  const light = inkOn(pal.bg[0], "#000000") !== "#FFFFFF";
  const p = light ? PALETTES[0] : pal;
  const shade = mix(p.bg[0], "#000000", 0.35);
  const accent = accentOf(p);
  const bottom = H - band;
  const square = H < 1200;

  loadLining();
  ctx.save();
  ctx.textBaseline = "alphabetic";
  cover(ctx, photo, 0, 0, W, bottom, 0.5, 0.3);

  const fade = (y0: number, y1: number, a: number, hold = 0.62) => {
    const g = ctx.createLinearGradient(0, y0, 0, y1);
    g.addColorStop(0, rgba(shade, a));
    g.addColorStop(0.5, rgba(shade, a * hold));
    g.addColorStop(1, rgba(shade, 0));
    ctx.fillStyle = g;
    ctx.fillRect(0, Math.min(y0, y1), W, Math.abs(y1 - y0));
  };
  const soft = (on: boolean, blur = 18) => {
    ctx.shadowColor = on ? "rgba(0,0,0,0.38)" : "transparent";
    ctx.shadowBlur = on ? blur * s : 0;
    ctx.shadowOffsetY = on ? 2 * s : 0;
  };

  // The frame: a hairline inset from the edges, like a classic cover's border.
  const inset = 30 * s;
  const inner = inset + 34 * s;
  const colW = W - inner * 2;

  // ── the folio: kicker left, issue month right, between two hairlines ──
  const folioTop = inset + 30 * s;
  const folioH = 46 * s;
  const kicker = i.kicker.trim().toUpperCase();
  const issue = new Date().toLocaleString("en-US", { month: "long", year: "numeric" }).toUpperCase();
  const folioPx = 17 * s;
  const track = folioPx * 0.3;

  // ── the headline: a serif, centred, up to three lines ──
  const head = i.headline.trim() || "Your headline";
  const serif = (px: number) => `700 ${px}px ${f.playfair}`;
  const headTop = folioTop + folioH + 30 * s;
  const headMaxH = H * (square ? 0.175 : 0.215);
  const hl = fitLines(ctx, head, serif, colW - 40 * s, headMaxH, (square ? 76 : 88) * s, 42 * s, 1.1, 3);
  const headBottom = headTop + hl.lines.length * hl.lh;

  // ── the cover line and the small print, laid out from the bottom up ──
  const note = [i.hypothetical ? HYPOTHETICAL_NOTE : "", i.source ? `Source: ${i.source}` : ""].filter(Boolean).join("  ·  ");
  const notePx = 16.5 * s;
  ctx.font = `400 ${notePx}px ${f.sans}`;
  const noteLines = note ? wrap(ctx, note, colW).slice(0, 2) : [];
  const noteLh = notePx * 1.45;
  const floor = bottom - inset - 26 * s;
  const noteTop = floor - noteLines.length * noteLh;
  const line = coverLine(i);

  fade(0, headBottom + 190 * s, 0.86);
  fade(bottom, bottom - Math.min(H * 0.52, 640 * s), 0.95, 0.8);

  ctx.strokeStyle = "rgba(255,255,255,0.55)";
  ctx.lineWidth = Math.max(1, 1.5 * s);
  ctx.strokeRect(inset, inset, W - inset * 2, bottom - inset * 2);

  // Folio.
  const rule = (x0: number, x1: number, y: number, colour: string, weight = 1.2) => {
    ctx.fillStyle = colour;
    ctx.fillRect(x0, Math.round(y), x1 - x0, Math.max(1, weight * s));
  };
  rule(inner, W - inner, folioTop, "rgba(255,255,255,0.7)");
  rule(inner, W - inner, folioTop + folioH, "rgba(255,255,255,0.7)");
  ctx.font = `600 ${folioPx}px ${f.sans}`;
  const baseY = folioTop + folioH / 2 + folioPx * 0.36;
  const issueW = spacedWidth(ctx, issue, track);
  let kick = kicker;
  const room = colW - issueW - 40 * s;
  while (kick && spacedWidth(ctx, kick, track) > room) kick = kick.slice(0, -1);
  if (kick !== kicker) kick = `${kick.trimEnd()}…`;
  ctx.fillStyle = "#FFFFFF";
  if (kick) {
    spaced(ctx, kick, inner, baseY, track);
    ctx.fillStyle = "rgba(255,255,255,0.72)";
    spaced(ctx, issue, W - inner, baseY, track, "right");
  } else {
    spaced(ctx, issue, W / 2 - issueW / 2, baseY, track);
  }

  // Headline.
  ctx.textAlign = "center";
  ctx.font = serif(hl.px);
  ctx.fillStyle = "#FFFFFF";
  soft(true, 22);
  hl.lines.forEach((l, n) => ctx.fillText(l, W / 2, headTop + hl.px * 0.92 + n * hl.lh));
  soft(false);

  if (line) {
    const label = (px: number) => `italic 500 ${px}px ${f.serif}`;
    const figFace = lining === "ready" ? `"${LINING}", ${f.playfair}` : f.playfair;
    const figFont = (px: number) => `700 ${px}px ${figFace}`;
    const gap = 30 * s;
    const ruleGap = 22 * s;
    const labelBottom = noteTop - (noteLines.length ? 26 * s : 6 * s);

    if (line.versus) {
      // Two figures either side of a thin vertical rule.
      const half = colW / 2 - 40 * s;
      const sides = [line, line.versus];
      const labs = sides.map((v) => fitLines(ctx, v.label, label, half, 90 * s, 33 * s, 24 * s, 1.2, 2));
      const labH = Math.max(...labs.map((l) => l.lines.length * l.lh));
      let figPx = (square ? 84 : 96) * s;
      for (const v of sides) figPx = Math.min(figPx, shrink(ctx, v.figure, figFont, half, figPx, 44 * s));
      const labTop = labelBottom - labH;
      const ruleY = labTop - ruleGap;
      const figBase = ruleY - ruleGap - figPx * 0.06;
      const figTop = figBase - figPx * 0.78;
      sides.forEach((v, k) => {
        const cx = W / 2 + (k ? 1 : -1) * (colW / 4 + 4 * s);
        ctx.textAlign = "center";
        ctx.font = figFont(figPx);
        ctx.fillStyle = k ? accent : "#FFFFFF";
        soft(true);
        ctx.fillText(v.figure, cx, figBase);
        soft(false);
        rule(cx - 34 * s, cx + 34 * s, ruleY, k ? accent : "rgba(255,255,255,0.8)", 1.6);
        ctx.font = label(labs[k].px);
        ctx.fillStyle = "rgba(255,255,255,0.92)";
        soft(true, 10);
        labs[k].lines.forEach((l, n) => ctx.fillText(l, cx, labTop + labs[k].px * 0.9 + n * labs[k].lh));
        soft(false);
      });
      ctx.fillStyle = "rgba(255,255,255,0.6)";
      ctx.fillRect(W / 2 - Math.max(0.5, 0.75 * s), figTop, Math.max(1, 1.5 * s), labelBottom - figTop);
    } else {
      const lab = fitLines(ctx, line.label, label, Math.min(colW, 760 * s), 96 * s, 36 * s, 25 * s, 1.22, 2);
      const labH = lab.lines.length * lab.lh;
      const figPx = shrink(ctx, line.figure, figFont, colW, (square ? 168 : 196) * s, 60 * s);
      const labTop = labelBottom - labH;
      const ruleY = labTop - ruleGap - 4 * s;
      const figBase = ruleY - gap;
      ctx.textAlign = "center";
      ctx.font = figFont(figPx);
      ctx.fillStyle = accent;
      soft(true, 24);
      ctx.fillText(line.figure, W / 2, figBase);
      soft(false);
      // A hairline with a small diamond at its centre anchors the figure.
      const rw = 150 * s;
      rule(W / 2 - rw, W / 2 - 12 * s, ruleY, "rgba(255,255,255,0.75)", 1.2);
      rule(W / 2 + 12 * s, W / 2 + rw, ruleY, "rgba(255,255,255,0.75)", 1.2);
      ctx.save();
      ctx.translate(W / 2, ruleY + 0.6 * s);
      ctx.rotate(Math.PI / 4);
      ctx.fillStyle = accent;
      const d = 6 * s;
      ctx.fillRect(-d / 2, -d / 2, d, d);
      ctx.restore();
      ctx.font = label(lab.px);
      ctx.fillStyle = "#FFFFFF";
      soft(true, 10);
      lab.lines.forEach((l, n) => ctx.fillText(l, W / 2, labTop + lab.px * 0.9 + n * lab.lh));
      soft(false);
    }
  }

  if (noteLines.length) {
    ctx.textAlign = "center";
    ctx.font = `400 ${notePx}px ${f.sans}`;
    ctx.fillStyle = "rgba(255,255,255,0.72)";
    noteLines.forEach((l, n) => ctx.fillText(l, W / 2, noteTop + notePx + n * noteLh));
  }
  ctx.restore();
  ctx.textAlign = "left";
  drawBand(ctx, f, pal, byline, W, H, pad, s);
}
