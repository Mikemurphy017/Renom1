"use client";

import { inkOn, loadFonts, rgba, type Fonts } from "@/lib/thumbs/kit";
import { drawEditorialCover } from "./covers/editorial";
import { drawModernCover } from "./covers/modern";
import { drawNewsstandCover } from "./covers/newsstand";
import { personIn, subjectOf, type CoverExtras } from "./covers/shared";
import type { PostAspect } from "@/lib/types";
import { HYPOTHETICAL_NOTE, type Infographic } from "./infographic-spec";
import { PALETTES, accentOf, bandHeight, brandPalette as editorialBrand, cardBackground, cover, display, drawBand, drawTitle, fit, mutedOf, oneLine, planTitle, scrim, spaced, spacedWidth, wrap, type EditorialPalette } from "./editorial";

/**
 * Infographics for posts, drawn in the browser on a canvas in the house look
 * (lib/posts/editorial): a big number, bars, a donut, a side-by-side, a growth
 * line or numbered steps, flat and crisp on a deep colour with one accent.
 */

export type InfoPalette = EditorialPalette;
export const INFO_PALETTES: InfoPalette[] = PALETTES;
/** The advisor's brand colours as a palette, if they've set them. */
export const brandPalette = (brand?: string[]): InfoPalette | null => editorialBrand(brand);

/**
 * Where the advisor's photo goes. "cover" and "side" keep the whole photo clear of type
 * (the magazine looks); "hero" puts the title over its lower edge; "circle" is small in the band.
 */
export type PhotoPlace = "cover" | "side" | "hero" | "circle";
export const PHOTO_PLACES: [PhotoPlace, string][] = [
  ["cover", "Magazine cover"],
  ["side", "Side panel"],
  ["hero", "Words over the photo"],
  ["circle", "Small, by your name"],
];

/** How a magazine cover is dressed: the original, or one of the newsstand looks. */
export type CoverStyle = "classic" | "newsstand" | "editorial" | "modern";
export const COVER_STYLES: [CoverStyle, string][] = [
  ["classic", "Classic"],
  ["newsstand", "Bold"],
  ["editorial", "Editorial"],
  ["modern", "Modern"],
];

export interface InfographicInput {
  spec: Infographic;
  /** A photo of the advisor (an AI image) to put on it, and where (PhotoPlace). */
  photo?: HTMLImageElement | null;
  photoPlace?: PhotoPlace;
  /** The look of the magazine cover (only used when photoPlace is "cover"). */
  coverStyle?: CoverStyle;
  /** The big title across the top of a newsstand-style cover (the advisor's firm, say). */
  masthead?: string;
  palette: InfoPalette;
  aspect: PostAspect;
  name: string;
  sub: string;
  /** Right side of the footer band: what the advisor does. */
  tagline?: string;
}

const W = 1080;
const HEIGHTS: Record<PostAspect, number> = { "1:1": 1080, "4:5": 1350, "16:9": 608 };
type Box = { x: number; y: number; w: number; h: number };
const num = (f: Fonts, w = 800) => display(f, w);
/** Chart colours after the accent: the ink, then quieter tones. */
const tone = (p: InfoPalette, n: number) => (n === 0 ? accentOf(p) : n === 1 ? rgba(p.ink, 0.86) : n === 2 ? p.colors[3] : mutedOf(p));

/** The one line a magazine cover carries: the figure that matters and a few words, or two values for a comparison. */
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

/**
 * The magazine cover: the photo fills the card and the words stay few, the kicker and headline across the top
 * on a soft fade, one cover line low down, the advisor's band. Any illustration note or source stays, small.
 */
