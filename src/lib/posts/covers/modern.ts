"use client";

import { inkOn, mix, rgba, type Fonts } from "@/lib/thumbs/kit";
import { HYPOTHETICAL_NOTE, type Infographic } from "../infographic-spec";
import type { InfoPalette } from "../infographic";
import { accentOf, cover, drawBand, fit, rr, spaced, spacedWidth, wrap, type Byline } from "../editorial";

/**
 * The modern minimal cover (Businessweek, Monocle, Fast Company): the photo bright and clean, a colour tab
 * for the kicker and a confident sans headline across the top on a light touch of fade, and the one figure
 * that matters on a crisp frosted card over the lower part of the photo, all on one margin. Any
 * illustration note or source sits inside the card, so it reads on any photo.
 */

const W = 1080;

type Line = { figure: string; label: string; versus?: { figure: string; label: string } };

/** The one figure the cover carries (as the classic cover picks it). */
function lineOf(i: Infographic): Line | null {
  const top = (list: Infographic["series"]) => list.reduce((a, b) => (b.value > a.value ? b : a), list[0]);
  if (i.layout === "stat" && i.stat) return { figure: i.stat.value, label: whole(i.stat.label, 90) };
  if (i.layout === "compare" && i.compare) return { figure: i.compare.left.value, label: i.compare.left.title, versus: { figure: i.compare.right.value, label: i.compare.right.title } };
  if ((i.layout === "bars" || i.layout === "donut") && i.series.length) {
    const t = top(i.series);
    return { figure: t.display, label: t.label };
  }
  if (i.layout === "line" && i.series.length) {
    const last = i.series[i.series.length - 1];
    return { figure: last.display, label: whole(i.takeaway, 110) || last.label };
  }
  if (i.layout === "steps" && i.steps.length) return { figure: String(i.steps.length).padStart(2, "0"), label: whole(i.takeaway, 110) || "steps to take" };
  return null;
}

/** The text, without a word cut off part-way where it was trimmed to `max` characters. */
function whole(text: string, max: number) {
  const t = text.trim();
  if (t.length < max - 1) return t;
  const cut = t.lastIndexOf(" ");
  return cut > max * 0.5 ? `${t.slice(0, cut).replace(/[,;:.\-–—]+$/, "")}…` : t;
}

/** The same number of lines as `lines`, but evened out, so a short last word isn't left on its own (in the current font). */
function balance(ctx: CanvasRenderingContext2D, text: string, lines: string[], s: number) {
  if (lines.length < 2 || lines[lines.length - 1].endsWith("…")) return lines;
  let w = Math.max(...lines.map((l) => ctx.measureText(l).width));
  while (w > 160 * s && wrap(ctx, text, w - 6 * s).length === lines.length) w -= 6 * s;
  return wrap(ctx, text, w);
}

/** How bright the photo is under a box, 0–1, or null when the pixels can't be read. */
function brightness(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number) {
  try {
    const d = ctx.getImageData(Math.round(x), Math.round(y), Math.max(1, Math.round(w)), Math.max(1, Math.round(h))).data;
    let sum = 0;
    let n = 0;
    for (let k = 0; k < d.length; k += 4 * 23) {
      sum += (0.2126 * d[k] + 0.7152 * d[k + 1] + 0.0722 * d[k + 2]) / 255;
      n++;
    }
    return n ? sum / n : null;
  } catch {
    return null;
  }
}

/** A small arrow pointing up and right. */
function arrow(ctx: CanvasRenderingContext2D, x: number, y: number, size: number, colour: string, width: number) {
  ctx.save();
  ctx.strokeStyle = colour;
  ctx.lineWidth = width;
  ctx.lineCap = "square";
  ctx.beginPath();
  ctx.moveTo(x, y + size);
  ctx.lineTo(x + size, y);
  ctx.moveTo(x + size * 0.3, y);
  ctx.lineTo(x + size, y);
  ctx.lineTo(x + size, y + size * 0.7);
  ctx.stroke();
  ctx.restore();
}

