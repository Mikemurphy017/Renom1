"use client";

import { drawLayer, personIn, type CoverExtras, type Person } from "./shared";
import { inkOn, mix, rgba, type Fonts } from "@/lib/thumbs/kit";
import { HYPOTHETICAL_NOTE, type Infographic } from "../infographic-spec";
import type { InfoPalette } from "../infographic";
import { accentOf, cover, drawBand, spaced, spacedWidth, wrap, type Byline } from "../editorial";

/**
 * The modern sports-weekly cover: a bright, full-bleed photo with a tiny letter-spaced strap line across the very
 * top, the cover title as a giant, tight Montserrat masthead with the advisor's head in front of it, and the
 * headline set low and huge, an italic lead-in over heavy caps. The one figure rides in a round sticker, or, when
 * it is too long for one, in a short stack of cover lines. The layout is built around the person: the crop puts
 * their head over the masthead, and the words go in the free space beside them, never over the face. The photo
 * stays bright: the type carries its own shadow, with only a light local shade under the strap and the headline.
 */

const W = 1080;

type Line = { figure: string; label: string; versus?: { figure: string; label: string } };

/** The one figure the cover carries (as the classic cover picks it). */
function lineOf(i: Infographic): Line | null {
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

/** The text, without a word cut off part-way where it was trimmed to `max` characters. */
function whole(text: string, max: number) {
  const t = text.trim().replace(/\s+/g, " ");
  if (t.length <= max) return t;
  const cut = t.slice(0, max).lastIndexOf(" ");
  return `${t.slice(0, cut > max * 0.5 ? cut : max).replace(/[,;:.\-–—]+$/, "")}…`;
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

/** Words that read badly at the end of a line set apart. */
const SMALL = new Set(["a", "an", "the", "to", "of", "in", "on", "at", "for", "and", "or", "but", "by", "with", "your", "my", "is", "are", "vs"]);

/** Splits a headline into an italic lead-in and the few words set huge (the lead-in may be empty). */
function splitHeadline(text: string): { lead: string; punch: string } {
  const words = text.split(" ").filter(Boolean);
  if (words.length <= 2 || text.length <= 14) return { lead: "", punch: text };
  let best = { lead: "", punch: text, score: Infinity };
  for (let j = words.length - 1; j >= 1; j--) {
    const punch = words.slice(j);
    const chars = punch.join(" ").length;
    if (punch.length > 3 || chars < 5 || chars > 18) continue;
    const leadEnd = words[j - 1].toLowerCase().replace(/[^a-z]/g, "");
    const first = punch[0].toLowerCase().replace(/[^a-z]/g, "");
    const score = Math.abs(chars - 11) + (SMALL.has(leadEnd) ? 3 : 0) + (SMALL.has(first) ? 1 : 0);
    if (score < best.score) best = { lead: words.slice(0, j).join(" "), punch: punch.join(" "), score };
  }
  return { lead: best.lead, punch: best.punch };
}

/** The best way to set the masthead's words in one to three lines at one size: the size and the lines. */
function planMasthead(ctx: CanvasRenderingContext2D, words: string[], font: (px: number) => string, maxW: number, maxH: number, maxPx: number) {
  const cap = 0.72;
  const gap = 0.1;
  const options: string[][] = [[words.join(" ")]];
  for (let a = 1; a < words.length; a++) {
    options.push([words.slice(0, a).join(" "), words.slice(a).join(" ")]);
    for (let b = a + 1; b < words.length; b++) options.push([words.slice(0, a).join(" "), words.slice(a, b).join(" "), words.slice(b).join(" ")]);
  }
  let best = { px: 0, lines: options[0], score: -1 };
  ctx.font = font(100);
  for (const lines of options) {
    const widest = Math.max(...lines.map((l) => ctx.measureText(l).width)) / 100;
    const n = lines.length;
    const px = Math.min(maxPx, maxW / widest, maxH / (n * cap + (n - 1) * gap));
    // Fewer lines read more like a title; a third line has to earn its place.
    const score = px * (n === 1 ? 1.12 : n === 2 ? 1 : 0.78);
    if (score > best.score) best = { px, lines, score };
  }
  const n = best.lines.length;
  return { px: best.px, lines: best.lines, cap: best.px * cap, gap: best.px * gap, h: best.px * (n * cap + (n - 1) * gap) };
}

/**
 * The person with their head found even when the cutout leaves it apart from the body (a thin neck or a collar
 * can break the figure in two): any solid shape just above the figure, over its centre, is taken as the head.
 */
function withHead(p: Person, subject: HTMLCanvasElement): Person {
  try {
    const k = Math.min(1, 200 / Math.max(subject.width, subject.height));
    const w = Math.max(1, Math.round(subject.width * k));
    const h = Math.max(1, Math.round(subject.height * k));
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    const g = c.getContext("2d", { willReadFrequently: true });
    if (!g) return p;
    g.drawImage(subject, 0, 0, w, h);
    const d = g.getImageData(0, 0, w, h).data;
    const cx = p.headX * w;
    const half = Math.max(2, (p.x1 - p.x0) * w * 0.3);
    const xa = Math.max(0, Math.floor(cx - half));
    const xb = Math.min(w - 1, Math.ceil(cx + half));
    const y0 = Math.floor(p.y0 * h);
    let top = y0;
    let gap = 0;
    for (let y = y0 - 1; y >= Math.max(0, y0 - h * 0.3); y--) {
      let solid = false;
      for (let x = xa; x <= xb && !solid; x++) solid = d[(y * w + x) * 4 + 3] > 128;
      if (solid) {
        top = y;
        gap = 0;
      } else if (++gap > h * 0.04) break;
    }
    if (top >= y0 - 1) return p;
    const headTop = top / h;
    const headR = (p.y0 - headTop) / 2;
    return { ...p, y0: headTop, headY: headTop + headR, headR };
  } catch {
    return p;
  }
}

/** Where the photo goes on the card: its drawn size and offset, so that the person lands where the layout wants them. */
function placePhoto(photo: HTMLImageElement, bottom: number, person: Person | null, headTarget: number, wantX: number, hasSubject: boolean) {
  const pw = photo.naturalWidth;
  const ph = photo.naturalHeight;
  let r = Math.max(W / pw, bottom / ph);
  if (!person) {
    // No idea where the person is: centred across, and, with no cutout to put in front of the masthead, the top
    // of the photo kept so the head sits lower, under it.
    const dw = pw * r;
    const dh = ph * r;
    return { x: (W - dw) / 2, y: hasSubject ? (bottom - dh) * 0.3 : 0, w: dw, h: dh };
  }
  // A small figure in a wide room is brought closer, a little, so the head can carry the cover.
  const headD = person.headR * 2 * ph * r;
  r *= Math.min(1.35, Math.max(1, (bottom * 0.13) / Math.max(1, headD)));
  const dw = pw * r;
  const dh = ph * r;
  const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
  const x = clamp(wantX - person.headX * dw, W - dw, 0);
  // The head's top at the target; never so low that the face falls off the bottom, never cut at the top.
  const top = person.headY - person.headR;
  let y = clamp(headTarget - top * dh, bottom - dh, 0);
  const headBottom = (person.headY + person.headR) * dh + y;
  if (headBottom > bottom * 0.7) y = clamp(y - (headBottom - bottom * 0.7), bottom - dh, 0);
  return { x, y, w: dw, h: dh };
}

/** The photo filling the card under the masthead band, its top kept (where a head usually is). */
function photoBelow(photo: HTMLImageElement, top: number, bottom: number) {
  const h = bottom - top;
  const r = Math.max(W / photo.naturalWidth, h / photo.naturalHeight);
  const dw = photo.naturalWidth * r;
  const dh = photo.naturalHeight * r;
  return { x: (W - dw) / 2, y: top, w: dw, h: dh };
}

export function drawModernCover(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, pal: InfoPalette, photo: HTMLImageElement, byline: Byline, H: number, s: number, pad: number, band: number, extras: CoverExtras = { subject: null, masthead: "", person: null }): void {
  const bottom = H - band;
  const square = H < 1200;
  const accent = accentOf(pal);
  const light = inkOn(pal.bg[0], "#000000") !== "#FFFFFF";
  const deep = light ? "#0D1712" : pal.bg[0];
  const mastInk = light ? "#FFFFFF" : accent;
  // The accent as type on a photo: the paper palette's bronze is too dull there, so it takes the gold.
  const hot = light ? "#F2C94C" : accent;
  const mont = (w: number | string) => (px: number) => `${w} ${px}px ${f.mont}`;
  const tracks = "letterSpacing" in ctx;
  const track = (em: number, px: number) => {
    if (tracks) (ctx as CanvasRenderingContext2D & { letterSpacing: string }).letterSpacing = `${(em * px).toFixed(2)}px`;
  };
  const shade = (blur: number, a = 0.45) => {
    ctx.shadowColor = `rgba(0,0,0,${a})`;
    ctx.shadowBlur = blur * s;
    ctx.shadowOffsetY = 2 * s;
  };
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";

  // ── what goes where ──
  const kicker = whole(i.kicker, 40);
  const kickerFits = !!kicker && kicker.length <= 22 && kicker.split(" ").length <= 3;
  const ownTitle = extras.masthead.trim();
  const title = (ownTitle || (kickerFits ? kicker : "")).toUpperCase();
  const month = new Date().toLocaleDateString("en-US", { month: "long", year: "numeric" });
  const strap = (ownTitle || !kickerFits ? kicker : month).toUpperCase();
  const subject = extras.subject;
  const found = extras.person ?? (subject ? personIn(subject) : null);
  const person = found && subject ? withHead(found, subject) : found;

  const strapPx = 19 * s;
  const strapY = pad * 0.5 + strapPx * 0.75;
  const mastTop = strapY + 20 * s;
  const mastFont = (px: number) => {
    track(-0.045, px);
    return mont(900)(px);
  };
  const mast = title
    ? planMasthead(ctx, title.split(" ").filter(Boolean), mastFont, W - 64 * s, (square ? 230 : 290) * s * (subject ? 1 : 0.82), 300 * s)
    : null;
  track(0, 0);
  const mastBottom = mast ? mastTop + mast.h : mastTop - 6 * s;

  // ── the photo: bright and full bleed, built around the person ──
  // Which side they stand on decides where the words go: a person off to one side keeps there, and the words
  // take the other side; a person in the middle stays there, with the headline low on one side and the figure
  // on the other.
  const mid = person ? (person.x0 + person.x1) / 2 : 0.5;
  const where: "left" | "right" | "centre" = !person ? "centre" : mid < 0.42 ? "left" : mid > 0.58 ? "right" : "centre";
  const wantX = where === "left" ? W * 0.3 : where === "right" ? W * 0.7 : W / 2;
  const headTarget = mast ? mastTop + mast.h * 0.5 : mastBottom + 60 * s;
  // With no cutout to put in front of it, the masthead gets a band of its own above the photo, so it can never
  // cross a face.
  const plate = !subject && mast ? mastBottom + 22 * s : 0;
  if (plate) {
    const g = ctx.createLinearGradient(0, 0, 0, plate);
    g.addColorStop(0, mix(deep, "#000000", 0.25));
    g.addColorStop(1, deep);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, plate);
  }
  const box = plate ? photoBelow(photo, plate, bottom) : placePhoto(photo, bottom, person, headTarget, wantX, !!subject);
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, plate, W, bottom - plate);
  ctx.clip();
  cover(ctx, photo, box.x, box.y, box.w, box.h, 0.5, 0.5);
  ctx.restore();
  if (plate) {
    ctx.fillStyle = mastInk;
    ctx.fillRect(0, plate - 4 * s, W, 4 * s);
  }
  // Where the person ended up on the card.
  const at = (px: number, py: number) => ({ x: box.x + px * box.w, y: box.y + py * box.h });
  const face = person ? { ...at(person.headX, person.headY), r: person.headR * box.h * 1.25 } : null;
  const body = person ? { x0: at(person.x0, 0).x, x1: at(person.x1, 0).x } : null;
  // The words' side: away from an off-centre person; for a centred one, the headline left and the figure right.
  const textLeft = where !== "left";
  const figLeft = where === "right";

  // A light shade under the strap only, never a murky fade.
  const topLum = brightness(ctx, 0, 0, W, mastTop + 10 * s);
  const topShade = ctx.createLinearGradient(0, 0, 0, mastBottom + 30 * s);
  const ta = topLum === null ? 0.3 : Math.min(0.38, 0.12 + topLum * 0.35);
  topShade.addColorStop(0, rgba(deep, ta));
  topShade.addColorStop(1, rgba(deep, 0));
  ctx.fillStyle = topShade;
  ctx.fillRect(0, 0, W, mastBottom + 30 * s);

  // ── strap line ──
  if (strap) {
    let px = strapPx;
    ctx.font = mont(700)(px);
    const room = W - pad * 2 - 120 * s;
    while (px > 11 * s && spacedWidth(ctx, strap, px * 0.34) > room) ctx.font = mont(700)((px -= 1));
    const tw = spacedWidth(ctx, strap, px * 0.34);
    const x0 = (W - tw) / 2;
    ctx.save();
    shade(10, 0.35);
    ctx.fillStyle = "#FFFFFF";
    spaced(ctx, strap, x0, strapY, px * 0.34);
    // Hairlines either side, out to the margins.
    ctx.fillStyle = rgba("#FFFFFF", 0.7);
    const ly = strapY - px * 0.36;
    const edge = pad * 0.5 + 8 * s;
    if (x0 - 28 * s > edge + 20 * s) {
      ctx.fillRect(edge, ly, x0 - 26 * s - edge, 1.5 * s);
      ctx.fillRect(x0 + tw + 26 * s, ly, W - edge - (x0 + tw + 26 * s), 1.5 * s);
    }
    ctx.restore();
  }

  // ── masthead, behind the person ──
  if (mast) {
    ctx.save();
    ctx.font = mastFont(mast.px);
    ctx.fillStyle = mastInk;
    shade(22, 0.28);
    ctx.textAlign = "center";
    mast.lines.forEach((l, n) => ctx.fillText(l, W / 2, mastTop + mast.cap * (n + 1) + mast.gap * n));
    ctx.restore();
    track(0, 0);
  }
  if (subject) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, W, bottom);
    ctx.clip();
    drawLayer(ctx, subject, photo, box.x, box.y, box.w, box.h, 0.5, 0.5);
    ctx.restore();
  }

  // ── headline, low and huge, in the free space ──
  const line = lineOf(i);
  const note = [i.hypothetical ? HYPOTHETICAL_NOTE : "", i.source ? `Source: ${whole(i.source, 90)}` : ""].filter(Boolean).join(" ");
  const hx = textLeft ? pad : W - pad;
  // Beside an off-centre person the column stops short of them (but never narrower than about half the card).
  let headW = W * (mast ? 0.7 : 0.8) - pad;
  if (body && where !== "centre") {
    const free = textLeft ? body.x0 - 24 * s - pad : W - pad - (body.x1 + 24 * s);
    headW = Math.max(W * 0.5 - pad, Math.min(headW, free));
  }
  const notePx = 15 * s;
  ctx.font = `500 ${notePx}px ${f.sans}`;
  const noteLines = note ? wrap(ctx, note, Math.max(headW, W * 0.6)).slice(0, 3) : [];
  const noteH = noteLines.length ? 14 * s + noteLines.length * notePx * 1.35 : 0;
  const base = bottom - pad * 0.6 - noteH;

  const { lead, punch } = splitHeadline(whole(i.headline, 96) || "Your headline");
  const punchText = punch.toUpperCase();
  const punchFont = (px: number) => {
    track(-0.03, px);
    return mont(900)(px);
  };
  // The room above: under the face (or the masthead), leaving space for the figure when it shares the column.
  const faceBottom = face ? face.y + face.r : mastBottom;
  const shared = where !== "centre";
  const roomTop = Math.max(mastBottom + (square ? 150 : 250) * s, shared ? 0 : faceBottom + 20 * s);
  const budget = Math.max(160 * s, base - roomTop);
  let punchPx = (square ? 150 : 176) * s;
  let punchLines: string[] = [punchText];
  let leadPx = 0;
  let leadLines: string[] = [];
  const leadFont = (px: number) => mont("italic 900")(px);
  const lay = () => {
    ctx.font = punchFont(punchPx);
    punchLines = wrap(ctx, punchText, headW);
    const wide = punchLines.some((l) => ctx.measureText(l).width > headW);
    leadPx = Math.max(30 * s, Math.min(60 * s, punchPx * 0.4));
    track(-0.01, leadPx);
    ctx.font = leadFont(leadPx);
    leadLines = lead ? wrap(ctx, lead, headW) : [];
    track(0, 0);
    const h = punchLines.length * punchPx * 0.86 + (leadLines.length ? leadLines.length * leadPx * 1.08 + 10 * s : 0);
    return { h, ok: !wide && punchLines.length <= 2 && leadLines.length <= 3 && h <= budget };
  };
  let plan = lay();
  while (!plan.ok && punchPx > 56 * s) {
    punchPx -= 4 * s;
    plan = lay();
  }
  track(0, 0);
  const headTop = base - plan.h;

  // A light shade under the headline, so it reads on any photo while the photo stays bright.
  const lowFrom = headTop - 120 * s;
  const lowLum = brightness(ctx, 0, headTop, W, base - headTop);
  const la = lowLum === null ? 0.45 : Math.min(0.55, 0.2 + lowLum * 0.45);
  const lowShade = ctx.createLinearGradient(0, lowFrom, 0, bottom);
  lowShade.addColorStop(0, rgba(deep, 0));
  lowShade.addColorStop(0.55, rgba(deep, la * 0.75));
  lowShade.addColorStop(1, rgba(deep, la));
  ctx.fillStyle = lowShade;
  ctx.fillRect(0, lowFrom, W, bottom - lowFrom);

  ctx.save();
  ctx.textAlign = textLeft ? "left" : "right";
  let y = headTop;
  if (leadLines.length) {
    track(-0.01, leadPx);
    ctx.font = leadFont(leadPx);
    ctx.fillStyle = hot;
    shade(14, 0.5);
    leadLines.forEach((l, n) => ctx.fillText(l, hx, y + leadPx * 0.8 + n * leadPx * 1.08));
    y += leadLines.length * leadPx * 1.08 + 10 * s;
  }
  ctx.font = punchFont(punchPx);
  ctx.fillStyle = "#FFFFFF";
  shade(26, 0.5);
  punchLines.forEach((l, n) => ctx.fillText(l, hx + (textLeft ? -punchPx * 0.04 : punchPx * 0.02), y + punchPx * 0.74 + n * punchPx * 0.86));
  track(0, 0);
  if (noteLines.length) {
    ctx.font = `500 ${notePx}px ${f.sans}`;
    ctx.fillStyle = rgba("#FFFFFF", 0.86);
    shade(8, 0.6);
    const ny = base + 14 * s;
    noteLines.forEach((l, n) => ctx.fillText(l, hx, ny + notePx * 0.9 + n * notePx * 1.35));
  }
  ctx.restore();

  // ── the figure: a round sticker, or a short stack of cover lines, clear of the face ──
  if (line) {
    const side: "left" | "right" = figLeft || (where === "centre" ? !textLeft : textLeft) ? "left" : "right";
    const sx = side === "right" ? W - pad : pad;
    // The figure's column: the free side, kept off the face.
    const colW = body && where !== "centre" ? Math.max(260 * s, side === "left" ? body.x0 - 20 * s - pad : W - pad - body.x1 - 20 * s) : W;
    const zoneTop = mastBottom + (square ? 26 : 48) * s;
    const zoneBottom = headTop - (square ? 18 : 30) * s;
    const fig = line.figure.trim();
    const clearOfFace = (cx: number, cy: number, rad: number) => !face || Math.hypot(cx - face.x, cy - face.y) > rad + face.r + 12 * s;
    if (!line.versus && fig.length <= 6) {
      // The sticker.
      const rad = Math.min((square ? 104 : 124) * s, Math.max(70 * s, (zoneBottom - zoneTop) / 2), Math.max(80 * s, colW / 2));
      const cx = side === "right" ? W - pad * 0.7 - rad : pad * 0.7 + rad;
      let cy = Math.min(zoneTop + rad + (square ? 0 : 40 * s), zoneBottom - rad);
      // Slide down, under the face, if it would cover it.
      while (!clearOfFace(cx, cy, rad) && cy + rad < zoneBottom) cy += 8 * s;
      const ink = inkOn(hot, "#101010");
      ctx.save();
      ctx.shadowColor = "rgba(0,0,0,0.3)";
      ctx.shadowBlur = 30 * s;
      ctx.shadowOffsetY = 8 * s;
      ctx.beginPath();
      ctx.arc(cx, cy, rad, 0, Math.PI * 2);
      ctx.fillStyle = hot;
      ctx.fill();
      ctx.restore();
      ctx.beginPath();
      ctx.arc(cx, cy, rad - 9 * s, 0, Math.PI * 2);
      ctx.strokeStyle = rgba(ink, 0.35);
      ctx.lineWidth = 1.5 * s;
      ctx.stroke();
      // The label first, to know how much room the figure has.
      const label = line.label.trim().toUpperCase();
      let lpx = 14 * s;
      let labLines: string[] = [];
      const chord = (dy: number) => 2 * Math.sqrt(Math.max(0, (rad - 22 * s) ** 2 - dy * dy));
      for (; lpx >= 10 * s; lpx -= 1) {
        ctx.font = mont(800)(lpx);
        labLines = wrap(ctx, label, chord(rad * 0.42));
        if (labLines.length <= 3) break;
      }
      if (labLines.length > 3) {
        labLines = labLines.slice(0, 3);
        labLines[2] = `${labLines[2].replace(/[,;:.\-–—]+$/, "")}…`;
      }
      const lh = lpx * 1.22;
      let fpx = rad * 0.82;
      track(-0.04, fpx);
      ctx.font = mont(900)(fpx);
      while (ctx.measureText(fig).width > rad * 1.5 && fpx > 30 * s) {
        fpx -= 2;
        track(-0.04, fpx);
        ctx.font = mont(900)(fpx);
      }
      const blockH = fpx * 0.72 + 14 * s + labLines.length * lh;
      const fy = cy - blockH / 2 + fpx * 0.72;
      ctx.textAlign = "center";
      ctx.fillStyle = ink;
      ctx.fillText(fig, cx, fy);
      track(0, 0);
      ctx.font = mont(800)(lpx);
      labLines.forEach((l, n) => ctx.fillText(l, cx, fy + 14 * s + lpx * 0.8 + n * lh));
      // A short rule between figure and label.
      ctx.fillStyle = rgba(ink, 0.5);
      ctx.fillRect(cx - 16 * s, fy + 6 * s, 32 * s, 1.5 * s);
      ctx.textAlign = "left";
    } else {
      // The stack of cover lines in the corner, small caps over heavy figures.
      const stackW = Math.min((square ? 300 : 330) * s, colW);
      const rows: { label: string; fig: string; colour: string }[] = [{ label: line.label, fig, colour: "#FFFFFF" }];
      if (line.versus) rows.push({ label: line.versus.label, fig: line.versus.figure.trim(), colour: hot });
      const lpx = 14 * s;
      let fpx = (square ? 54 : 64) * s;
      type Row = { label: string[]; fig: string[]; colour: string };
      let laid: Row[] = [];
      const vsGap = line.versus ? 46 * s : 0;
      let total = 0;
      for (; fpx >= 30 * s; fpx -= 2) {
        laid = rows.map((row) => {
          ctx.font = mont(800)(lpx);
          const lab = wrap(ctx, row.label.toUpperCase(), stackW).slice(0, 2);
          track(-0.03, fpx);
          ctx.font = mont(900)(fpx);
          const fl = wrap(ctx, row.fig.toUpperCase(), stackW);
          track(0, 0);
          return { label: lab, fig: fl, colour: row.colour };
        });
        total = laid.reduce((a, row) => a + row.label.length * lpx * 1.35 + 6 * s + row.fig.length * fpx * 0.92, 0) + vsGap;
        if (laid.every((row) => row.fig.length <= 2) && total <= zoneBottom - zoneTop) break;
      }
      let ty = zoneTop + Math.max(0, Math.min(square ? 0 : 30 * s, zoneBottom - zoneTop - total));
      // Off the face: below it when the stack would reach across it.
      if (face) {
        const near = side === "right" ? W - pad - stackW < face.x + face.r : pad + stackW > face.x - face.r;
        if (near && ty < face.y + face.r) ty = Math.min(face.y + face.r + 20 * s, Math.max(ty, zoneBottom - total));
      }
      const startY = ty;
      ctx.save();
      ctx.textAlign = side;
      laid.forEach((row, n) => {
        if (n > 0) {
          // "VS" beside a thin rule.
          const my = ty + vsGap / 2;
          ctx.font = mont(900)(15 * s);
          ctx.fillStyle = hot;
          shade(8, 0.5);
          ctx.fillText("VS", sx, my + 5 * s);
          ctx.shadowColor = "transparent";
          ctx.fillStyle = rgba("#FFFFFF", 0.75);
          const rw = 70 * s;
          const rx = side === "right" ? sx - 34 * s - rw : sx + 34 * s;
          ctx.fillRect(rx, my - s, rw, 1.5 * s);
          ty += vsGap;
        }
        ctx.font = mont(800)(lpx);
        ctx.fillStyle = rgba("#FFFFFF", 0.92);
        shade(10, 0.55);
        row.label.forEach((l) => {
          const tw = spacedWidth(ctx, l, lpx * 0.12);
          ctx.textAlign = "left";
          spaced(ctx, l, side === "right" ? sx - tw : sx, ty + lpx * 0.9, lpx * 0.12);
          ctx.textAlign = side;
          ty += lpx * 1.35;
        });
        ty += 6 * s;
        track(-0.03, fpx);
        ctx.font = mont(900)(fpx);
        ctx.fillStyle = row.colour;
        shade(18, 0.5);
        row.fig.forEach((l) => {
          ctx.fillText(l, sx, ty + fpx * 0.74);
          ty += fpx * 0.92;
        });
        track(0, 0);
      });
      ctx.restore();
      // A short accent rule over the stack, a crisp start to it.
      ctx.fillStyle = hot;
      const rw = 54 * s;
      ctx.fillRect(side === "right" ? sx - rw : sx, startY - 16 * s, rw, 5 * s);
    }
  }
  track(0, 0);

  drawBand(ctx, f, pal, byline, W, H, pad, s);
}
