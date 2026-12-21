"use client";

import { drawLayer, personIn, type CoverExtras } from "./shared";
import { inkOn, mix, release, rgba, type Fonts } from "@/lib/thumbs/kit";
import { HYPOTHETICAL_NOTE, type Infographic } from "../infographic-spec";
import { accentOf, drawBand, spaced, spacedWidth, wrap, type Byline, type EditorialPalette } from "../editorial";

/**
 * The newsstand cover ("Bold"), in the manner of a sports weekly: a thin dark frame, a tiny spaced strap line
 * across the very top (the kicker), the cover title set as a giant condensed masthead with the advisor's head in
 * front of it, the photo bright and full bleed, the headline stacked huge and condensed low on the cover (or one
 * word in a thin outlined box), and the key figure in a round sticker or as a few short stacked cover lines.
 * The photo is placed around the person: their head comes up into the masthead, and when they stand to one side
 * the words stack in the free column on the other side, clear of the face. Legibility comes from shadows,
 * keylines and a little local shading, never a murky fade. The band stays.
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
    return { figure: last.display, label: last.label ? `by ${last.label}` : i.takeaway };
  }
  if (i.layout === "steps" && i.steps.length) return { figure: String(i.steps.length), label: "steps to take" };
  return null;
}

const anton = (f: Fonts) => (px: number) => `${px}px ${f.anton}`;
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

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

/** Width of a string in Anton at 100px (memoised), and Anton's cap height as a fraction of its size. */
function widther(ctx: CanvasRenderingContext2D, f: Fonts) {
  const widths = new Map<string, number>();
  ctx.font = anton(f)(100);
  const cap = (ctx.measureText("H").actualBoundingBoxAscent || 86) / 100;
  return {
    cap,
    w100: (t: string) => {
      if (!widths.has(t)) {
        ctx.font = anton(f)(100);
        widths.set(t, ctx.measureText(t).width);
      }
      return widths.get(t)!;
    },
  };
}

/**
 * The stacked headline: each line sized to fill the column, capped, and never larger than the line
 * above it, so it steps down. Of every way to break it into one to five lines, keeps the one that
 * fills the box with the most type, with a nudge toward larger smallest lines.
 */