export function drawModernCover(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, pal: InfoPalette, photo: HTMLImageElement, byline: Byline, H: number, s: number, pad: number, band: number): void {
  const bottom = H - band;
  const light = inkOn(pal.bg[0], "#000000") !== "#FFFFFF";
  const accent = accentOf(pal);
  // The deep tone the type sits on: the palette's own, or the forest one for a light palette.
  const deep = light ? "#0D1712" : pal.bg[0];
  const mont = (w: number) => (px: number) => `${w} ${px}px ${f.mont}`;

  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  cover(ctx, photo, 0, 0, W, bottom, 0.5, 0.3);

  // ── the top: accent bar, kicker tab, headline ──
  const barH = 8 * s;
  const kicker = whole(i.kicker, 32).toUpperCase();
  const tabY = barH + pad * 0.72;
  const tabH = kicker ? 52 * s : 0;
  const headY = tabY + tabH + (kicker ? 28 * s : 0);
  // The headline keeps to the top of the photo, above where a face usually is.
  const headMax = Math.max(90 * s, bottom * (H > 1200 ? 0.3 : 0.29) - headY);
  const headline = whole(i.headline, 90) || "Your headline";
  // A touch of negative tracking where the browser has it; a hair narrower where it doesn't, so nothing spills.
  const tracks = "letterSpacing" in ctx;
  const track = (px: number) => {
    if (tracks) (ctx as CanvasRenderingContext2D & { letterSpacing: string }).letterSpacing = `${(-0.018 * px).toFixed(2)}px`;
  };
  const headFont = (px: number) => {
    track(px);
    return mont(800)(px);
  };
  const head = fit(ctx, headline, headFont, (W - pad * 2) * (tracks ? 1 : 0.96), headMax, 112 * s, 50 * s, 1.02, 3);
  // Even the lines out, so a short last word isn't left on its own.
  ctx.font = headFont(head.px);
  head.lines = balance(ctx, headline, head.lines, s);
  track(0);
  const headEnd = headY + head.lines.length * head.lh;

  // Light photo behind the headline: dark type and a pale wash. Otherwise white type on a soft dark fade.
  const lum = brightness(ctx, pad, headY, W - pad * 2, headEnd - headY);
  const darkType = lum !== null && lum > 0.6;
  const fadeTo = headEnd + 150 * s;
  const g = ctx.createLinearGradient(0, 0, 0, fadeTo);
  if (darkType) {
    g.addColorStop(0, "rgba(255,255,255,0.55)");
    g.addColorStop(0.6, "rgba(255,255,255,0.3)");
    g.addColorStop(1, "rgba(255,255,255,0)");
  } else {
    const a = lum === null ? 0.74 : Math.min(0.78, 0.42 + lum * 0.6);
    g.addColorStop(0, rgba(deep, a));
    g.addColorStop(0.62, rgba(deep, a * 0.62));
    g.addColorStop(1, rgba(deep, 0));
  }
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, W, fadeTo);

  ctx.fillStyle = accent;
  ctx.fillRect(0, 0, W, barH);

  if (kicker) {
    let px = 23 * s;
    ctx.font = mont(800)(px);
    const room = W - pad * 2 - 36 * s;
    while (px > 14 * s && spacedWidth(ctx, kicker, px * 0.16) > room) ctx.font = mont(800)((px -= 1));
    const tw = spacedWidth(ctx, kicker, px * 0.16) + 40 * s;
    ctx.fillStyle = accent;
    rr(ctx, pad, tabY, tw, tabH, 5 * s);
    ctx.fill();
    ctx.fillStyle = inkOn(accent, "#101010");
    spaced(ctx, kicker, pad + 20 * s, tabY + tabH / 2 + px * 0.36, px * 0.16);
  }

  ctx.font = headFont(head.px);
  ctx.fillStyle = darkType ? "#101010" : "#FFFFFF";
  ctx.save();
  if (!darkType) {
    ctx.shadowColor = "rgba(0,0,0,0.35)";
    ctx.shadowBlur = 24 * s;
    ctx.shadowOffsetY = 2 * s;
  }
  head.lines.forEach((l, n) => ctx.fillText(l, pad - head.px * 0.04, headY + head.px * 0.8 + n * head.lh));
  ctx.restore();
  track(0);

  // ── the card ──
  const line = lineOf(i);
  const note = [i.hypothetical ? HYPOTHETICAL_NOTE : "", i.source ? `Source: ${i.source}` : ""].filter(Boolean).join(" ");
  const cardX = pad;
  const cardW = W - pad * 2;
  const cp = 40 * s;
  const innerX = cardX + cp + 8 * s;
  const innerW = cardW - cp * 2 - 8 * s;
  const cardBg = light ? pal.bg[0] : mix(pal.bg[0], "#000000", 0.15);
  const ink = light ? pal.ink : "#FFFFFF";
  const muted = rgba(ink, 0.62);
  const figColour = light ? pal.ink : accent;

  ctx.font = `400 ${18 * s}px ${f.sans}`;
  const noteLines = note ? wrap(ctx, note, innerW).slice(0, 2) : [];
  const noteH = noteLines.length ? 22 * s + noteLines.length * 24 * s : 0;

  // Plan the content first so the card can be sized to it.
  type Draw = (top: number) => void;
  let bodyH = 0;
  let body: Draw = () => {};
  if (line?.versus) {
    const gap = 88 * s;
    const cellW = (innerW - gap) / 2;
    const cells = [
      { fig: line.figure, label: line.label, colour: ink },
      { fig: line.versus.figure, label: line.versus.label, colour: figColour },
    ];
    // Both figures at one size, the larger that lets each fit its cell in at most two lines.
    let figPx = 88 * s;
    const lay = () => {
      ctx.font = mont(900)(figPx);
      return cells.map((c) => wrap(ctx, c.fig, cellW));
    };
    // The largest size at which every figure takes at most `n` lines.
    const largest = (n: number) => {
      for (figPx = 88 * s; figPx > 40 * s; figPx -= 2) {
        const ls = lay();
        if (ls.every((x) => x.length <= n && x.every((l) => ctx.measureText(l).width <= cellW))) break;
      }
      return figPx;
    };
    const one = largest(1);
    const two = largest(2);
    // One line unless two lines let the figures be much bigger.
    figPx = one >= two * 0.9 ? one : two;
    const figs = lay();
    const labPx = 19 * s;
    ctx.font = mont(800)(labPx);
    const labels = cells.map((c) => {
      let px = labPx;
      const t = c.label.toUpperCase();
      ctx.font = mont(800)(px);
      while (px > 13 * s && spacedWidth(ctx, t, px * 0.14) > cellW) ctx.font = mont(800)((px -= 1));
      return { t, px };
    });
    const figH = Math.max(...figs.map((x) => x.length)) * figPx * 1.0;
    bodyH = 30 * s + 22 * s + figH;
    body = (top) => {
      cells.forEach((c, n) => {
        const x = innerX + n * (cellW + gap);
        const lab = labels[n];
        ctx.font = mont(800)(lab.px);
        ctx.fillStyle = muted;
        spaced(ctx, lab.t, x, top + 22 * s, lab.px * 0.14);
        ctx.font = mont(900)(figPx);
        ctx.fillStyle = c.colour;
        figs[n].slice(0, 2).forEach((l, k) => ctx.fillText(l, x, top + 52 * s + figPx * 0.76 + k * figPx));
      });
      // The divider with a small "vs" chip on it.
      const mx = innerX + cellW + gap / 2;
      ctx.fillStyle = rgba(ink, 0.22);
      ctx.fillRect(mx - s, top, 2 * s, bodyH);
      const r = 19 * s;
      const cy = top + bodyH / 2;
      ctx.beginPath();
      ctx.arc(mx, cy, r, 0, Math.PI * 2);
      ctx.fillStyle = accent;
      ctx.fill();
      ctx.font = mont(900)(14 * s);
      ctx.fillStyle = inkOn(accent, "#101010");
      ctx.textAlign = "center";
      ctx.fillText("VS", mx, cy + 5 * s);
      ctx.textAlign = "left";
    };
  } else if (line) {
    // The figure as large as it can be beside its label, or above it when it is too wide to share the row.
    let figPx = 150 * s;
    ctx.font = mont(900)(figPx);
    const side = innerW * 0.5;
    while (ctx.measureText(line.figure).width > side && figPx > 96 * s) ctx.font = mont(900)((figPx -= 4));
    let figW = ctx.measureText(line.figure).width;
    const besides = figW <= side;
    if (!besides) {
      figPx = 150 * s;
      ctx.font = mont(900)(figPx);
      while (ctx.measureText(line.figure).width > innerW - 50 * s && figPx > 48 * s) ctx.font = mont(900)((figPx -= 4));
      figW = ctx.measureText(line.figure).width;
    }
    const figH = figPx * 0.74;
    const rule = 44 * s;
    const labX = besides ? innerX + figW + rule : innerX;
    // Room on the right for the arrow.
    const labW = besides ? innerX + innerW - labX - 40 * s : innerW - 50 * s;
    const lab = fit(ctx, line.label, (px) => `600 ${px}px ${f.sans}`, labW, besides ? Math.max(figH, 128 * s) : 130 * s, 38 * s, 22 * s, 1.2, 3);
    ctx.font = `600 ${lab.px}px ${f.sans}`;
    lab.lines = balance(ctx, line.label, lab.lines, s);
    const labH = lab.lines.length * lab.lh;
    bodyH = besides ? Math.max(figH, labH) : figH + 26 * s + labH;
    body = (top) => {
      ctx.font = mont(900)(figPx);
      ctx.fillStyle = figColour;
      const fy = besides ? top + (bodyH - figH) / 2 : top;
      ctx.fillText(line.figure, innerX - figPx * 0.03, fy + figH);
      if (besides) {
        ctx.fillStyle = rgba(ink, 0.22);
        ctx.fillRect(innerX + figW + rule / 2 - s, top + 4 * s, 2 * s, bodyH - 8 * s);
      }
      ctx.font = `600 ${lab.px}px ${f.sans}`;
      ctx.fillStyle = ink;
      const ly = besides ? top + (bodyH - labH) / 2 : top + figH + 26 * s;
      lab.lines.forEach((l, n) => ctx.fillText(l, labX, ly + lab.px * 0.92 + n * lab.lh));
    };
  }

  if (line || noteLines.length) {
    const cardH = cp * 2 + bodyH + (line ? noteH : noteH - 22 * s) - (noteH ? 8 * s : 0);
    const cardY = bottom - pad * 0.7 - cardH;
    const r = 26 * s;
    // A soft shadow lifts it off the photo.
    ctx.save();
    ctx.shadowColor = "rgba(0,0,0,0.28)";
    ctx.shadowBlur = 50 * s;
    ctx.shadowOffsetY = 14 * s;
    rr(ctx, cardX, cardY, cardW, cardH, r);
    ctx.fillStyle = rgba(cardBg, 0.9);
    ctx.fill();
    ctx.restore();
    // Frosted: the photo blurred behind a deep tint (where the browser can blur; the tint alone reads anyway).
    ctx.save();
    rr(ctx, cardX, cardY, cardW, cardH, r);
    ctx.clip();
    try {
      ctx.filter = `blur(${Math.round(30 * s)}px)`;
      cover(ctx, photo, 0, 0, W, bottom, 0.5, 0.3);
    } finally {
      ctx.filter = "none";
    }
    ctx.fillStyle = rgba(cardBg, light ? 0.9 : 0.84);
    ctx.fillRect(cardX, cardY, cardW, cardH);
    ctx.fillStyle = accent;
    ctx.fillRect(cardX, cardY, 8 * s, cardH);
    ctx.restore();
    ctx.save();
    rr(ctx, cardX + 0.5, cardY + 0.5, cardW - 1, cardH - 1, r);
    ctx.strokeStyle = rgba(ink, light ? 0.1 : 0.14);
    ctx.lineWidth = 1.5 * s;
    ctx.stroke();
    ctx.restore();

    if (line) {
      if (!line.versus) arrow(ctx, cardX + cardW - cp - 22 * s, cardY + cp - 2 * s, 22 * s, accent, 3.5 * s);
      body(cardY + cp);
    }
    if (noteLines.length) {
      const ny = cardY + cp + bodyH + (line ? 22 * s : 0);
      if (line) {
        ctx.fillStyle = rgba(ink, 0.14);
        ctx.fillRect(innerX, ny - 2 * s, innerW, 1.5 * s);
      }
      ctx.font = `400 ${18 * s}px ${f.sans}`;
      ctx.fillStyle = muted;
      noteLines.forEach((l, n) => ctx.fillText(l, innerX, ny + 22 * s + n * 24 * s));
    }
  }

  drawBand(ctx, f, pal, byline, W, H, pad, s);
}
