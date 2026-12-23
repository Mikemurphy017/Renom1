import { test } from "node:test";
import assert from "node:assert/strict";
import { briefSchema, generate, instructions, problem } from "@/lib/ai/strategic";
import { defaultMix, formats, reviewNote, type Format } from "@/lib/posts/strategy";
import { EMPTY_PROFILE } from "@/lib/profile";
import { composeCaption } from "@/lib/compose";

const sample = "Your company stock helped make you wealthy. Does it still fit your plans for retirement next year?";
const candidate = (text: string) => ({ text, review: "", passes: true });
const brief = briefSchema.parse({ format: "tweet" });

test("request defaults and boundaries", () => {
  assert.equal(brief.count, 5);
  assert.deepEqual(defaultMix, { tweet: 3, authority: 1, conversion: 1 });
  for (const bad of [{ format: "fake" }, { count: 10 }, { topic: "a".repeat(501) }, { profile: {} }])
    assert.equal(briefSchema.safeParse({ ...brief, ...bad }).success, false);
});

for (const format of Object.keys(formats) as Format[])
  test(format + " inclusive word limits", () => {
    const { min, max } = formats[format];
    const draft = (n: number) => "planning ".repeat(n - 2) + "reply here";
    for (const n of [min, max]) assert.equal(problem(draft(n), format, []), undefined);
    for (const n of [min - 1, max + 1]) assert.match(problem(draft(n), format, [])!, /Length/);
  });

test("profile fallback, audience override, conversion invitation isolation", () => {
  const profile = { ...EMPTY_PROFILE, idealClient: "Founders", city: "Austin", opinions: ["Exit timing"] };
  const b = { ...brief, cta: "Talk through your sale" };
  const context = JSON.parse(instructions(b, profile, []).context);
  assert.equal(context.audience, "Founders");
  assert.equal(context.market, "Austin");
  assert.match(context.advisor, /Exit timing/);
  assert.equal(context.invitation, "");
  const custom = JSON.parse(instructions({ ...b, format: "conversion", audience: "Owners" }, profile, []).context);
  assert.equal(custom.audience, "Owners");
  assert.equal(custom.invitation, b.cta);
});

test("financial and style checks, hook reuse and CTA", () => {
  for (const suffix of ["guaranteed returns", "will save", "🚀", "#money", "—", "book a call", "10%"])
    assert.ok(problem(sample + " " + suffix, "tweet", []));
  assert.ok(problem(sample, "tweet", [sample.replace("next year", "in June")]));
  assert.ok(problem(sample.repeat(5), "conversion", []));
  assert.ok(reviewNote("Roth conversion"));
});

test("retains good drafts and retries only failures", async () => {
  let calls = 0;
  const alternatives = ["vesting", "pensions", "mortgages", "donations"].map((w) => candidate((w + " ").repeat(16)));
  const results = await generate(brief, [], async (prompt) => {
    if (!calls++)
      return {
        posts: [candidate(sample), candidate(sample), { ...alternatives[0], passes: false }, candidate("tiny")],
      };
    assert.match(prompt, /exactly 4/);
    return { posts: alternatives };
  });
  assert.equal(results.length, 5);
  assert.equal(results[0].text, sample);
  assert.equal(calls, 2);
});

test("regeneration rejects history and stops after three failed batches", async () => {
  let calls = 0;
  await assert.rejects(
    generate({ ...brief, count: 1 }, [sample], async () => {
      calls++;
      return { posts: [candidate(sample)] };
    }),
    /Quality/,
  );
  assert.equal(calls, 3);
});

test("existing caption composition retains booking and disclosure", () => {
  const text = composeCaption(
    { description: sample, hashtags: ["planning"] },
    "linkedin",
    { ...EMPTY_PROFILE, firm: "Example Firm" },
    "https://example.org",
  );
  assert.match(text, /Book a time with me: https:\/\/example.org/);
  assert.match(text, /#planning\n\nExample Firm/);
});

import { postRouter, openAIWriter, Refusal, type Writer } from "@/lib/ai/post-router";
const fixture = (text: string) => ({
  model: "fixture",
  inputTokens: 2,
  outputTokens: 3,
  batch: { posts: [candidate(text)] },
});
const signal = new AbortController().signal;

for (const format of Object.keys(formats) as Format[])
  test(format + " gets an independent editor", async () => {
    const calls: string[] = [];
    const provider =
      (name: string): Writer =>
      async (input) => {
        calls.push(name);
        if (calls.length === 2) assert.ok(input.includes("draft from " + calls[0]));
        return fixture("draft from " + name);
      };
    const run = postRouter(format, "profile", { claude: provider("claude"), openai: provider("openai") }, signal);
    const result = await run("Write one");
    assert.deepEqual(calls, format === "authority" ? ["claude", "openai"] : ["openai", "claude"]);
    assert.equal(result.posts[0].text, "draft from " + calls[1]);
  });

test("single provider and failover preserve draft checks", async () => {
  let outages = 0;
  const claude: Writer = async () => fixture(sample);
  const openai: Writer = async () => {
    outages++;
    throw Error("offline");
  };
  for (const format of ["authority", "tweet"] as const) {
    const run = postRouter(format, "", { claude, openai }, signal);
    for (let i = 0; i < 2; i++) assert.equal((await run("write")).posts[0].text, sample);
  }
  assert.equal(outages, 2);
  await assert.rejects(postRouter("tweet", "", { openai }, signal)("write"), /unavailable/);
});

test("OpenAI Responses API enforces shape and disables storage", async () => {
  const api = openAIWriter("fixture", "rules", async (url, init) => {
    assert.equal(url, "https://api.openai.com/v1/responses");
    const body = JSON.parse(init!.body as string);
    assert.equal(body.store, false);
    assert.equal(body.text.format.strict, true);
    assert.equal(body.text.format.schema.additionalProperties, false);
    return Response.json({
      model: "fixture",
      status: "completed",
      usage: { input_tokens: 2, output_tokens: 3 },
      output: [{ type: "message", content: [{ type: "output_text", text: JSON.stringify(fixture(sample).batch) }] }],
    });
  });
  assert.equal((await api("write", signal)).batch.posts[0].text, sample);
});

test("refusals and cancellations never route to a second writer", async () => {
  let calls = 0;
  const claude: Writer = async () => {
    calls++;
    return fixture(sample);
  };
  const openai: Writer = async () => {
    throw new Refusal();
  };
  await assert.rejects(postRouter("tweet", "", { claude, openai }, signal)("write"), Refusal);
  await assert.rejects(postRouter("tweet", "", { claude }, AbortSignal.abort())("write"));
  assert.equal(calls, 0);
});
