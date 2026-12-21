"use client";

/**
 * What every magazine cover can use beyond the photo: the advisor cut out of it (so a big cover title can sit
 * behind their head, the way newsstand covers do) and the cover title itself. The cutout runs in the browser;
 * nothing leaves the device. When it can't be made, `subject` is null and covers keep the title clear of the face.
 */
export interface CoverExtras {
  /** The person on a transparent background, the same pixel size as the photo; null when no cutout. */
  subject: HTMLCanvasElement | null;
  /** The big title across the top, e.g. the advisor's firm. May be empty. */
  masthead: string;
  /** Where the main person is in the photo (from the cutout); null when unknown. Build the layout around them. */
  person: Person | null;
}

/** Draws `layer` (the same pixel size as `photo`) with exactly the crop `cover(photo, x, y, w, h, ax, ay)` uses. */
export function drawLayer(ctx: CanvasRenderingContext2D, layer: HTMLCanvasElement, photo: HTMLImageElement, x: number, y: number, w: number, h: number, ax = 0.5, ay = 0.3) {
  const r = Math.max(w / photo.naturalWidth, h / photo.naturalHeight);
  const dw = photo.naturalWidth * r;
  const dh = photo.naturalHeight * r;
  ctx.save();
  ctx.beginPath();
  ctx.rect(x, y, w, h);
  ctx.clip();
  ctx.drawImage(layer, x + (w - dw) * ax, y + (h - dh) * ay, dw, dh);
  ctx.restore();
}

const cuts = new WeakMap<HTMLImageElement, Promise<HTMLCanvasElement | null>>();

/** The person cut out of the photo, cached per photo; null when the cutout model can't load or finds no one. */
export function subjectOf(photo: HTMLImageElement): Promise<HTMLCanvasElement | null> {
  let p = cuts.get(photo);
  if (!p) {
    p = (async () => {
      try {
        const src = document.createElement("canvas");
        src.width = photo.naturalWidth;
        src.height = photo.naturalHeight;
        src.getContext("2d")!.drawImage(photo, 0, 0);
        const { cutout } = await import("@/lib/thumbs/cutout");
        return await cutout(src);
      } catch {
        return null;
      }
    })();
    cuts.set(photo, p);
  }
  return p;
}

/** Where the main person is in the photo, as fractions of the photo's width and height (0–1). */
export interface Person {
  /** The main person's bounding box. */
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  /** Centre and half-height of their head. */
  headX: number;
  headY: number;
  headR: number;
}

const people = new WeakMap<HTMLCanvasElement, Person | null>();

/**
 * Finds the main person in a cutout. People in one photo often run together (a presenter and the people seated at
 * the table behind them become one shape), so instead of the largest shape this takes the highest head: the topmost
 * point of the cutout, the run of columns around it as the head, and the shoulders below it as the body.
 */