function drawMagazine(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, pal: InfoPalette, photo: HTMLImageElement, byline: Parameters<typeof drawBand>[3], H: number, s: number, pad: number, band: number, extras?: CoverExtras) {
  void extras;
  // A light palette has no dark to fade the photo into: use the forest one's for the photo, keep its band.
  const light = inkOn(pal.bg[0], "#000000") !== "#FFFFFF";
  const p = light ? PALETTES[0] : pal;
  const bottom = H - band;
  cover(ctx, photo, 0, 0, W, bottom, 0.5, 0.3);
  const fade = (y0: number, y1: number, a: number) => {
    const g = ctx.createLinearGradient(0, y0, 0, y1);
    g.addColorStop(0, rgba(p.bg[0], a));
    g.addColorStop(1, rgba(p.bg[0], 0));
    ctx.fillStyle = g;
    ctx.fillRect(0, Math.min(y0, y1), W, Math.abs(y1 - y0));
  };

  const title = { kicker: i.kicker, headline: i.headline };
  const plan = planTitle(ctx, f, title, W - pad * 2, H * 0.26, s, 112, 52, 3);
  fade(0, pad * 1.15 + plan.h + 170 * s, 0.9);
  drawTitle(ctx, f, p, title, plan, pad, pad * 1.15, W - pad * 2, s, "#FFFFFF");

  const note = [i.hypothetical ? HYPOTHETICAL_NOTE : "", i.source ? `Source: ${i.source}` : ""].filter(Boolean).join(" ");
  ctx.font = `400 ${19 * s}px ${f.sans}`;
  const noteLines = note ? wrap(ctx, note, W - pad * 2).slice(0, 2) : [];
  const noteH = noteLines.length ? noteLines.length * 25 * s + 14 * s : 0;
  const line = coverLine(i);
  const base = bottom - pad * 0.75 - noteH;
  fade(bottom, bottom - Math.min(H * 0.42, 520 * s), 0.92);

  if (line) {
    const accent = accentOf(p);
    const figPx = line.versus ? 92 * s : 168 * s;
    const labelW = line.versus ? W * 0.36 : W * 0.46;
    const block = (fig: string, label: string, x: number, colour: string) => {
      const lab = fit(ctx, label, (px) => `600 ${px}px ${f.sans}`, labelW, 120 * s, 34 * s, 24 * s, 1.2, 2);
      ctx.font = num(f)(figPx);
      let px = figPx;
      while (ctx.measureText(fig).width > (line.versus ? W * 0.38 : W - pad * 2) && px > 48 * s) ctx.font = num(f)((px -= 4));
      const labH = lab.lines.length * lab.lh;
      ctx.textAlign = "left";
      ctx.fillStyle = colour;
      ctx.fillText(fig, x, base - labH - 18 * s);
      ctx.font = `600 ${lab.px}px ${f.sans}`;
      ctx.fillStyle = "#FFFFFF";
      lab.lines.forEach((l, n) => ctx.fillText(l, x, base - labH + lab.px * 0.9 + n * lab.lh));
    };
    if (line.versus) {
      block(line.figure, line.label, pad, "#FFFFFF");
      const mid = W / 2 - 10 * s;
      ctx.font = `700 ${22 * s}px ${f.sans}`;
      ctx.fillStyle = accent;
      ctx.textAlign = "center";
      ctx.fillText("VS", mid, base - 70 * s);
      block(line.versus.figure, line.versus.label, mid + 44 * s, accent);
    } else {
      block(line.figure, line.label, pad, accent);
    }
  }
  if (noteLines.length) {
    ctx.font = `400 ${19 * s}px ${f.sans}`;
    ctx.fillStyle = "rgba(255,255,255,0.7)";
    ctx.textAlign = "left";
    noteLines.forEach((l, n) => ctx.fillText(l, pad, bottom - pad * 0.6 - noteH + 20 * s + n * 25 * s));
  }
  drawBand(ctx, f, pal, byline, W, H, pad, s);
}

// ── layouts ──

