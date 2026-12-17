"use client";

import { inkOn, mix, rgba, type Fonts } from "@/lib/thumbs/kit";

/**
 * The house look for post graphics and infographics: a deep, quiet colour with
 * one accent, a spaced kicker after a short rule, a condensed all-caps headline,
 * an accent subline and a solid footer band carrying the advisor's name. Every
 * piece is drawn here so photo graphics, cards and infographics match.
 */

export interface EditorialPalette {
  id: string;
  label: string;
  /** [background, footer band] */
  bg: [string, string];
  /** Main text. */
  ink: string;
  /** [accent, ink, muted, second accent]: the accent leads, charts use the rest. */
  colors: [string, string, string, string];
}

export const PALETTES: EditorialPalette[] = [
  { id: "forest", label: "Forest", bg: ["#13221A", "#0D1712"], ink: "#FFFFFF", colors: ["#F2C94C", "#FFFFFF", "#7E8F85", "#8FD3B0"] },
  { id: "navy", label: "Navy", bg: ["#0E1E38", "#09152A"], ink: "#FFFFFF", colors: ["#E8B65A", "#FFFFFF", "#7A8AA6", "#7FB2FF"] },
  { id: "charcoal", label: "Charcoal", bg: ["#17181A", "#0E0F10"], ink: "#FFFFFF", colors: ["#FF6A4D", "#FFFFFF", "#85878C", "#F2C94C"] },
  { id: "paper", label: "Paper", bg: ["#F4F1EA", "#13221A"], ink: "#13221A", colors: ["#A8771E", "#13221A", "#8C8A82", "#2E6B4F"] },
];

const isHex = (c?: string): c is string => !!c && /^#[0-9a-f]{6}$/i.test(c);

/** The advisor's brand colours in the house look: their main colour, deepened until white type reads on it, and their accent. */
export function brandPalette(brand?: string[]): EditorialPalette | null {
  if (!isHex(brand?.[0])) return null;
  let base = brand![0];
  for (let k = 0; k < 8 && inkOn(base, "#000000") !== "#FFFFFF"; k++) base = mix(base, "#000000", 0.25);
  const accent = isHex(brand?.[1]) && brand![1].toLowerCase() !== brand![0].toLowerCase() ? brand![1] : "#F2C94C";
  return { id: "brand", label: "Your brand", bg: [base, mix(base, "#000000", 0.3)], ink: "#FFFFFF", colors: [accent, "#FFFFFF", mix(base, "#FFFFFF", 0.5), mix(accent, "#FFFFFF", 0.4)] };
}

export const accentOf = (p: EditorialPalette) => p.colors[0];
export const mutedOf = (p: EditorialPalette) => p.colors[2];
/** Text on the footer band (the paper palette's band is dark). */
export const bandInk = (p: EditorialPalette) => inkOn(p.bg[1], "#13221A");
/** The accent where it sits on the band. */
export const bandAccent = (p: EditorialPalette) => (inkOn(p.bg[1], "#000000") === "#FFFFFF" && p.id === "paper" ? "#F2C94C" : accentOf(p));

// ── type helpers ─────────────────────────────────────────────────────────────

export function wrap(ctx: CanvasRenderingContext2D, text: string, maxW: number) {
  const lines: string[] = [];
  let line = "";
  for (const word of text.trim().split(/\s+/)) {
    if (!word) continue;
    const next = line ? `${line} ${word}` : word;
    if (line && ctx.measureText(next).width > maxW) {
      lines.push(line);
      line = word;
    } else line = next;
  }
  if (line) lines.push(line);
  return lines;
}