export function personIn(subject: HTMLCanvasElement | null): Person | null {
  if (!subject) return null;
  if (people.has(subject)) return people.get(subject)!;
  let out: Person | null = null;
  try {
    const k = Math.min(1, 200 / Math.max(subject.width, subject.height));
    const w = Math.max(1, Math.round(subject.width * k));
    const h = Math.max(1, Math.round(subject.height * k));
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    const cx = c.getContext("2d", { willReadFrequently: true })!;
    cx.drawImage(subject, 0, 0, w, h);
    const a = cx.getImageData(0, 0, w, h).data;
    const on = (x: number, y: number) => a[(y * w + x) * 4 + 3] > 128;
    // The top of the cutout in each column (h when empty), ignoring stray specks: a column needs a few solid pixels in a row.
    const top = new Array<number>(w).fill(h);
    const bottom = new Array<number>(w).fill(-1);
    let total = 0;
    for (let x = 0; x < w; x++) {
      let run = 0;
      for (let y = 0; y < h; y++) {
        if (on(x, y)) {
          total++;
          run++;
          if (run === 3 && top[x] === h) top[x] = y - 2;
          bottom[x] = y;
        } else run = 0;
      }
    }
    if (total < w * h * 0.01) throw new Error("no one");
    // Smooth the profile a little so one stray column doesn't make a peak.
    const prof = top.map((_, x) => {
      const v = [top[x - 1], top[x], top[x + 1]].filter((t) => t !== undefined).sort((p, q) => p - q);
      return v[Math.floor(v.length / 2)];
    });
    let peak = 0;
    for (let x = 1; x < w; x++) if (prof[x] < prof[peak]) peak = x;
    const minTop = prof[peak];
    if (minTop >= h) throw new Error("no one");
    // The head: columns around the peak within a small drop of it.
    const tol = Math.max(2, Math.round(h * 0.05));
    let hx0 = peak, hx1 = peak;
    while (hx0 > 0 && prof[hx0 - 1] <= minTop + tol) hx0--;
    while (hx1 < w - 1 && prof[hx1 + 1] <= minTop + tol) hx1++;
    let headW = hx1 - hx0 + 1;
    let headX = (hx0 + hx1) / 2;
    let headTop = minTop;
    // The shoulders: widen while the outline stays within about two head-heights of the top.
    const shoulder = Math.round(Math.max(headW * 1.3, h * 0.06) * 2.2);
    let x0 = hx0, x1 = hx1;
    while (x0 > 0 && prof[x0 - 1] <= minTop + shoulder) x0--;
    while (x1 < w - 1 && prof[x1 + 1] <= minTop + shoulder) x1++;
    // A flat top as wide as the body: the head is lost (or cut off by the photo's edge); assume one above, centred.
    if (headW > (x1 - x0 + 1) * 0.6 && headW > w * 0.08) {
      const guess = Math.round((x1 - x0 + 1) * 0.38);
      headTop = Math.max(0, minTop - Math.round(guess * 1.15));
      headX = (x0 + x1) / 2;
      headW = guess;
    }
    const headH = Math.min(headW * 1.3, h * 0.4);
    let y1 = minTop;
    for (let x = x0; x <= x1; x++) y1 = Math.max(y1, bottom[x]);
    out = {
      x0: x0 / w,
      y0: headTop / h,
      x1: (x1 + 1) / w,
      y1: (y1 + 1) / h,
      headX: (headX + 0.5) / w,
      headY: (headTop + headH / 2) / h,
      headR: headH / 2 / h,
    };
  } catch {
    out = null;
  }
  people.set(subject, out);
  return out;
}

/** Maps a point in the photo (fractions) to the card, for a photo drawn with `cover(photo, x, y, w, h, ax, ay)`. */
export function onCard(photo: HTMLImageElement, x: number, y: number, w: number, h: number, ax: number, ay: number, px: number, py: number) {
  const r = Math.max(w / photo.naturalWidth, h / photo.naturalHeight);
  const dw = photo.naturalWidth * r;
  const dh = photo.naturalHeight * r;
  return { x: x + (w - dw) * ax + px * dw, y: y + (h - dh) * ay + py * dh, scale: r };
}

/**
 * The horizontal crop focus that keeps the person in frame and, where the photo is wider than the card, slides them
 * toward one side so the other side is free for words. side: "left" puts the person on the left, "right" on the right,
 * "centre" centres them.
 */
export function focusX(photo: HTMLImageElement, w: number, h: number, person: Person | null, side: "left" | "right" | "centre" = "centre") {
  if (!person) return 0.5;
  const r = Math.max(w / photo.naturalWidth, h / photo.naturalHeight);
  const dw = photo.naturalWidth * r;
  if (dw - w < 1) return 0.5;
  const want = side === "left" ? w * 0.32 : side === "right" ? w * 0.68 : w / 2;
  // ax such that x + (w - dw) * ax + headX * dw = want
  const ax = (person.headX * dw - want) / (dw - w);
  return Math.min(1, Math.max(0, ax));
}
