"use client";

import { inkOn, mix, rgba, type Fonts } from "@/lib/thumbs/kit";
import { HYPOTHETICAL_NOTE, type Infographic } from "../infographic-spec";
import { PALETTES, accentOf, cover, drawBand, fit, spaced, spacedWidth, wrap, type Byline, type EditorialPalette } from "../editorial";

/**
 * The newsstand cover, in the manner of a sports weekly: the kicker set as a masthead in a solid
 * colour bar across the top, the photo full bleed beneath it, the key figure in a tilted round
 * sticker (or a head-to-head strip for a comparison), and the headline stacked huge and condensed
 * low on the cover, each line filling the column and stepping down in size. The band stays.
 */

const W = 1080;
type Line = { figure: string; label: string; versus?: { figure: string; label: string } };

/** The one line the cover carries: the figure that matters and a few words, or two values for a comparison. */
function keyLine(i: Infographic): Line | null {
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

const anton = (f: Fonts) => (px: number) => `${px}px ${f.anton}`;

/** Every way to split the words into n lines, in order (n - 1 cut points). */
function splits(count: number, n: number): number[][] {
  if (n === 1) return [[]];
  const out: number[][] = [];
  const go = (from: number, left: number, acc: number[]) => {
    if (!left) return void out.push(acc);
    for (let c = from; c <= count - left; c++) go(c + 1, left - 1, [...acc, c]);
  };
  go(1, n - 1, []);
  return out;
}

/**
 * The stacked headline: each line sized to fill the column, capped, and never larger than the line
 * above it, so it steps down. Of every way to break it into one to four lines, keeps the one that
 * fills the box with the most type, with a nudge toward larger smallest lines.
 */
function stackHeadline(ctx: CanvasRenderingContext2D, f: Fonts, text: string, maxW: number, maxH: number, maxPx: number, minPx: number, gap: number) {
  const words = text.trim().toUpperCase().split(/\s+/).filter(Boolean).slice(0, 18);
  if (!words.length) words.push("YOUR HEADLINE");
  ctx.font = anton(f)(100);
  const cap = (ctx.measureText("H").actualBoundingBoxAscent || 74) / 100;
  const widths = new Map<string, number>();
  const w100 = (t: string) => {
    if (!widths.has(t)) widths.set(t, ctx.measureText(t).width);
    return widths.get(t)!;
  };
  let pick: { texts: string[]; px: number[] } | null = null;
  let best = -Infinity;
  for (let n = 1; n <= Math.min(4, words.length); n++)
    for (const cuts of splits(words.length, n)) {
      const edges = [0, ...cuts, words.length];
      const texts = edges.slice(0, -1).map((e, k) => words.slice(e, edges[k + 1]).join(" "));
      let prev = maxPx;
      let px = texts.map((t) => (prev = Math.min(prev, (maxW / w100(t)) * 100)));
      const room = maxH - gap * (n - 1);
      const h = px.reduce((a, b) => a + b * cap, 0);
      if (h > room) px = px.map((p) => (p * room) / h);
      const small = Math.min(...px);
      const ink = texts.reduce((a, t, k) => a + ((w100(t) * px[k]) / 100) * px[k] * cap, 0) / (maxW * maxH);
      // A line far short of the column leaves a ragged hole in the stack.
      const ragged = texts.reduce((a, t, k) => a + Math.max(0, 0.72 - (w100(t) * px[k]) / 100 / maxW), 0);
      const score = ink + (small / maxPx) * 0.35 - ragged * 0.6 - (small < minPx ? 1 : 0);
      if (score > best) {
        best = score;
        pick = { texts, px };
      }
    }
  const lines = pick!.texts.map((t, k) => {
    const px = Math.floor(pick!.px[k]);
    ctx.font = anton(f)(px);
    const m = ctx.measureText(t);
    return { text: t, px, asc: m.actualBoundingBoxAscent || px * cap, w: m.width };
  });
  return { lines, h: lines.reduce((a, l) => a + l.asc, 0) + gap * (lines.length - 1) };
}

/** A canvas path for a polygon. */
function poly(ctx: CanvasRenderingContext2D, pts: [number, number][]) {
  ctx.beginPath();
  pts.forEach(([x, y], k) => (k ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
  ctx.closePath();
}

export function drawNewsstandCover(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, pal: EditorialPalette, photo: HTMLImageElement, byline: Byline, H: number, s: number, pad: number, band: number): void {
  const light = inkOn(pal.bg[0], "#000000") !== "#FFFFFF";
  // A light palette has no dark to fade the photo into: the forest one's dark does it, the cream becomes the masthead.
  const dark = light ? PALETTES[0].bg[1] : mix(pal.bg[1], "#000000", 0.25);
  const accent = light ? PALETTES[0].colors[0] : accentOf(pal);
  const barFill = light ? pal.bg[0] : accent;
  const barInk = light ? pal.ink : inkOn(barFill, "#0B0B0B");
  const bottom = H - band;
  const sq = H < 1200;

  ctx.save();
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  cover(ctx, photo, 0, 0, W, bottom, 0.5, sq ? 0.26 : 0.3);

  // ── masthead: the kicker in a solid bar ──
  const kicker = (i.kicker || "").trim().toUpperCase();
  // With no kicker the masthead shrinks to a solid colour strip.
  const barH = kicker ? (sq ? 108 : 124) * s : 16 * s;
  ctx.fillStyle = barFill;
  ctx.fillRect(0, 0, W, barH);
  // A hairline under the bar, a beat of photo, then a thin second rule: the issue-line look.
  ctx.fillStyle = rgba(dark, 0.55);
  ctx.fillRect(0, barH, W, 3 * s);
  ctx.fillStyle = light ? accentOf(pal) : rgba("#FFFFFF", 0.9);
  if (kicker) ctx.fillRect(pad, barH + 14 * s, W - pad * 2, 2 * s);
  if (kicker) {
    let px = (sq ? 80 : 88) * s;
    const track = (p: number) => p * 0.09;
    ctx.font = anton(f)(px);
    const room = W - pad * 2 - 70 * s;
    while (px > 30 * s && spacedWidth(ctx, kicker, track(px)) > room) ctx.font = anton(f)((px -= 2));
    const asc = ctx.measureText("H").actualBoundingBoxAscent || px * 0.74;
    ctx.fillStyle = barInk;
    spaced(ctx, kicker, pad, barH / 2 + asc / 2, track(px));
    // Three racing slashes at the right end of the bar.
    ctx.fillStyle = light ? accentOf(pal) : barInk;
    const sw = 11 * s;
    const lean = barH * 0.22;
    for (let k = 0; k < 3; k++) {
      const x = W - pad - k * sw * 1.9;
      poly(ctx, [
        [x - sw + lean, barH * 0.27],
        [x + lean, barH * 0.27],
        [x - lean, barH * 0.73],
        [x - sw - lean, barH * 0.73],
      ]);
      ctx.fill();
    }
  }

  // ── what goes low on the cover, planned bottom-up ──
  const note = [i.hypothetical ? HYPOTHETICAL_NOTE : "", i.source ? `Source: ${i.source}` : ""].filter(Boolean).join(" ");
  ctx.font = `500 ${18 * s}px ${f.sans}`;
  const noteLines = note ? wrap(ctx, note, W - pad * 2).slice(0, 2) : [];
  const noteLh = 24 * s;
  const noteH = noteLines.length ? noteLines.length * noteLh + 22 * s : 0;
  const base = bottom - pad * 0.62 - noteH;

  const line = keyLine(i);
  const colW = W - pad * 2;
  const headGap = 12 * s;
  const head = stackHeadline(ctx, f, i.headline, colW, (sq ? 280 : 340) * s, (sq ? 160 : 180) * s, 54 * s, headGap);
  const headTop = base - head.h;

  const D = (sq ? 244 : 318) * s;
  const rowGap = (sq ? 22 : 30) * s;
  const rowH = line ? (line.versus ? (sq ? 168 : 188) * s : D) : 0;
  const rowTop = headTop - (line ? rowGap + rowH : 0);

  // The fade from the bottom: deep where the type is, gone by the top of the row.
  const fadeTop = Math.max(barH, rowTop - (line?.versus ? 140 : 90) * s);
  const g = ctx.createLinearGradient(0, bottom, 0, fadeTop);
  g.addColorStop(0, rgba(dark, 0.96));
  g.addColorStop(Math.min(0.9, (bottom - headTop + 30 * s) / (bottom - fadeTop)), rgba(dark, 0.82));
  g.addColorStop(1, rgba(dark, 0));
  ctx.fillStyle = g;
  ctx.fillRect(0, fadeTop, W, bottom - fadeTop);

  // ── the headline: stacked, filling the column, stepping down ──
  ctx.shadowColor = "rgba(0,0,0,0.35)";
  ctx.shadowBlur = 18 * s;
  let y = headTop;
  head.lines.forEach((l, n) => {
    y += l.asc;
    ctx.font = anton(f)(l.px);
    ctx.fillStyle = "#FFFFFF";
    ctx.fillText(l.text, pad, y);
    y += n < head.lines.length - 1 ? headGap : 0;
  });
  ctx.shadowColor = "transparent";
  ctx.shadowBlur = 0;

  // ── the key figure ──
  if (line?.versus) {
    // Head to head: two colour blocks with a slanted seam and a VS disc on it.
    const x0 = pad;
    const x1 = W - pad;
    const mid = W / 2;
    const slant = 34 * s;
    const top = rowTop;
    const bot = rowTop + rowH;
    ctx.fillStyle = rgba(mix(dark, "#000000", 0.2), 0.9);
    poly(ctx, [
      [x0, top],
      [mid + slant, top],
      [mid - slant, bot],
      [x0, bot],
    ]);
    ctx.fill();
    ctx.fillStyle = accent;
    poly(ctx, [
      [mid + slant, top],
      [x1, top],
      [x1, bot],
      [mid - slant, bot],
    ]);
    ctx.fill();
    const side = (fig: string, label: string, left: number, w: number, ink: string, sub: string, align: "left" | "right") => {
      const inset = 30 * s;
      const tx = align === "left" ? left + inset : left + w - inset;
      const maxW = w - inset * 2 - slant;
      let lpx = 21 * s;
      ctx.font = `700 ${lpx}px ${f.sans}`;
      const lab = label.toUpperCase();
      while (lpx > 13 * s && spacedWidth(ctx, lab, lpx * 0.16) > maxW) ctx.font = `700 ${(lpx -= 1)}px ${f.sans}`;
      ctx.fillStyle = sub;
      spaced(ctx, lab, tx, top + inset + lpx * 0.8, lpx * 0.16, align);
      let px = (sq ? 96 : 110) * s;
      ctx.font = anton(f)(px);
      while (px > 36 * s && ctx.measureText(fig.toUpperCase()).width > maxW) ctx.font = anton(f)((px -= 2));
      ctx.fillStyle = ink;
      ctx.textAlign = align;
      ctx.fillText(fig.toUpperCase(), tx, bot - inset * 0.9);
      ctx.textAlign = "left";
    };
    const accentInk = inkOn(accent, "#0B0B0B");
    side(line.figure, line.label, x0, mid - x0, "#FFFFFF", rgba("#FFFFFF", 0.72), "left");
    side(line.versus.figure, line.versus.label, mid, x1 - mid, accentInk, rgba(accentInk, 0.75), "right");
    // The VS disc on the seam.
    const r = (sq ? 38 : 44) * s;
    const cy = (top + bot) / 2;
    ctx.fillStyle = "#FFFFFF";
    ctx.beginPath();
    ctx.arc(mid, cy, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = dark;
    ctx.lineWidth = 4 * s;
    ctx.stroke();
    ctx.fillStyle = "#0B0B0B";
    ctx.font = anton(f)(r * 0.95);
    ctx.textAlign = "center";
    const asc = ctx.measureText("VS").actualBoundingBoxAscent || r * 0.7;
    ctx.fillText("VS", mid, cy + asc / 2);
    ctx.textAlign = "left";
  } else if (line) {
    // The sticker: a tilted accent disc on the right, the figure filling it.
    const cx = W - pad * 0.7 - D / 2;
    const cy = rowTop + D / 2;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-0.12);
    ctx.shadowColor = "rgba(0,0,0,0.35)";
    ctx.shadowBlur = 24 * s;
    ctx.shadowOffsetY = 6 * s;
    ctx.fillStyle = accent;
    ctx.beginPath();
    ctx.arc(0, 0, D / 2, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowColor = "transparent";
    const ink = inkOn(accent, "#0B0B0B");
    ctx.strokeStyle = rgba(ink, 0.85);
    ctx.lineWidth = 2.5 * s;
    ctx.beginPath();
    ctx.arc(0, 0, D / 2 - 12 * s, 0, Math.PI * 2);
    ctx.stroke();
    const fig = line.figure.toUpperCase();
    let px = D * 0.5;
    ctx.font = anton(f)(px);
    while (px > 30 * s && ctx.measureText(fig).width > D * 0.7) ctx.font = anton(f)((px -= 2));
    const m = ctx.measureText(fig);
    const asc = m.actualBoundingBoxAscent || px * 0.74;
    ctx.fillStyle = ink;
    ctx.textAlign = "center";
    ctx.fillText(fig, 0, asc / 2 - D * 0.02);
    // Thick underline under the figure, like a marker stroke.
    const uw = Math.min(m.width, D * 0.5);
    ctx.fillRect(-uw / 2, asc / 2 + D * 0.06, uw, 7 * s);
    ctx.restore();

    // The cover line: what the figure is, beside the sticker.
    const lw = W - pad * 2 - D - 40 * s;
    const lab = fit(ctx, line.label, (p) => `700 ${p}px ${f.sans}`, Math.min(lw, 470 * s), D * 0.62, (sq ? 34 : 38) * s, 22 * s, 1.18, 3);
    const labH = lab.lines.length * lab.lh;
    const ly = rowTop + D - labH - 6 * s;
    ctx.fillStyle = accent;
    ctx.fillRect(pad, ly - 26 * s, 64 * s, 7 * s);
    ctx.font = `700 ${lab.px}px ${f.sans}`;
    ctx.fillStyle = "#FFFFFF";
    ctx.shadowColor = "rgba(0,0,0,0.5)";
    ctx.shadowBlur = 14 * s;
    lab.lines.forEach((l, n) => ctx.fillText(l, pad, ly + lab.px * 0.92 + n * lab.lh));
    ctx.shadowColor = "transparent";
    ctx.shadowBlur = 0;
  }

  if (noteLines.length) {
    ctx.font = `500 ${18 * s}px ${f.sans}`;
    ctx.fillStyle = "rgba(255,255,255,0.72)";
    ctx.textAlign = "left";
    noteLines.forEach((l, n) => ctx.fillText(l, pad, base + 22 * s + 16 * s + n * noteLh));
  }
  // A thin accent stripe where the photo meets the band.
  ctx.fillStyle = accent;
  ctx.fillRect(0, bottom - 5 * s, W, 5 * s);
  ctx.restore();
  drawBand(ctx, f, pal, byline, W, H, pad, s);
}
