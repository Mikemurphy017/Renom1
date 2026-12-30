import { test } from "node:test";
import assert from "node:assert/strict";
import { applyReel, newReelOptions, reelOptionsFor } from "@/lib/reel/client";
import { cleanOptions, viewReel, type ReelJob } from "@/lib/reel/server";

test("Motion 19 is opt-in, survives clip settings and accepts a grade", () => {
  assert.equal(newReelOptions({}).motion19, undefined);
  const selected = newReelOptions({ motion19: true });
  const options = cleanOptions(reelOptionsFor({ clipOf: { videoId: "long", start: 12, end: 34 }, format: "short" },
    { ...selected, edit: "light", effects: ["grade:film"], captionsStyle: "none" }));
  assert.deepEqual(options, { motion19: true, edit: "light", effects: ["grade:film"], captionsStyle: "none",
    trimPauses: true, clip: { start: 12, end: 34 }, vertical: true });
  assert.equal(cleanOptions({ motion19: "false" }).motion19, undefined);
  assert.equal(cleanOptions({ ...selected, edit: "captions" }).motion19, undefined);
  assert.equal(cleanOptions({ ...selected, effects: ["pop-word"] }).motion19, undefined);
});

test("Review gets only the rendered count and distinguishes a fallback from no matches", () => {
  const job: ReelJob = {
    id: "test", userId: "advisor", sourceId: "source", uploadId: "out", status: "ready",
    attempts: 0, createdAt: "", updatedAt: "", options: newReelOptions({ motion19: true }),
    width: 1280, height: 720,
  };
  assert.equal(viewReel(job).motion19Count, undefined);
  assert.equal(viewReel({ ...job, metrics: { look: "standard", plan: [{}] } }).motion19Count, undefined);
  assert.equal(viewReel({ ...job, metrics: { look: "motion19", plan: [] } }).motion19Count, 0);
  const view = viewReel({ ...job, metrics: { look: "motion19", plan: [{ fx: "motion19-step", text: "private" }] } });
  assert.equal(JSON.stringify(view).includes("private"), false);
  applyReel("video", view, (_, patch) => {
    assert.equal(patch.reel?.motion19Count, 1);
    assert.deepEqual([patch.output?.width, patch.output?.height], [1280, 720]);
  });
});
