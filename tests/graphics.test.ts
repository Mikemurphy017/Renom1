import { test } from "node:test";
import assert from "node:assert/strict";
import { graphicsEvents } from "@/lib/video/local/graphics";

const frame = { W: 1080, H: 1920, vertical: true, accent: "#F2C94C" };

test("bars grow from opposite sides of zero and preserve fractional figures", () => {
  const bars = [0.5, 0, -0.25].map((value) => ({ label: String(value), value }));
  const events = graphicsEvents([{ kind: "chart", at: 0, dur: 4, bars }], frame);
  const shapes = events.filter((line) => line.startsWith("Dialogue: 13,") && line.includes(",GDraw,"));
  assert.equal(shapes.length, 2);
  assert.ok(shapes[0].includes("\\an1"));
  assert.ok(shapes[1].includes("\\an7"));
  const baseline = (line: string) => line.match(/\\pos\(\d+,(\d+)\)/)?.[1];
  assert.ok(baseline(shapes[0]));
  assert.equal(baseline(shapes[0]), baseline(shapes[1]));
  assert.ok(events.some((line) => line.includes(",GText,") && line.endsWith("}-0.25")));
});

test("the counter holds the final figure without gaps or repeated frames", () => {
  const number = { label: "Savings rate", value: 2.5, decimals: 1, suffix: "%" };
  const events = graphicsEvents([{ kind: "stat", at: 0, dur: 2.6, number }], frame);
  const values = events.filter((line) => line.includes(",GBig,"));
  assert.ok(values.at(-1)?.endsWith("}2.5%"));
  for (let i = 1; i < values.length; i++) {
    assert.equal(values[i - 1].split(",")[2], values[i].split(",")[1]);
    assert.notEqual(values[i - 1].split("}").at(-1), values[i].split("}").at(-1));
  }
  assert.ok(events.every((line) => !line.includes("\\move(") || !line.includes("\\pos(")));
});