function drawStat(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, p: InfoPalette, b: Box, s: number) {
  const st = i.stat!;
  const pct = /^(\d{1,3}(?:\.\d+)?)\s*%$/.exec(st.value);
  ctx.textBaseline = "alphabetic";
  ctx.font = `500 ${36 * s}px ${f.sans}`;
  const label = wrap(ctx, st.label, b.w * 0.82).slice(0, 3);
  const labelH = label.length * 46 * s;
  if (pct && Number(pct[1]) <= 100) {
    // A fine ring that fills to the percentage, the figure inside it.
    const r = Math.min(b.w * 0.3, (b.h - labelH - 50 * s) / 2);
    const cx = b.x + b.w / 2;
    const cy = b.y + Math.max(r, (b.h - labelH - 50 * s) / 2);
    ctx.lineWidth = Math.max(6, r * 0.07);
    ctx.lineCap = "butt";
    ctx.strokeStyle = rgba(p.ink, 0.12);
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.stroke();
    ctx.strokeStyle = accentOf(p);
    ctx.beginPath();
    ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + (Math.PI * 2 * Number(pct[1])) / 100);
    ctx.stroke();
    const px = oneLine(ctx, st.value, num(f), r * 1.4, r * 0.9, 40);
    ctx.font = num(f)(px);
    ctx.textAlign = "center";
    ctx.fillStyle = p.ink;
    ctx.fillText(st.value, cx, cy + px * 0.34);
    ctx.font = `500 ${36 * s}px ${f.sans}`;
    ctx.fillStyle = rgba(p.ink, 0.82);
    label.forEach((l, n) => ctx.fillText(l, cx, cy + r + 70 * s + n * 46 * s));
    return;
  }
  // A huge figure in the accent, a short rule, the label under it, all left aligned.
  const px = oneLine(ctx, st.value, num(f), b.w, Math.min(400 * s, (b.h - labelH - 60 * s) / 0.86), 60);
  const top = b.y + Math.max(0, (b.h - px * 0.86 - labelH - 60 * s) / 2);
  ctx.font = num(f)(px);
  ctx.textAlign = "left";
  ctx.fillStyle = accentOf(p);
  ctx.fillText(st.value, b.x - px * 0.02, top + px * 0.8);
  const ly = top + px * 0.86 + 24 * s;
  ctx.fillStyle = rgba(p.ink, 0.3);
  ctx.fillRect(b.x, ly, 90 * s, 3 * s);
  ctx.font = `500 ${36 * s}px ${f.sans}`;
  ctx.fillStyle = rgba(p.ink, 0.88);
  label.forEach((l, n) => ctx.fillText(l, b.x, ly + 56 * s + n * 46 * s));
}

function drawBars(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, p: InfoPalette, b: Box, s: number) {
  const rows = i.series;
  const max = Math.max(...rows.map((r) => Math.abs(r.value)), 1);
  const top = rows.reduce((m, r, n) => (Math.abs(r.value) > Math.abs(rows[m].value) ? n : m), 0);
  const rowH = Math.min(b.h / rows.length, 190 * s);
  const y0 = b.y + (b.h - rowH * rows.length) / 2;
  const barH = Math.max(10 * s, Math.min(rowH * 0.2, 30 * s));
  const valPx = Math.min(64 * s, rowH * 0.42);
  ctx.textBaseline = "alphabetic";
  rows.forEach((r, n) => {
    const y = y0 + n * rowH;
    const base = y + rowH * 0.78;
    const hot = n === top;
    ctx.font = num(f, 700)(valPx);
    ctx.textAlign = "right";
    ctx.fillStyle = hot ? accentOf(p) : p.ink;
    ctx.fillText(r.display, b.x + b.w, base - barH - 14 * s);
    const vw = ctx.measureText(r.display).width;
    ctx.font = `600 ${Math.min(30 * s, rowH * 0.2)}px ${f.sans}`;
    ctx.textAlign = "left";
    ctx.fillStyle = rgba(p.ink, 0.86);
    const lbl = wrap(ctx, r.label, b.w - vw - 30 * s)[0] ?? "";
    ctx.fillText(lbl, b.x, base - barH - 16 * s);
    ctx.fillStyle = rgba(p.ink, 0.09);
    ctx.fillRect(b.x, base - barH, b.w, barH);
    ctx.fillStyle = hot ? accentOf(p) : rgba(p.ink, 0.62);
    ctx.fillRect(b.x, base - barH, Math.max(barH, (Math.abs(r.value) / max) * b.w), barH);
  });
}