/** The largest size at which the text fits the box in at most maxLines lines, and its lines. */
export function fit(ctx: CanvasRenderingContext2D, text: string, font: (px: number) => string, maxW: number, maxH: number, from: number, to: number, leading = 1.1, maxLines = 4) {
  for (let px = Math.round(from); px >= to; px -= 2) {
    ctx.font = font(px);
    const lines = wrap(ctx, text, maxW);
    const widest = Math.max(0, ...lines.map((l) => ctx.measureText(l).width));
    if (lines.length <= maxLines && lines.length * px * leading <= maxH && widest <= maxW) return { px, lines, lh: px * leading };
  }
  ctx.font = font(to);
  const lines = wrap(ctx, text, maxW);
  if (lines.length > maxLines) {
    lines.length = maxLines;
    lines[maxLines - 1] = `${lines[maxLines - 1].replace(/[,;:.]?$/, "")}…`;
  }
  return { px: to, lines, lh: to * leading };
}

/** The largest size, down to `to`, at which one line fits maxW. */
export function oneLine(ctx: CanvasRenderingContext2D, text: string, font: (px: number) => string, maxW: number, from: number, to: number) {
  for (let px = Math.round(from); px > to; px -= 2) {
    ctx.font = font(px);
    if (ctx.measureText(text).width <= maxW) return px;
  }
  return to;
}

/** Width of letter-spaced text. */
export function spacedWidth(ctx: CanvasRenderingContext2D, text: string, tracking: number) {
  return [...text].reduce((w, ch) => w + ctx.measureText(ch).width + tracking, 0) - (text ? tracking : 0);
}

/** Letter-spaced text, drawn a character at a time (canvas letterSpacing isn't in every browser yet). */
export function spaced(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, tracking: number, align: "left" | "right" = "left") {
  const prev = ctx.textAlign;
  ctx.textAlign = "left";
  let cx = align === "right" ? x - spacedWidth(ctx, text, tracking) : x;
  for (const ch of text) {
    ctx.fillText(ch, cx, y);
    cx += ctx.measureText(ch).width + tracking;
  }
  ctx.textAlign = prev;
}

export function rr(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  const k = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + k, y);
  ctx.arcTo(x + w, y, x + w, y + h, k);
  ctx.arcTo(x + w, y + h, x, y + h, k);
  ctx.arcTo(x, y + h, x, y, k);
  ctx.arcTo(x, y, x + w, y, k);
  ctx.closePath();
}

/** Fills the box with the image, cropped; ax/ay say which part to keep (0.5, 0.3: centre, upper third, where a face usually is). */
export function cover(ctx: CanvasRenderingContext2D, img: HTMLImageElement, x: number, y: number, w: number, h: number, ax = 0.5, ay = 0.3) {
  const r = Math.max(w / img.naturalWidth, h / img.naturalHeight);
  const dw = img.naturalWidth * r;
  const dh = img.naturalHeight * r;
  ctx.save();
  ctx.beginPath();
  ctx.rect(x, y, w, h);
  ctx.clip();
  ctx.drawImage(img, x + (w - dw) * ax, y + (h - dh) * ay, dw, dh);
  ctx.restore();
}

// ── the pieces ───────────────────────────────────────────────────────────────

export const display = (f: Fonts, weight = 800) => (px: number) => `${weight} ${px}px ${f.barlow}`;

/** "── FOR BUSINESS OWNERS": a short accent rule, then the kicker, spaced. Returns its height. */
export function measureKicker(s: number) {
  return 34 * s;
}
export function drawKicker(ctx: CanvasRenderingContext2D, f: Fonts, p: EditorialPalette, text: string, x: number, y: number, maxW: number, s: number) {
  const label = text.trim().toUpperCase();
  if (!label) return 0;
  const rule = 58 * s;
  const gap = 22 * s;
  let px = 27 * s;
  ctx.font = `600 ${px}px ${f.sans}`;
  while (px > 16 * s && rule + gap + spacedWidth(ctx, label, px * 0.2) > maxW) {
    px -= 1;
    ctx.font = `600 ${px}px ${f.sans}`;
  }
  ctx.fillStyle = accentOf(p);
  ctx.fillRect(x, y + 13 * s, rule, 4 * s);
  ctx.textBaseline = "alphabetic";
  spaced(ctx, label, x + rule + gap, y + 25 * s, px * 0.2);
  return measureKicker(s);
}