function stackHeadline(ctx: CanvasRenderingContext2D, f: Fonts, words: string[], maxW: number, maxH: number, maxPx: number, minPx: number, gap: number) {
  const { cap, w100 } = widther(ctx, f);
  let pick: { texts: string[]; px: number[] } | null = null;
  let best = -Infinity;
  for (let n = 1; n <= Math.min(5, words.length); n++)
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

/**
 * The masthead: one line, or two of the same size with the shorter one letter-spaced out to the same width,
 * whichever sets the type biggest inside the box.
 */
function planMasthead(ctx: CanvasRenderingContext2D, f: Fonts, text: string, maxW: number, maxH: number, gap: number) {
  const words = text.split(/\s+/).filter(Boolean);
  const { cap, w100 } = widther(ctx, f);
  let best: { texts: string[]; px: number; score: number } | null = null;
  for (let n = 1; n <= Math.min(2, words.length); n++)
    for (const cuts of splits(words.length, n)) {
      const edges = [0, ...cuts, words.length];
      const texts = edges.slice(0, -1).map((e, k) => words.slice(e, edges[k + 1]).join(" "));
      let px = Math.min(...texts.map((t) => (maxW / w100(t)) * 100));
      px = Math.min(px, (maxH - gap * (n - 1)) / (n * cap));
      // Two lines of very different lengths make a lopsided wordmark.
      const ratio = Math.max(...texts.map(w100)) / Math.min(...texts.map(w100));
      const score = px * (ratio > 2.2 ? 0.6 : 1);
      if (!best || score > best.score) best = { texts, px, score };
    }
  const px = Math.floor(best!.px);
  ctx.font = anton(f)(px);
  const widest = Math.max(...best!.texts.map((t) => ctx.measureText(t).width));
  const lines = best!.texts.map((t) => {
    const w = ctx.measureText(t).width;
    const chars = Math.max(1, [...t].length - 1);
    // Justify the shorter line by spacing it out, within reason.
    const track = best!.texts.length > 1 ? Math.min((widest - w) / chars, px * 0.14) : 0;
    return { text: t, track, w: w + track * chars };
  });
  const asc = px * cap;
  return { lines, px, asc, h: asc * lines.length + gap * (lines.length - 1) };
}

/** Runs `draw` with a soft dark shadow under it. */
function shadowed(ctx: CanvasRenderingContext2D, blur: number, alpha: number, dy: number, draw: () => void) {
  ctx.save();
  ctx.shadowColor = `rgba(0,0,0,${alpha})`;
  ctx.shadowBlur = blur;
  ctx.shadowOffsetY = dy;
  draw();
  ctx.restore();
}

/** Breaks `text` into at most `max` lines that fit `w`, shortening the last one at a word if it runs over. */
function clampLines(ctx: CanvasRenderingContext2D, text: string, w: number, max: number) {
  const lines = wrap(ctx, text, w);
  if (lines.length <= max) return lines;
  const out = lines.slice(0, max);
  let last = out[max - 1];
  while (last.includes(" ") && ctx.measureText(`${last}…`).width > w) last = last.slice(0, last.lastIndexOf(" "));
  out[max - 1] = `${last.replace(/[,;:.-]$/, "")}…`;
  return out;
}

/** Words that can lead a headline in italic serif, above the caps. */
const LEAD = new Set(["WHY", "WHAT", "WHERE", "HOW", "WHEN", "WHO", "THE", "YOUR", "IS", "ARE", "CAN", "SHOULD", "DO", "DOES"]);
const letters = (w: string) => w.replace(/[^A-Z0-9]/g, "").length;

export function drawNewsstandCover(ctx: CanvasRenderingContext2D, f: Fonts, i: Infographic, pal: EditorialPalette, photo: HTMLImageElement, byline: Byline, H: number, s: number, pad: number, band: number, extras: CoverExtras = { subject: null, masthead: "", person: null }): void {
  const light = inkOn(pal.bg[0], "#000000") !== "#FFFFFF";
  const accent = accentOf(pal);
  // On the paper palette the masthead goes cream, like a white wordmark on a bright photo.
  const mastFill = light ? pal.bg[0] : accent;
  const pop = light ? pal.bg[0] : accent;
  const frameCol = mix(pal.bg[1], "#000000", 0.35);
  const bottom = H - band;
  const sq = H < 1200;
  const frame = 12 * s;

  ctx.save();
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";

  // ── the words up top: the strap (kicker) and the masthead (the cover title, or the kicker if there's none) ──
  const kicker = (i.kicker || "").trim().toUpperCase();
  const own = (extras.masthead || "").trim().toUpperCase();
  const mastText = own || kicker;
  const strap = own ? kicker : "";
  const strapBase = frame + (sq ? 40 : 46) * s;
  const mastTop = strap ? strapBase + (sq ? 26 : 30) * s : frame + (sq ? 30 : 36) * s;
  const mastGap = (sq ? 12 : 16) * s;
  const mast = mastText ? planMasthead(ctx, f, mastText, W - 2 * (frame + 26 * s), (sq ? 236 : 300) * s, mastGap) : null;
  const mastBottom = mast ? mastTop + mast.h : strap ? strapBase + 10 * s : frame;

  // ── the photo, placed around the person: head up into the masthead, slid to their side of the card ──
  const pw = photo.naturalWidth;
  const ph = photo.naturalHeight;
  const r0 = Math.max(W / pw, bottom / ph);
  const person = extras.person ?? (extras.subject ? personIn(extras.subject) : null);
  let r = r0;
  let dx = (W - pw * r) / 2;
  let dy = 0; // With no one found, keep the top of the frame so a head sits as low as it can, under the masthead.
  let side: "left" | "right" | "centre" = "centre";
  if (person) {
    const target = mast ? mastTop + mast.h * (mast.lines.length > 1 ? 0.55 : 0.5) : mastBottom + 40 * s;
    // Zoom in a little if the head sits too low in the frame to reach the masthead.
    r = clamp((bottom - target) / (ph * Math.max(0.05, 1 - person.y0)), r0, r0 * 1.3);
    dy = clamp(target - person.y0 * ph * r, bottom - ph * r, 0);
    const sideOf = (x: number) => (x > 0.58 ? "right" : x < 0.42 ? "left" : "centre");
    const want = sideOf(person.headX);
    dx = clamp((want === "right" ? W * 0.7 : want === "left" ? W * 0.3 : W / 2) - person.headX * pw * r, W - pw * r, 0);
    side = sideOf((dx + person.headX * pw * r) / W);
  }
  const pr = { x: dx, y: dy, w: pw * r, h: ph * r };
  // The person on the card: their box, and their head's centre and radius.
  const who = person
    ? {
        x0: pr.x + person.x0 * pr.w,
        x1: pr.x + person.x1 * pr.w,
        hx: pr.x + person.headX * pr.w,
        hy: pr.y + person.headY * pr.h,
        hr: Math.max(person.headR * pr.h, 30 * s),
      }
    : null;

  ctx.save();
  ctx.beginPath();
  ctx.rect(0, 0, W, bottom);
  ctx.clip();
  ctx.drawImage(photo, pr.x, pr.y, pr.w, pr.h);
  ctx.restore();

  // A breath of shade behind the strap, so small type reads on a bright sky.
  if (strap) {
    const g = ctx.createLinearGradient(0, 0, 0, strapBase + 40 * s);
    g.addColorStop(0, "rgba(0,0,0,0.32)");
    g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, strapBase + 40 * s);
    let px = 21 * s;
    ctx.font = `700 ${px}px ${f.sans}`;
    while (px > 13 * s && spacedWidth(ctx, strap, px * 0.34) > W - pad * 2) ctx.font = `700 ${(px -= 1)}px ${f.sans}`;
    const sw = spacedWidth(ctx, strap, px * 0.34);
    shadowed(ctx, 8 * s, 0.5, 1 * s, () => {
      ctx.fillStyle = "#FFFFFF";
      spaced(ctx, strap, (W - sw) / 2, strapBase, px * 0.34);
    });
  }

  if (mast) {
    // Drawn off to the side so, with no cutout to put in front, the middle can be knocked back where a head would be.
    const mh = Math.ceil(mastBottom + 40 * s);
    const c = document.createElement("canvas");
    c.width = W;
    c.height = mh;
    const m = c.getContext("2d");
    if (m) {
      m.textBaseline = "alphabetic";
      m.font = anton(f)(mast.px);
      let y = mastTop;
      const key = light ? mix(pal.bg[1], "#000000", 0.2) : "#FFFFFF";
      for (const l of mast.lines) {
        y += mast.asc;
        const x = (W - l.w) / 2;
        // A keyline round the letters and a soft drop shadow, the way a cover wordmark sits on a photo.
        m.save();
        m.shadowColor = "rgba(0,0,0,0.38)";
        m.shadowBlur = 18 * s;
        m.shadowOffsetY = 5 * s;
        m.lineJoin = "round";
        m.lineWidth = 7 * s;
        m.strokeStyle = key;
        let cx = x;
        if (l.track)
          for (const ch of l.text) {
            m.strokeText(ch, cx, y);
            cx += m.measureText(ch).width + l.track;
          }
        else m.strokeText(l.text, x, y);
        m.restore();
        m.fillStyle = mastFill;
        if (l.track) spaced(m, l.text, x, y, l.track);
        else m.fillText(l.text, x, y);
        y += mastGap;
      }
      if (!extras.subject) {
        // Fade the middle of the masthead so it can't sit hard across a face.
        const g = m.createLinearGradient(0, 0, W, 0);
        g.addColorStop(0.2, "rgba(0,0,0,0)");
        g.addColorStop(0.36, "rgba(0,0,0,0.6)");
        g.addColorStop(0.64, "rgba(0,0,0,0.6)");
        g.addColorStop(0.8, "rgba(0,0,0,0)");
        m.globalCompositeOperation = "destination-out";
        m.fillStyle = g;
        m.fillRect(0, mastTop + mast.h * 0.35, W, mh);
        m.globalCompositeOperation = "source-over";
      }
      ctx.drawImage(c, 0, 0);
    }
    release(c);
  }

  // The issue line under the masthead, on the side away from the person, the way a weekly dates its cover.
  const date = new Date().toLocaleDateString("en-US", { month: "long", year: "numeric" }).toUpperCase();
  ctx.font = `700 ${14 * s}px ${f.sans}`;
  shadowed(ctx, 6 * s, 0.55, 1 * s, () => {
    ctx.fillStyle = "#FFFFFF";
    if (side === "left") spaced(ctx, date, W - frame - 30 * s, mastBottom + 26 * s, 14 * s * 0.16, "right");
    else spaced(ctx, date, frame + 30 * s, mastBottom + 26 * s, 14 * s * 0.16);
  });

  // The person in front of the masthead (the cutout with exactly the photo's placement).
  if (extras.subject) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, W, bottom);
    ctx.clip();
    drawLayer(ctx, extras.subject, photo, pr.x, pr.y, pr.w, pr.h, 0.5, 0.5);
    ctx.restore();
  }

  // ── the column the words go in: beside the person when they stand to one side, else the full width ──
  const full = W - pad * 2;
  let colX = pad;
  let colW = full;
  if (who && side !== "centre") {
    const free = side === "right" ? who.x0 - 28 * s - pad : W - pad - (who.x1 + 28 * s);
    // At least half the card, but never reaching the face.
    const faceEdge = side === "right" ? who.hx - who.hr * 1.15 - pad : W - pad - (who.hx + who.hr * 1.15);
    colW = clamp(Math.max(free, full * 0.5), Math.min(full * 0.5, faceEdge), Math.min(full, faceEdge));
    colX = side === "right" ? pad : W - pad - colW;
  }
  const inColumn = colW < full - 1;
  const align: "left" | "right" = side === "left" ? "right" : "left";
  const edgeX = align === "left" ? colX : colX + colW;

  // ── what goes low on the cover, planned bottom-up ──
  const note = [i.hypothetical ? HYPOTHETICAL_NOTE : "", i.source ? `Source: ${i.source}` : ""].filter(Boolean).join(" ");
  ctx.font = `500 ${17 * s}px ${f.sans}`;
  const noteLines = note ? wrap(ctx, note, inColumn ? colW : full).slice(0, 3) : [];
  const noteLh = 23 * s;
  const noteH = noteLines.length ? noteLines.length * noteLh + 14 * s : 0;
  const base = bottom - (sq ? 36 : 46) * s - noteH;
  // The headline may not climb past the chin when it runs under a centred person.
  const chin = who && !inColumn ? who.hy + who.hr + 34 * s : 0;
  const roomH = (top: number) => Math.max((sq ? 170 : 210) * s, base - Math.max(top, chin));
  const headMax = Math.min(inColumn ? (sq ? 360 : 470) * s : (sq ? 270 : 330) * s, roomH(mastBottom + 70 * s));

  const words = (i.headline || "Your headline").trim().toUpperCase().split(/\s+/).filter(Boolean).slice(0, 18);
  // One big word in a thin box, with the rest small above and below it (a short headline with a long word in it).
  const keyAt = words.reduce((a, w, k) => (letters(w) > letters(words[a]) ? k : a), 0);
  const boxed = words.length <= 4 && letters(words[keyAt]) >= 5 && words.slice(0, keyAt).join(" ").length <= 18 && words.slice(keyAt + 1).join(" ").length <= 18;
  // A question word leads in italic serif above the caps.
  const lead = !boxed && words.length >= 3 && LEAD.has(words[0].replace(/[^A-Z]/g, "")) ? words[0] : "";
  const stackWords = lead ? words.slice(1) : words;

  let headTop: number;
  let drawHead: () => void;
  if (boxed) {
    const key = words[keyAt];
    const before = words.slice(0, keyAt).join(" ");
    const after = words.slice(keyAt + 1).join(" ");
    const { w100, cap } = widther(ctx, f);
    const inset = 24 * s;
    const kpx = Math.floor(Math.min(((colW * (inColumn ? 0.94 : 0.86) - inset * 2) / w100(key)) * 100, (sq ? 190 : 230) * s));
    const kasc = kpx * cap;
    const spx = Math.max(28 * s, Math.min(kpx * 0.36, 60 * s));
    ctx.font = `700 ${spx}px ${f.playfair}`;
    const sAsc = ctx.measureText("H").actualBoundingBoxAscent || spx * 0.72;
    const bh = kasc + inset * 2;
    const total = (before ? sAsc + 22 * s : 0) + bh + (after ? sAsc + 22 * s : 0);
    headTop = base - total;
    drawHead = () => {
      let y = headTop;
      const cx = colX + colW / 2;
      const small = (t: string, by: number) =>
        shadowed(ctx, 16 * s, 0.55, 3 * s, () => {
          ctx.font = `700 ${spx}px ${f.playfair}`;
          ctx.fillStyle = "#FFFFFF";
          spaced(ctx, t, cx - spacedWidth(ctx, t, spx * 0.08) / 2, by, spx * 0.08);
        });
      if (before) {
        small(before, y + sAsc);
        y += sAsc + 22 * s;
      }
      ctx.font = anton(f)(kpx);
      const kw = ctx.measureText(key).width;
      const bw = kw + inset * 2;
      shadowed(ctx, 10 * s, 0.4, 2 * s, () => {
        ctx.strokeStyle = accent;
        ctx.lineWidth = 5 * s;
        ctx.strokeRect(cx - bw / 2, y, bw, bh);
      });
      shadowed(ctx, 22 * s, 0.5, 4 * s, () => {
        ctx.fillStyle = "#FFFFFF";
        ctx.fillText(key, cx - kw / 2, y + inset + kasc);
      });
      y += bh + 22 * s;
      if (after) small(after, y + sAsc);
    };
  } else {
    const gap = 10 * s;
    const lpx0 = 56 * s;
    const head = stackHeadline(ctx, f, stackWords.length ? stackWords : words, colW, headMax - (lead ? lpx0 : 0), (sq ? 170 : 200) * s, 50 * s, gap);
    const lpx = Math.round(clamp(head.lines[0].px * 0.42, 40 * s, 66 * s));
    const leadH = lead ? lpx * 0.95 + 12 * s : 0;
    headTop = base - head.h - leadH;
    drawHead = () => {
      let y = headTop;
      if (lead) {
        ctx.font = `italic 900 ${lpx}px ${f.playfair}`;
        const t = lead.charAt(0) + lead.slice(1).toLowerCase();
        ctx.textAlign = align;
        shadowed(ctx, 16 * s, 0.55, 3 * s, () => {
          ctx.fillStyle = pop;
          ctx.fillText(t, edgeX + (align === "left" ? 4 : -4) * s, y + lpx * 0.78);
        });
        y += leadH;
      }
      ctx.textAlign = align;
      head.lines.forEach((l, n) => {
        y += l.asc;
        ctx.font = anton(f)(l.px);
        shadowed(ctx, 24 * s, 0.5, 4 * s, () => {
          ctx.fillStyle = "#FFFFFF";
          ctx.fillText(l.text, edgeX, y);
        });
        y += n < head.lines.length - 1 ? gap : 0;
      });
      ctx.textAlign = "left";
    };
  }

  // A little local shade under the headline, on its side of the card, not a fade over the whole picture.
  const shadeTop = headTop - 120 * s;
  const g = ctx.createLinearGradient(0, bottom, 0, shadeTop);
  g.addColorStop(0, "rgba(0,0,0,0.48)");
  g.addColorStop(0.55, "rgba(0,0,0,0.2)");
  g.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, shadeTop, W, bottom - shadeTop);
  if (inColumn) {
    // Beside a person the column gets a soft side shade too, fading out before it reaches them.
    const x0 = side === "right" ? 0 : W;
    const x1 = side === "right" ? colX + colW + 60 * s : colX - 60 * s;
    const sg = ctx.createLinearGradient(x0, 0, x1, 0);
    sg.addColorStop(0, "rgba(0,0,0,0.28)");
    sg.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = sg;
    ctx.fillRect(Math.min(x0, x1), mastBottom, Math.abs(x1 - x0), bottom - mastBottom);
  }
  drawHead();

  // ── the key figure: a round sticker, or short stacked cover lines for a comparison ──
  const line = keyLine(i);
  let zoneTop = mastBottom + 50 * s;
  const zoneBot = headTop - 26 * s;
  if (line?.versus) {
    // Stacked cover lines on the outer edge of the column: small label, big italic value, twice, with a VS between.
    const vAlign: "left" | "right" = inColumn ? align : "right";
    const vx = inColumn ? edgeX : W - pad * 0.75;
    const maxW = inColumn ? colW : W * 0.46;
    if (who && !inColumn) zoneTop = Math.max(zoneTop, Math.min(who.hy + who.hr + 20 * s, zoneBot - 200 * s));
    const lpx = 17 * s;
    const fit = (t: string, from: number) => {
      let px = from;
      ctx.font = `italic 900 ${px}px ${f.mont}`;
      while (px > 24 * s && ctx.measureText(t).width > maxW) ctx.font = `italic 900 ${(px -= 1)}px ${f.mont}`;
      return px;
    };
    const a = line.figure.toUpperCase();
    const b = line.versus.figure.toUpperCase();
    let vpx = Math.min(fit(a, (sq ? 50 : 60) * s), fit(b, (sq ? 50 : 60) * s));
    const blockOf = (v: number) => (lpx * 1.6 + v * 1.02) * 2 + v * 0.62;
    while (vpx > 24 * s && blockOf(vpx) > zoneBot - zoneTop) vpx -= 1;
    const block = blockOf(vpx);
    let y = Math.max(zoneTop, Math.min(zoneBot - block, (zoneTop + zoneBot) / 2 - block / 2));
    const item = (label: string, value: string, col: string) => {
      ctx.font = `700 ${lpx}px ${f.sans}`;
      const lab = label.toUpperCase();
      shadowed(ctx, 8 * s, 0.6, 1 * s, () => {
        ctx.fillStyle = "#FFFFFF";
        spaced(ctx, lab, vx, y + lpx, lpx * 0.18, vAlign);
      });
      y += lpx * 1.6;
      ctx.font = `italic 900 ${vpx}px ${f.mont}`;
      ctx.textAlign = vAlign;
      shadowed(ctx, 16 * s, 0.55, 3 * s, () => {
        ctx.fillStyle = col;
        ctx.fillText(value, vx, y + vpx * 0.74);
      });
      ctx.textAlign = "left";
      y += vpx * 1.02;
    };
    item(line.label, a, "#FFFFFF");
    ctx.font = `italic 900 ${vpx * 0.5}px ${f.mont}`;
    ctx.textAlign = vAlign;
    shadowed(ctx, 10 * s, 0.5, 2 * s, () => {
      ctx.fillStyle = pop;
      ctx.fillText("VS.", vx, y + vpx * 0.44);
    });
    ctx.textAlign = "left";
    y += vpx * 0.62;
    item(line.versus.label, b, pop);
  } else if (line) {
    // The sticker: a dark disc on the outer edge, halftone dots round it, the figure in the accent and a few words.
    const outer = inColumn ? (align === "left" ? -1 : 1) : 1;
    let D = Math.min((sq ? 236 : 280) * s, zoneBot - zoneTop, inColumn ? colW * 0.8 : Infinity);
    let cx = outer > 0 ? W - pad * 0.55 - D / 2 : pad * 0.55 + D / 2;
    // Keep a centred person's face clear: slide the sticker below the chin if it would cover it.
    if (who && !inColumn && cx - D / 2 < who.hx + who.hr * 1.1) {
      zoneTop = Math.max(zoneTop, who.hy + who.hr * 1.1 + 10 * s);
      D = Math.min(D, zoneBot - zoneTop);
      cx = W - pad * 0.55 - D / 2;
    }
    if (D >= 140 * s) {
      const cy = clamp(zoneTop + (zoneBot - zoneTop) * 0.42, zoneTop + D / 2, zoneBot - D / 2);
      ctx.fillStyle = pop;
      const step = 13 * s;
      for (let yy = cy - D; yy < cy + D; yy += step)
        for (let xx = cx - D; xx < cx + D; xx += step) {
          if (xx < frame || xx > W - frame) continue;
          const d = Math.hypot(xx - cx, yy - cy) / (D / 2);
          if (d < 1.04 || d > 1.55 || (xx - cx) * outer < -D * 0.2) continue;
          const rr = 3.2 * s * (1 - (d - 1.04) / 0.51);
          if (rr < 0.6) continue;
          ctx.beginPath();
          ctx.arc(xx, yy, rr, 0, Math.PI * 2);
          ctx.fill();
        }
      shadowed(ctx, 24 * s, 0.4, 6 * s, () => {
        ctx.fillStyle = "#0B0B0B";
        ctx.beginPath();
        ctx.arc(cx, cy, D / 2, 0, Math.PI * 2);
        ctx.fill();
      });
      const fig = line.figure.toUpperCase();
      let px = D * 0.4;
      ctx.font = anton(f)(px);
      while (px > 24 * s && ctx.measureText(fig).width > D * 0.74) ctx.font = anton(f)((px -= 2));
      const asc = ctx.measureText(fig).actualBoundingBoxAscent || px * 0.86;
      // The words under the figure, small caps, at most three short lines.
      let lpx = 17 * s;
      const label = line.label.toUpperCase();
      let lab: string[] = [];
      for (; lpx >= 13 * s; lpx -= 1) {
        ctx.font = `800 ${lpx}px ${f.sans}`;
        lab = clampLines(ctx, label, D * 0.66, 3);
        if (!lab[lab.length - 1].endsWith("…")) break;
      }
      lpx = Math.max(13 * s, lpx);
      const llh = lpx * 1.22;
      const blockH = asc + (lab.length ? 14 * s + lab.length * llh : 0);
      let y = cy - blockH / 2 + asc;
      ctx.textAlign = "center";
      ctx.font = anton(f)(px);
      ctx.fillStyle = pop;
      ctx.fillText(fig, cx, y);
      y += 14 * s;
      ctx.font = `800 ${lpx}px ${f.sans}`;
      ctx.fillStyle = "#FFFFFF";
      lab.forEach((l, n) => ctx.fillText(l, cx, y + lpx + n * llh));
      ctx.textAlign = "left";
    }
  }

  if (noteLines.length) {
    ctx.font = `500 ${17 * s}px ${f.sans}`;
    ctx.textAlign = inColumn ? align : "left";
    shadowed(ctx, 6 * s, 0.6, 1 * s, () => {
      ctx.fillStyle = "rgba(255,255,255,0.86)";
      noteLines.forEach((l, n) => ctx.fillText(l, inColumn ? edgeX : pad, base + (sq ? 26 : 32) * s + n * noteLh));
    });
    ctx.textAlign = "left";
  }

  // The thin frame round the cover, running into the band, with a hairline of the masthead colour at its foot.
  ctx.fillStyle = frameCol;
  ctx.fillRect(0, 0, W, frame);
  ctx.fillRect(0, 0, frame, bottom);
  ctx.fillRect(W - frame, 0, frame, bottom);
  ctx.fillStyle = rgba(pop, 0.9);
  ctx.fillRect(frame, bottom - 4 * s, W - frame * 2, 4 * s);
  ctx.restore();
  drawBand(ctx, f, pal, byline, W, H, pad, s);
}