function drawDonut(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, p: InfoPalette, b: Box, s: number) {
  const parts = i.series;
  const total = parts.reduce((a, x) => a + Math.max(0, x.value), 0) || 1;
  const wide = b.w > b.h * 1.25;
  const r = wide ? Math.min(b.h / 2 - 6, b.w * 0.24) : Math.min(b.w * 0.28, (b.h * 0.56) / 2);
  const cx = wide ? b.x + r + 6 : b.x + b.w / 2;
  const cy = wide ? b.y + b.h / 2 : b.y + r + 6;
  const lw = r * 0.2;
  let a = -Math.PI / 2;
  ctx.lineCap = "butt";
  ctx.lineWidth = lw;
  parts.forEach((x, n) => {
    const sweep = (Math.PI * 2 * Math.max(0, x.value)) / total;
    ctx.strokeStyle = tone(p, n);
    ctx.beginPath();
    ctx.arc(cx, cy, r - lw / 2, a + 0.015, a + sweep - 0.015);
    ctx.stroke();
    a += sweep;
  });
  const lead = parts[0];
  ctx.textAlign = "center";
  ctx.fillStyle = p.ink;
  const px = oneLine(ctx, lead.display, num(f), (r - lw) * 1.5, r * 0.62, 30);
  ctx.font = num(f)(px);
  ctx.fillText(lead.display, cx, cy + px * 0.34);
  // Legend: a square, the figure, the label; hairlines between rows.
  const lx = wide ? cx + r + 60 * s : b.x;
  const lw2 = wide ? b.x + b.w - lx : b.w;
  const rowH = wide ? Math.min(100 * s, b.h / parts.length) : Math.min(84 * s, (b.y + b.h - (cy + r + 40 * s)) / parts.length);
  const ly = wide ? b.y + (b.h - parts.length * rowH) / 2 : cy + r + 40 * s;
  parts.forEach((x, n) => {
    const y = ly + n * rowH;
    if (n) {
      ctx.fillStyle = rgba(p.ink, 0.12);
      ctx.fillRect(lx, y, lw2, 1);
    }
    ctx.fillStyle = tone(p, n);
    ctx.fillRect(lx, y + rowH / 2 - 9 * s, 18 * s, 18 * s);
    ctx.textAlign = "left";
    ctx.font = num(f, 700)(44 * s);
    ctx.fillStyle = p.ink;
    ctx.fillText(x.display, lx + 38 * s, y + rowH / 2 + 15 * s);
    const dw = ctx.measureText(x.display).width;
    ctx.font = `500 ${28 * s}px ${f.sans}`;
    ctx.fillStyle = rgba(p.ink, 0.78);
    ctx.fillText(wrap(ctx, x.label, lw2 - dw - 70 * s)[0] ?? "", lx + 38 * s + dw + 18 * s, y + rowH / 2 + 10 * s);
  });
}