export interface TitleBlock {
  kicker?: string;
  headline: string;
  subline?: string;
}

/** Lays out kicker, headline and subline for a column maxW wide and at most maxH tall. */
export function planTitle(ctx: CanvasRenderingContext2D, f: Fonts, t: TitleBlock, maxW: number, maxH: number, s: number, big = 150, small = 60, maxLines = 4) {
  const kickH = t.kicker?.trim() ? measureKicker(s) + 34 * s : 0;
  const sub = t.subline?.trim() ?? "";
  const subFit = sub ? fit(ctx, sub, display(f, 600), maxW, 150 * s, 66 * s, 34 * s, 1.08, 2) : null;
  const subH = subFit ? subFit.lines.length * subFit.lh + 26 * s : 0;
  const head = fit(ctx, t.headline.trim().toUpperCase() || "YOUR HEADLINE", display(f, 800), maxW, Math.max(80 * s, maxH - kickH - subH), big * s, small * s, 0.98, maxLines);
  return { kickH, head, sub: subFit, subH, h: kickH + head.lines.length * head.lh + subH };
}

/** Draws a planned title from (x, y) down. */
export function drawTitle(ctx: CanvasRenderingContext2D, f: Fonts, p: EditorialPalette, t: TitleBlock, plan: ReturnType<typeof planTitle>, x: number, y: number, maxW: number, s: number, ink = p.ink) {
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  if (plan.kickH) {
    drawKicker(ctx, f, p, t.kicker!, x, y, maxW, s);
    y += plan.kickH;
  }
  ctx.font = display(f, 800)(plan.head.px);
  ctx.fillStyle = ink;
  plan.head.lines.forEach((l, n) => ctx.fillText(l, x, y + plan.head.px * 0.86 + n * plan.head.lh));
  y += plan.head.lines.length * plan.head.lh;
  if (plan.sub) {
    y += 26 * s;
    ctx.font = display(f, 600)(plan.sub.px);
    ctx.fillStyle = accentOf(p);
    plan.sub.lines.forEach((l, n) => ctx.fillText(l, x, y + plan.sub!.px * 0.86 + n * plan.sub!.lh));
  }
}

export interface Byline {
  name: string;
  sub: string;
  /** Right side, spaced capitals: what the advisor does. */
  tagline?: string;
  /** A small round photo before the name. */
  photo?: HTMLImageElement | null;
}

export const bandHeight = (b: Byline, s: number) => (b.name || b.sub || b.tagline ? 150 * s : 0);

