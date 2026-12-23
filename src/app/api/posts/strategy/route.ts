import Anthropic from "@anthropic-ai/sdk";
import { betaZodOutputFormat } from "@anthropic-ai/sdk/helpers/beta/zod";
import { currentUser, loadState } from "@/lib/auth/server";
import { isPro } from "@/lib/billing/tier";
import { claudeConfigured, MODEL } from "@/lib/ai/claude";
import { briefSchema, batchSchema, generate, instructions } from "@/lib/ai/strategic";
import { EMPTY_PROFILE } from "@/lib/profile";
import type { AdvisorProfile, PostDraft } from "@/lib/types";

export const maxDuration = 120;

export async function POST(request: Request) {
  const user = await currentUser(request);
  if (!user || !(await isPro(user))) return Response.json({ error: "Posts require a Pro account." }, { status: 403 });
  const body = await request.text();
  const parsed = briefSchema.safeParse(
    body.length <= 30000
      ? await Promise.resolve()
          .then(() => JSON.parse(body))
          .catch(() => null)
      : null,
  );
  if (!parsed.success) return Response.json({ error: "Check the format and input lengths." }, { status: 400 });
  if (!claudeConfigured()) return Response.json({ error: "Writing is unavailable in this studio." }, { status: 503 });

  try {
    const b = parsed.data;
    const state = (await loadState(user.id))?.state as { profile?: AdvisorProfile; posts?: PostDraft[] } | undefined;
    const history = [
      ...b.avoid,
      ...(state?.posts ?? [])
        .slice(0, 20)
        .map((p) => p.copy?.[0]?.text?.slice(0, 1500))
        .filter((s): s is string => !!s),
    ];
    const { system, context } = instructions(b, { ...EMPTY_PROFILE, ...state?.profile }, history);
    const client = new Anthropic({ maxRetries: 0 });
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(110000)]);
    const posts = await generate(b, history, async (prompt) => {
      const response = await client.beta.messages.parse(
        {
          model: MODEL,
          max_tokens: 6500,
          betas: ["server-side-fallback-2026-07-01"],
          fallbacks: "default",
          output_config: { effort: "medium", format: betaZodOutputFormat(batchSchema) },
          system,
          messages: [{ role: "user", content: context + "\n" + prompt }],
        },
        { signal },
      );
      if (!response.parsed_output) throw new Error("No drafts");
      return response.parsed_output;
    });
    return Response.json({ posts });
  } catch (error) {
    console.warn("[strategic posts]", error instanceof Anthropic.APIError ? error.status : (error as Error).name);
    return Response.json(
      { error: "Couldn’t complete a checked set of drafts. Try again or adjust the brief." },
      { status: 502 },
    );
  }
}
