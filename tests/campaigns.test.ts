/** Content campaigns: scheduling and publishing onto a client's plan. Run with `npm run test:campaigns`. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { blankCampaign, campaignSlots, cleanCampaign, endDate, mergePlan, planIdFor, publishToPlan, unpublishFromPlan, type Campaign } from "@/lib/campaigns";
import type { PlanItem } from "@/lib/types";

const day = (s: string) => new Date(`${s}T12:00:00`).getDay();
const base = (): Campaign => ({ ...blankCampaign("client1", "admin1", new Date("2026-12-09T12:00:00")), id: "c1", name: "Year end" });
const withItems = (c: Campaign): Campaign => ({ ...c, items: campaignSlots(c).map((s, i) => ({ id: `i${i}`, date: s.date, kind: s.kind, title: `Piece ${i}` })) });

test("slots: the cadence, on weekdays, inside the campaign, videos and posts on different days", () => {
  const c = { ...base(), startDate: "2026-12-14", weeks: 3, videosPerWeek: 2, postsPerWeek: 3 };
  const slots = campaignSlots(c);
  assert.equal(slots.filter((s) => s.kind === "video").length, 6);
  assert.equal(slots.filter((s) => s.kind === "post").length, 9);
  for (const s of slots) {
    assert.ok(s.date >= c.startDate && s.date <= endDate(c), s.date);
    assert.ok(day(s.date) >= 1 && day(s.date) <= 5, `${s.date} is a weekend`);
  }
  const videoDays = new Set(slots.filter((s) => s.kind === "video").map((s) => s.date));
  assert.ok(slots.filter((s) => s.kind === "post").every((s) => !videoDays.has(s.date)));
});

test("slots: none when the cadence is zero", () => {
  assert.equal(campaignSlots({ ...base(), videosPerWeek: 0, postsPerWeek: 0 }).length, 0);
});

test("cleanCampaign clamps the settings and keeps the ids it was given", () => {
  const c = cleanCampaign({ id: "evil", clientId: "other", weeks: 99, videosPerWeek: -3, name: "x".repeat(500), items: [{ id: "a", date: "nope", kind: "video", title: "t" }, { id: "b", date: "2026-12-15", kind: "post", title: "ok" }] }, base());
  assert.equal(c.id, "c1");
  assert.equal(c.clientId, "client1");
  assert.ok(c.weeks <= 12 && c.videosPerWeek >= 0 && c.name.length <= 160);
  assert.deepEqual(c.items.map((i) => i.id), ["b"]);
});

test("publish adds the pieces, republish replaces them but keeps what the client started", () => {
  const c = withItems({ ...base(), weeks: 1, videosPerWeek: 1, postsPerWeek: 1 });
  const own: PlanItem = { id: "mine", date: "2026-12-15", kind: "post", title: "Client's own", createdAt: "" };
  const first = publishToPlan([own], c, 1);
  assert.equal(first.added, 2);
  assert.ok(first.plan.every((p) => p.id === "mine" || (p.campaignId === "c1" && p.rev === 1)));

  const startedId = planIdFor("c1", "i0");
  const plan = first.plan.map((p) => (p.id === startedId ? { ...p, videoId: "v1" } : p));
  const second = publishToPlan(plan, { ...c, items: [{ ...c.items[0], title: "Renamed" }] }, 2);
  assert.equal(second.kept, 1);
  assert.deepEqual(second.removed, [planIdFor("c1", "i1")]);
  assert.equal(second.plan.find((p) => p.id === startedId)?.title, "Piece 0", "started pieces are left alone");
  assert.ok(second.plan.some((p) => p.id === "mine"));

  const off = unpublishFromPlan(second.plan, "c1");
  assert.deepEqual(off.plan.map((p) => p.id).sort(), [startedId, "mine"].sort());
});

test("mergePlan: an old tab keeps its own edits, gets the new pieces, and doesn't revive removed ones", () => {
  const old: PlanItem = { id: "c1-old", date: "2026-12-15", kind: "post", title: "Old", campaignId: "c1", rev: 1, createdAt: "" };
  const changed: PlanItem = { id: "c1-x", date: "2026-12-16", kind: "post", title: "Before", campaignId: "c1", rev: 1, createdAt: "" };
  const own: PlanItem = { id: "mine", date: "2026-12-17", kind: "video", title: "Edited in the tab", createdAt: "" };
  const saved = {
    plan: [{ ...changed, title: "After", rev: 2 }, { id: "c1-new", date: "2026-12-18", kind: "video" as const, title: "New", campaignId: "c1", rev: 2, createdAt: "" }, { ...own, title: "Stale" }],
    planRev: 2,
    planRemoved: { "c1-old": 2 },
  };
  const merged = mergePlan({ plan: [old, changed, own], planRev: 1 }, saved)!;
  const byId = Object.fromEntries(merged.plan.map((p) => [p.id, p]));
  assert.equal(byId["c1-old"], undefined);
  assert.equal(byId["c1-x"].title, "After");
  assert.equal(byId["c1-new"].title, "New");
  assert.equal(byId["mine"].title, "Edited in the tab");
  assert.equal(merged.planRev, 2);
  assert.equal(mergePlan({ plan: [], planRev: 2 }, saved), null, "an up-to-date tab saves as it is");
});
