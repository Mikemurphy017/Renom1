/** The clipping rule for long videos. Run with `npm run test:clips`. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { CLIP_RULE, clipCount, clippable, rangesFrom, type Sentence } from "@/lib/video/clips";
import { reelOptionsFor } from "@/lib/reel/client";
import { DEFAULT_REEL } from "@/lib/reel/client";

test("one clip of about 30 seconds per minute, up to 12", () => {
  assert.equal(clipCount(120), 2, "a 2-minute video makes two clips");
  assert.equal(clipCount(179), 2);
  assert.equal(clipCount(300), 5);
  assert.equal(clipCount(600), 10);
  assert.equal(clipCount(3600), 12);
  assert.equal(CLIP_RULE.target, 30);
});

test("recordings under 2 minutes aren't clipped", () => {
  assert.equal(clippable(119), false);
  assert.equal(clippable(120), true);
});

test("picked ranges keep to the clip length", () => {
  const sentences: Sentence[] = Array.from({ length: 40 }, (_, i) => ({ n: i + 1, start: i * 5, end: i * 5 + 4.8, text: `Sentence ${i + 1}.` }));
  // 1–6: 30 s (kept); 8–9: 10 s (too short); 12–24: 65 s (too long); 30–38: 45 s (kept)
  const got = rangesFrom([{ first: 1, last: 6 }, { first: 8, last: 9 }, { first: 12, last: 24 }, { first: 30, last: 38 }], sentences);
  assert.deepEqual(got.map((r) => r.index), [0, 3]);
});

test("a clip video edits only its range, as a vertical short", () => {
  const o = reelOptionsFor({ clipOf: { videoId: "long", start: 61.2, end: 92.4 }, format: "short" }, DEFAULT_REEL);
  assert.deepEqual(o.clip, { start: 61.2, end: 92.4 });
  assert.equal(o.vertical, true);
  assert.equal(reelOptionsFor({ format: "short" }, DEFAULT_REEL).clip, undefined, "ordinary takes are unchanged");
});