/** The footer band across the bottom: name and firm on the left, the tagline on the right. Returns its height. */
export function drawBand(ctx: CanvasRenderingContext2D, f: Fonts, p: EditorialPalette, b: Byline, W: number, H: number, pad: number, s: number) {
  const h = bandHeight(b, s);
  if (!h) return 0;
  const y = H - h;
  ctx.fillStyle = p.bg[1];
  ctx.fillRect(0, y, W, h);
  const ink = bandInk(p);
  let x = pad;
  if (b.photo && b.photo.naturalWidth) {
    const d = 84 * s;
    ctx.save();
    ctx.beginPath();
    ctx.arc(x + d / 2, y + h / 2, d / 2, 0, Math.PI * 2);
    ctx.clip();
    cover(ctx, b.photo, x, y + h / 2 - d / 2, d, d, 0.5, 0.25);
    ctx.restore();
    ctx.strokeStyle = bandAccent(p);
    ctx.lineWidth = 3 * s;
    ctx.beginPath();
    ctx.arc(x + d / 2, y + h / 2, d / 2 + 2 * s, 0, Math.PI * 2);
    ctx.stroke();
    x += d + 26 * s;
  }
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  const two = !!(b.name && b.sub);
  const nameY = y + h / 2 + (two ? -4 * s : 13 * s);
  let leftW = 0;
  if (b.name) {
    ctx.font = `700 ${38 * s}px ${f.sans}`;
    ctx.fillStyle = ink;
    ctx.fillText(b.name, x, nameY);
    leftW = ctx.measureText(b.name).width;
  }
  if (b.sub) {
    const sy = b.name ? nameY + 40 * s : y + h / 2 + 10 * s;
    ctx.font = `400 ${26 * s}px ${f.sans}`;
    ctx.fillStyle = rgba(ink, 0.72);
    ctx.fillText(b.sub, x, sy);
    leftW = Math.max(leftW, ctx.measureText(b.sub).width);
  }
  const tag = (b.tagline ?? "").trim().toUpperCase();
  if (tag) {
    // Right-aligned spaced capitals; two lines when one would have to be too small to read.
    const room = W - pad - (x + leftW + 56 * s);
    const lines = (px: number) => {
      ctx.font = `600 ${px}px ${f.sans}`;
      if (spacedWidth(ctx, tag, px * 0.2) <= room) return [tag];
      const words = tag.split(/\s+/);
      for (let k = Math.ceil(words.length / 2); k < words.length; k++) {
        const two = [words.slice(0, k).join(" "), words.slice(k).join(" ")];
        if (two.every((l) => spacedWidth(ctx, l, px * 0.2) <= room)) return two;
      }
      return null;
    };
    for (let px = 24 * s; px >= 19 * s; px -= 1) {
      const ls = lines(px);
      if (!ls) continue;
      ctx.fillStyle = bandAccent(p);
      const lh = px * 1.5;
      const top = y + h / 2 - ((ls.length - 1) * lh) / 2 + px * 0.36;
      ls.forEach((l, n) => spaced(ctx, l, W - pad, top + n * lh, px * 0.2, "right"));
      break;
    }
  }
  return h;
}

/** A deep scrim over a photo so type reads on anything: from the edge it starts at, fading out over `len`. */
export function scrim(ctx: CanvasRenderingContext2D, p: EditorialPalette, W: number, from: number, len: number, down: boolean, strength = 0.9) {
  const base = inkOn(p.bg[0], "#000000") === "#FFFFFF" ? p.bg[0] : "#0D1712";
  const y0 = down ? from : from - len;
  const g = ctx.createLinearGradient(0, from, 0, down ? from + len : from - len);
  g.addColorStop(0, rgba(base, strength));
  g.addColorStop(0.45, rgba(base, strength * 0.72));
  g.addColorStop(1, rgba(base, 0));
  ctx.fillStyle = g;
  ctx.fillRect(0, y0, W, len);
}

/** A quiet texture for cards: a hairline grid that fades toward the bottom, and an accent arc in the corner. */
export function cardBackground(ctx: CanvasRenderingContext2D, p: EditorialPalette, W: number, H: number, s: number) {
  ctx.fillStyle = p.bg[0];
  ctx.fillRect(0, 0, W, H);
  const step = 72 * s;
  ctx.lineWidth = 1;
  for (let y = step; y < H; y += step) {
    ctx.strokeStyle = rgba(p.ink, 0.045 * (1 - y / H));
    ctx.beginPath();
    ctx.moveTo(0, y + 0.5);
    ctx.lineTo(W, y + 0.5);
    ctx.stroke();
  }
  for (let x = step; x < W; x += step) {
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, rgba(p.ink, 0.045));
    g.addColorStop(1, rgba(p.ink, 0));
    ctx.strokeStyle = g;
    ctx.beginPath();
    ctx.moveTo(x + 0.5, 0);
    ctx.lineTo(x + 0.5, H);
    ctx.stroke();
  }
  ctx.strokeStyle = rgba(accentOf(p), 0.5);
  ctx.lineWidth = 3 * s;
  ctx.beginPath();
  ctx.arc(W, 0, 300 * s, Math.PI / 2, Math.PI);
  ctx.stroke();
  ctx.strokeStyle = rgba(accentOf(p), 0.22);
  ctx.beginPath();
  ctx.arc(W, 0, 380 * s, Math.PI / 2, Math.PI);
  ctx.stroke();
}
