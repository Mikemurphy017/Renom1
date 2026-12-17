"use client";

import Link from "next/link";
import { ArrowRight, Check } from "lucide-react";
import { SALE_PLAN, TRIAL_DAYS, TRIAL_VIDEOS, annualSavings, getPlan, money } from "@/lib/pricing";
import { cn } from "@/lib/utils";

/**
 * One plan in one card: the monthly price (with a link to pay for the year)
 * and, below it, what it would cost to piece the same thing together. The buttons start
 * the free trial on monthly billing; the annual link starts it on annual.
 */

// The single plan sold on the pricing page, with its prices and Stripe links.
const plan = getPlan(SALE_PLAN)!;
const MONTHLY_HREF = `/signup?plan=${plan.id}&billing=month`;
const ANNUAL_HREF = `/signup?plan=${plan.id}&billing=year`;

const ROWS: { what: string; other: string }[] = [
  { what: "Ideas and scripts in your voice", other: "Ghostwriter: $800–$2,700/mo" },
  { what: "Your AI twin", other: "AI avatar software: $29–$149/mo" },
  { what: "Done-for-you editing, back in minutes", other: "Freelance editor or editing service: $495–$2,000/mo, with turnaround in days" },
  { what: "Compliance workflow, covers, posts for every platform", other: "Advisor marketing platform: $149–$1,499/mo" },
];
const TOTAL = { other: "$1,500–$6,400+/mo", renom: `${money(plan.monthly)}/mo` };

function TrialButton({ className }: { className?: string }) {
  return (
    <Link href={MONTHLY_HREF} className={cn("inline-flex h-12 w-full items-center justify-center gap-2 rounded-full bg-primary px-7 text-[15px] font-medium text-primary-foreground transition-colors hover:bg-primary-hover", className)}>
      See your first video free <ArrowRight className="size-4" />
    </Link>
  );
}

const Included = () => (
  <span className="inline-flex items-center gap-1.5 font-medium">
    <Check className="size-4 shrink-0 text-primary" /> Included
  </span>
);

export function PricingPlans() {
  return (
    <div>
      {/* The plan and what it would cost to piece it together, in one card */}
      <div className="mx-auto max-w-4xl rounded-3xl border-2 border-primary bg-card p-6 shadow-soft sm:p-9">
        <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
          <div>
            <div className="text-[18px] font-semibold">{plan.name}</div>
            <p className="mt-1 text-[14px] text-muted-foreground">{plan.tagline}</p>
            <div className="mt-5 flex items-end gap-2">
              <span className="font-serif text-[56px] leading-none tnum">{money(plan.monthly)}</span>
              <span className="pb-2 text-[15px] text-muted-foreground">/ month</span>
            </div>
            <p className="mt-2 text-[13px] text-muted-foreground">
              Or{" "}
              <Link href={ANNUAL_HREF} className="font-medium text-foreground underline decoration-primary underline-offset-2 hover:text-primary">
                pay for the year
              </Link>
              : {money(plan.annual)} (2 months free, save {money(annualSavings(plan))})
            </p>
          </div>
          <TrialButton className="md:w-auto md:shrink-0" />
        </div>

        <h3 className="mt-10 border-t border-border pt-8 font-serif text-[24px] leading-tight sm:text-[28px]">What it would cost you to piece this together</h3>

        {/* Wide screens: a table, the Renom column in gold */}
        <div className="mt-6 hidden overflow-hidden rounded-2xl border border-border md:block">
          <table className="w-full border-collapse text-left text-[14px]">
            <thead>
              <tr className="border-b border-border">
                <th scope="col" className="px-6 py-4 font-semibold">What you get</th>
                <th scope="col" className="px-6 py-4 font-semibold">Doing it another way</th>
                <th scope="col" className="w-[180px] border-x-2 border-t-2 border-primary bg-primary/10 px-6 py-4 font-semibold">With Renom</th>
              </tr>
            </thead>
            <tbody>
              {ROWS.map((r) => (
                <tr key={r.what} className="border-b border-border">
                  <td className="px-6 py-4 font-medium">{r.what}</td>
                  <td className="px-6 py-4 text-muted-foreground">{r.other}</td>
                  <td className="border-x-2 border-primary bg-primary/10 px-6 py-4"><Included /></td>
                </tr>
              ))}
              <tr className="border-t-2 border-foreground/20 bg-muted/40 text-[16px]">
                <th scope="row" className="px-6 py-5 font-bold">Total</th>
                <td className="px-6 py-5 font-bold tnum">{TOTAL.other}</td>
                <td className="border-x-2 border-b-2 border-primary bg-primary/15 px-6 py-5 font-serif text-[22px] font-bold tnum">{TOTAL.renom}</td>
              </tr>
            </tbody>
          </table>
        </div>

        {/* Phones: each row as a small card, no sideways scrolling */}
        <div className="mt-6 space-y-3 md:hidden">
          {ROWS.map((r) => (
            <div key={r.what} className="rounded-2xl border border-border bg-background/60 p-4">
              <div className="text-[15px] font-semibold">{r.what}</div>
              <div className="mt-1.5 text-[13px] text-muted-foreground"><span className="font-medium text-foreground/70">Doing it another way:</span> {r.other}</div>
              <div className="mt-3 rounded-xl border border-primary bg-primary/10 px-3 py-2 text-[14px]"><Included /></div>
            </div>
          ))}
          <div className="rounded-2xl border-2 border-primary bg-background/60 p-4">
            <div className="text-[16px] font-bold">Total</div>
            <div className="mt-1.5 text-[14px]"><span className="text-muted-foreground">Doing it another way:</span> <span className="font-bold tnum">{TOTAL.other}</span></div>
            <div className="mt-3 flex items-baseline justify-between rounded-xl bg-primary/15 px-3 py-2">
              <span className="text-[14px] font-semibold">With Renom</span>
              <span className="font-serif text-[24px] font-bold tnum">{TOTAL.renom}</span>
            </div>
          </div>
        </div>

        <p className="mt-4 text-[12px] text-muted-foreground">Market ranges as of December 2026. Prices vary by provider and volume.</p>
      </div>

      {/* Again, after the comparison */}
      <div className="mx-auto mt-8 max-w-md">
        <TrialButton />
      </div>
      <p className="mx-auto mt-5 max-w-2xl text-center text-[13px] text-muted-foreground">
        Try it free for {TRIAL_DAYS} days and get up to {TRIAL_VIDEOS} finished videos. A card is required to start. You won’t be charged until the trial ends, and you can cancel anytime before then.
      </p>
    </div>
  );
}
