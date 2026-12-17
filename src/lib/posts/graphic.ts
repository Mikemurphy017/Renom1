"use client";

import { loadFonts } from "@/lib/thumbs/kit";
import { PALETTES, bandHeight, brandPalette, cardBackground, cover, drawBand, drawTitle, planTitle, scrim, type EditorialPalette } from "./editorial";
import type { PostAspect } from "@/lib/types";

/**
 * Post graphics, drawn in the browser on a canvas in the house look
 * (lib/posts/editorial): kicker, condensed headline, accent line and a footer
 * band with the advisor's name, over a photo (an AI photo of them, or their
 * own) or on a card with no photo at all.
 */

export type GraphicTheme = string;
export type GraphicPlace = "bottom" | "top";

export interface GraphicInput {
  headline: string;
  /** Small spaced line over the headline, e.g. “For business owners”. */
  kicker?: string;
  /** The accent line under the headline, e.g. “They’re on LinkedIn.” */
  subline?: string;
  /** The advisor's name and the line under it (credentials, firm). Either can be empty. */
  name: string;
  sub: string;
  /** Right side of the footer band: what the advisor does. */
  tagline?: string;
  /** Over this photo; without one it's a card. */
  photo?: HTMLImageElement | null;
  /** Shape of the graphic. */
  aspect: PostAspect;
  /** Palette id (lib/posts/editorial). */
  theme: GraphicTheme;
  /** Where the words sit on a photo. */
  place: GraphicPlace;
  /** The advisor's brand colours, if they've set any: [main, accent]. */
  brand?: string[];
}

const W = 1080;
const HEIGHTS: Record<PostAspect, number> = { "1:1": 1080, "4:5": 1350, "16:9": 608 };

/** The palettes a graphic can use: the advisor's brand first when they have one. */
export function graphicPalettes(brand?: string[]): EditorialPalette[] {
  const b = brandPalette(brand);
  return b ? [b, ...PALETTES] : PALETTES;
}

/** A sensible headline from a post's first line when the writer didn't give one. */
export function headlineFrom(text: string, topic: string) {
  const first = (text.split("\n").find((l) => l.trim()) ?? topic).replace(/\{\{BOOKING_LINK\}\}/g, "").trim();
  const sentence = first.split(/(?<=[.!?])\s/)[0] ?? first;
  const words = sentence.split(/\s+/);
  return words.length <= 12 ? sentence : `${words.slice(0, 11).join(" ").replace(/[,;:]$/, "")}…`;
}

/** “Your next client isn’t on the golf course. They’re on LinkedIn.” → the first sentence is the headline, the rest the accent line. */
export function splitHeadline(text: string): { headline: string; subline: string } {
  const parts = text.trim().split(/(?<=[.!?])\s+/);
  if (parts.length < 2) return { headline: text.trim(), subline: "" };
  return { headline: parts[0], subline: parts.slice(1).join(" ") };
}

/** A short kicker for the advisor: who they serve, if it's short enough to read as a label. */
export function kickerFor(idealClient?: string, niche?: string) {
  const who = (idealClient ?? "").split(/[,.;\n]/)[0].trim();
  if (who && who.split(/\s+/).length <= 4) return /^for\b/i.test(who) ? who : `For ${who.toLowerCase()}`;
  const n = (niche ?? "").split(/[,.;\n]/)[0].trim();
  return n && n.split(/\s+/).length <= 4 ? n : "";
}

/** The footer band's right side: the advisor's niche, when it's a short phrase. */
export function taglineFor(niche?: string) {
  const n = (niche ?? "").split(/[,.;\n]/)[0].trim();
  return n && n.length <= 42 ? n : "";
}

export function loadImage(url: string) {
  return new Promise<HTMLImageElement>((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("That picture couldn’t be loaded."));
    img.src = url;
  });
}

/** Draws the graphic at posting size and sets the canvas's size to match. */
export async function drawGraphic(canvas: HTMLCanvasElement, i: GraphicInput) {
  const f = await loadFonts();
  const photo = i.photo && i.photo.naturalWidth ? i.photo : null;
  const H = HEIGHTS[i.aspect] ?? 1350;
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("This browser can’t draw the graphic.");
  const pals = graphicPalettes(i.brand);
  const p = pals.find((x) => x.id === i.theme) ?? pals[0];
  // Type is sized for a 4:5 post; shorter shapes scale it down.
  const s = H < 800 ? 0.6 : H < 1200 ? 0.86 : 1;
  const pad = 72 * s;
  // Two sentences and no accent line given: the second sentence becomes it.
  const split = i.subline?.trim() ? { headline: i.headline, subline: i.subline } : splitHeadline(i.headline);
  const title = { kicker: i.kicker, ...split };
  const byline = { name: i.name, sub: i.sub, tagline: i.tagline };
  const band = bandHeight(byline, s);
  const colW = W - pad * 2;

  if (photo) {
    // The photo fills the frame; a deep scrim behind the words, the band across the bottom.
    cover(ctx, photo, 0, 0, W, H - band, 0.5, i.place === "top" ? 0.42 : 0.25);
    const plan = planTitle(ctx, f, title, colW * 0.94, (H - band) * (H < 800 ? 0.62 : 0.42), s, 128, 54, 3);
    // A photo with words on it needs a darker palette under the type, whatever the card colours are.
    const tp = p.id === "paper" ? PALETTES[0] : p;
    if (i.place === "top") {
      const top = pad * 1.25;
      scrim(ctx, tp, W, 0, top + plan.h + H * 0.2, true, 0.88);
      drawTitle(ctx, f, tp, title, plan, pad, top, colW, s, "#FFFFFF");
    } else {
      const bottom = H - band - pad;
      scrim(ctx, tp, W, H - band, plan.h + pad + H * 0.22, false, 0.9);
      drawTitle(ctx, f, tp, title, plan, pad, bottom - plan.h, colW, s, "#FFFFFF");
    }
    drawBand(ctx, f, p, byline, W, H, pad, s);
    return;
  }

  // A card: no photo. The title sits in the upper part, the band across the bottom.
  cardBackground(ctx, p, W, H, s);
  const room = H - band - pad * 2.4;
  const plan = planTitle(ctx, f, title, colW * 0.9, room, s, 150, 56, 5);
  const y = pad * 1.3 + Math.max(0, (room - plan.h) * 0.38);
  drawTitle(ctx, f, p, title, plan, pad, y, colW, s);
  drawBand(ctx, f, p, byline, W, H, pad, s);
}

export const canvasBlob = (canvas: HTMLCanvasElement) =>
  new Promise<Blob>((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("Couldn’t save the graphic."))), "image/jpeg", 0.92));