function drawCompare(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, p: InfoPalette, b: Box, s: number) {
  const c = i.compare!;
  const gap = 90 * s;
  const cw = (b.w - gap) / 2;
  const mid = b.x + cw + gap / 2;
  const vmax = Math.min(116 * s, b.h * 0.2);
  // One size for both figures, so neither side shouts louder; both fit their column.
  const vpx = Math.min(oneLine(ctx, c.left.value, num(f), cw, vmax, 34), oneLine(ctx, c.right.value, num(f), cw, vmax, 34));
  ctx.font = `500 ${30 * s}px ${f.sans}`;
  const ptsH = (side: typeof c.left) => side.points.reduce((h, pt) => h + wrap(ctx, pt, cw - 34 * s).slice(0, 2).length * 40 * s + 22 * s, 0);
  const contentH = 44 * s + vpx * 0.9 + 30 * s + 40 * s + Math.max(ptsH(c.left), ptsH(c.right));
  const y0 = b.y + Math.max(0, (b.h - contentH) / 2);
  ctx.fillStyle = rgba(p.ink, 0.16);
  ctx.fillRect(mid, y0, 1.5, Math.min(b.h, contentH));
  [c.left, c.right].forEach((side, n) => {
    const x = b.x + n * (cw + gap);
    let y = y0;
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    let tpx = 25 * s;
    ctx.font = `600 ${tpx}px ${f.sans}`;
    const title = side.title.toUpperCase();
    while (tpx > 15 * s && spacedWidth(ctx, title, tpx * 0.16) > cw) {
      tpx -= 1;
      ctx.font = `600 ${tpx}px ${f.sans}`;
    }
    ctx.fillStyle = n ? accentOf(p) : rgba(p.ink, 0.7);
    spaced(ctx, title, x, y + 24 * s, tpx * 0.16);
    y += 44 * s;
    ctx.font = num(f)(vpx);
    ctx.fillStyle = n ? accentOf(p) : p.ink;
    ctx.fillText(side.value, x, y + vpx * 0.84);
    y += vpx * 0.9 + 30 * s;
    ctx.fillStyle = n ? accentOf(p) : rgba(p.ink, 0.4);
    ctx.fillRect(x, y, 60 * s, 3 * s);
    y += 40 * s;
    ctx.font = `500 ${30 * s}px ${f.sans}`;
    for (const pt of side.points) {
      const lines = wrap(ctx, pt, cw - 34 * s).slice(0, 2);
      if (y + lines.length * 40 * s > b.y + b.h) break;
      ctx.fillStyle = n ? accentOf(p) : rgba(p.ink, 0.55);
      ctx.fillText("—", x, y + 28 * s);
      ctx.fillStyle = rgba(p.ink, 0.9);
      lines.forEach((l, k) => ctx.fillText(l, x + 34 * s, y + 28 * s + k * 40 * s));
      y += lines.length * 40 * s + 22 * s;
    }
  });
  // A small "vs" on the divider, level with the titles.
  const by = y0 + 16 * s;
  ctx.fillStyle = p.bg[0];
  ctx.beginPath();
  ctx.arc(mid, by, 28 * s, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = rgba(p.ink, 0.3);
  ctx.lineWidth = 1.5;
  ctx.stroke();
  ctx.font = num(f, 700)(28 * s);
  ctx.textAlign = "center";
  ctx.fillStyle = rgba(p.ink, 0.8);
  ctx.fillText("VS", mid, by + 10 * s);
}

function drawLine(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, p: InfoPalette, b: Box, s: number) {
  const pts = i.series;
  const vals = pts.map((x) => x.value);
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  const span = hi - lo || Math.abs(hi) || 1;
  const min = lo >= 0 ? Math.max(0, lo - span * 0.35) : lo - span * 0.1;
  const max = hi + span * 0.12;
  const plot = { x: b.x + 10 * s, y: b.y + 90 * s, w: b.w - 20 * s, h: b.h - 150 * s };
  const X = (n: number) => plot.x + (pts.length === 1 ? plot.w / 2 : (n * plot.w) / (pts.length - 1));
  const Y = (v: number) => plot.y + plot.h - ((v - min) / (max - min || 1)) * plot.h;
  ctx.lineWidth = 1;
  for (let k = 0; k <= 3; k++) {
    const y = Math.round(plot.y + (plot.h * k) / 3) + 0.5;
    ctx.strokeStyle = rgba(p.ink, k === 3 ? 0.3 : 0.1);
    ctx.beginPath();
    ctx.moveTo(plot.x, y);
    ctx.lineTo(plot.x + plot.w, y);
    ctx.stroke();
  }
  const c = accentOf(p);
  const g = ctx.createLinearGradient(0, plot.y, 0, plot.y + plot.h);
  g.addColorStop(0, rgba(c, 0.22));
  g.addColorStop(1, rgba(c, 0));
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(X(0), plot.y + plot.h);
  pts.forEach((x, n) => ctx.lineTo(X(n), Y(x.value)));
  ctx.lineTo(X(pts.length - 1), plot.y + plot.h);
  ctx.closePath();
  ctx.fill();
  ctx.strokeStyle = c;
  ctx.lineWidth = 5 * s;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.beginPath();
  pts.forEach((x, n) => (n ? ctx.lineTo(X(n), Y(x.value)) : ctx.moveTo(X(n), Y(x.value))));
  ctx.stroke();
  pts.forEach((x, n) => {
    const last = n === pts.length - 1;
    ctx.fillStyle = last ? c : p.bg[0];
    ctx.strokeStyle = c;
    ctx.lineWidth = 3 * s;
    ctx.beginPath();
    ctx.arc(X(n), Y(x.value), (last ? 12 : 7) * s, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  });
  ctx.font = `500 ${24 * s}px ${f.sans}`;
  ctx.fillStyle = rgba(p.ink, 0.72);
  const every = Math.ceil(pts.length / 6);
  pts.forEach((x, n) => {
    if (n % every && n !== pts.length - 1) return;
    ctx.textAlign = n === 0 ? "left" : n === pts.length - 1 ? "right" : "center";
    ctx.fillText(x.label, X(n), plot.y + plot.h + 42 * s);
  });
  // Where it starts (quiet) and where it ends (the accent).
  const tag = (n: number, hot: boolean) => {
    const x = pts[n];
    const px = (hot ? 58 : 40) * s;
    ctx.font = num(f, hot ? 800 : 700)(px);
    const w = ctx.measureText(x.display).width;
    const tx = Math.max(b.x, Math.min(b.x + b.w - w, X(n) - w / 2));
    const ty = Math.max(b.y + px * 0.8, Y(x.value) - 28 * s);
    ctx.textAlign = "left";
    ctx.fillStyle = hot ? c : rgba(p.ink, 0.75);
    ctx.fillText(x.display, tx, ty);
  };
  tag(0, false);
  tag(pts.length - 1, true);
}

function drawSteps(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, p: InfoPalette, b: Box, s: number) {
  const n = i.steps.length;
  const rowH = Math.min(b.h / n, 220 * s);
  const y0 = b.y + (b.h - rowH * n) / 2;
  const numPx = Math.min(rowH * 0.56, 96 * s);
  ctx.font = num(f)(numPx);
  const numW = ctx.measureText("00").width + 36 * s;
  i.steps.forEach((step, k) => {
    const y = y0 + k * rowH;
    if (k) {
      ctx.fillStyle = rgba(p.ink, 0.14);
      ctx.fillRect(b.x, y, b.w, 1);
    }
    const cy = y + rowH / 2;
    ctx.font = num(f)(numPx);
    ctx.textAlign = "left";
    ctx.fillStyle = accentOf(p);
    ctx.fillText(String(k + 1).padStart(2, "0"), b.x, cy + numPx * 0.34);
    const t = fit(ctx, step, (px) => `600 ${px}px ${f.sans}`, b.w - numW, rowH * 0.8, 42 * s, 26 * s, 1.18, 2);
    ctx.font = `600 ${t.px}px ${f.sans}`;
    ctx.fillStyle = p.ink;
    const top = cy - (t.lines.length * t.lh) / 2;
    t.lines.forEach((l, j) => ctx.fillText(l, b.x + numW, top + t.px * 0.9 + j * t.lh));
  });
}

const LAYOUTS = { stat: drawStat, bars: drawBars, donut: drawDonut, compare: drawCompare, line: drawLine, steps: drawSteps };

/** Draws the infographic at posting size and sets the canvas's size to match. */
export async function drawInfographic(canvas: HTMLCanvasElement, input: InfographicInput) {
  const f = await loadFonts();
  const H = HEIGHTS[input.aspect];
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("This browser can’t draw the graphic.");
  const { spec: i, palette: p } = input;
  const wide = H < 800;
  const s = wide ? 0.6 : H < 1200 ? 0.86 : 1;
  const pad = 72 * s;
  cardBackground(ctx, p, W, H, s);

  const photo = input.photo && input.photo.naturalWidth ? input.photo : null;
  // The magazine cover needs a portrait or square card; a wide one puts the photo down the side.
  const asked = photo ? (input.photoPlace ?? "cover") : null;
  const place = asked === "cover" && wide ? "side" : asked;
  const byline = { name: input.name, sub: input.sub, tagline: input.tagline, photo: place === "circle" ? photo : null };
  const band = bandHeight(byline, s) || (place === "circle" ? 150 * s : 0);
  let right = W - pad;
  let y = pad * 1.15;
  let placed = false;
  const title = { kicker: i.kicker, headline: i.headline };
  // On a light palette over a photo the title needs the dark type.
  const dark = inkOn(p.bg[0], "#000000") === "#FFFFFF";

  if (photo && (place === "side" || (place === "hero" && wide))) {
    // The photo down the right side, edge to edge, fading into the colour; the words and chart beside it.
    const pw = W * (place === "side" ? (wide ? 0.4 : H < 1200 ? 0.4 : 0.42) : 0.38);
    cover(ctx, photo, W - pw, 0, pw, H - band, 0.5, 0.3);
    const g = ctx.createLinearGradient(W - pw, 0, W - pw + 90 * s, 0);
    g.addColorStop(0, p.bg[0]);
    g.addColorStop(1, rgba(p.bg[0], 0));
    ctx.fillStyle = g;
    ctx.fillRect(W - pw - 1, 0, 90 * s + 1, H - band);
    if (place === "side") {
      ctx.fillStyle = accentOf(p);
      ctx.fillRect(W - pw - 3 * s, pad, 3 * s, Math.max(0, H - band - pad * 2));
    }
    right = W - pw - 36 * s;
  } else if (photo && place === "cover") {
    const draw = { newsstand: drawNewsstandCover, editorial: drawEditorialCover, modern: drawModernCover, classic: drawMagazine }[input.coverStyle ?? "classic"] ?? drawMagazine;
    const style = input.coverStyle ?? "classic";
    const subject = style === "classic" ? null : await subjectOf(photo);
    const extras = { subject, masthead: (input.masthead ?? "").trim(), person: personIn(subject) };
    draw(ctx, f, i, p, photo, byline.name || byline.sub || byline.tagline ? byline : { ...byline, name: " " }, H, s, pad, band || 150 * s, extras);
    return;
  } else if (photo && place === "hero") {
    // The photo across the top, the title over its lower edge on a scrim, fading into the colour.
    const ph = H * 0.44;
    cover(ctx, photo, 0, 0, W, ph, 0.5, 0.22);
    const plan = planTitle(ctx, f, title, W - pad * 2, ph * 0.6, s, 96, 48, 3);
    const fade = ctx.createLinearGradient(0, ph * 0.35, 0, ph);
    fade.addColorStop(0, rgba(p.bg[0], 0));
    fade.addColorStop(1, p.bg[0]);
    ctx.fillStyle = fade;
    ctx.fillRect(0, ph * 0.35, W, ph * 0.65 + 1);
    if (dark) scrim(ctx, p, W, ph, plan.h + 120 * s, false, 0.55);
    drawTitle(ctx, f, p, title, plan, pad, ph - plan.h + 10 * s, W - pad * 2, s);
    y = ph + 50 * s;
    placed = true;
  }
  if (!placed) {
    const plan = planTitle(ctx, f, title, right - pad, wide ? H * 0.36 : H * 0.27, s, place === "side" ? 84 : 104, 44, place === "side" ? 4 : 3);
    drawTitle(ctx, f, p, title, plan, pad, y, right - pad, s);
    y += plan.h + 56 * s;
  }

  // Bottom up: band, small print, takeaway; the chart gets what's left.
  const note = [i.hypothetical ? HYPOTHETICAL_NOTE : "", i.source ? `Source: ${i.source}` : ""].filter(Boolean).join(" ");
  ctx.font = `400 ${20 * s}px ${f.sans}`;
  const noteLines = note ? wrap(ctx, note, right - pad).slice(0, 2) : [];
  const noteH = noteLines.length ? noteLines.length * 27 * s + 18 * s : 0;
  ctx.font = `600 ${34 * s}px ${f.sans}`;
  const take = i.takeaway ? wrap(ctx, i.takeaway, right - pad - 30 * s).slice(0, 2) : [];
  const takeH = take.length ? take.length * 44 * s + 34 * s : 0;
  const bottom = H - band - pad * 0.7;
  const chart: Box = { x: pad, y, w: right - pad, h: bottom - noteH - takeH - 30 * s - y };
  if (chart.h > 80) LAYOUTS[i.layout](ctx, f, i, p, chart, s);
  if (take.length) {
    const ty = bottom - noteH - takeH + 10 * s;
    ctx.fillStyle = accentOf(p);
    ctx.fillRect(pad, ty + 2 * s, 5 * s, take.length * 44 * s - 6 * s);
    ctx.font = `600 ${34 * s}px ${f.sans}`;
    ctx.fillStyle = p.ink;
    ctx.textAlign = "left";
    take.forEach((l, n) => ctx.fillText(l, pad + 28 * s, ty + 32 * s + n * 44 * s));
  }
  if (noteLines.length) {
    ctx.font = `400 ${20 * s}px ${f.sans}`;
    ctx.fillStyle = rgba(p.ink, 0.6);
    ctx.textAlign = "left";
    noteLines.forEach((l, n) => ctx.fillText(l, pad, bottom - noteH + 22 * s + n * 27 * s));
  }
  if (band) drawBand(ctx, f, p, byline.name || byline.sub || byline.tagline ? byline : { ...byline, name: " " }, W, H, pad, s);
}
