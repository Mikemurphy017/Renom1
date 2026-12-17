"use client";

import * as React from "react";
import { ArrowRight, Check, CreditCard, LoaderCircle, Lock, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { useStore } from "@/lib/store";
import { PLAN_HIGHLIGHTS, SALE_PLAN, TRIAL_DAYS, TRIAL_VIDEOS, annualSavings, effectiveMonthly, getPlan, money, type BillingInterval, type PlanId } from "@/lib/pricing";
import { cn, fmtDate } from "@/lib/utils";

interface Billing {
  required: boolean;
  active: boolean;
  status: string | null;
  plan: PlanId | null;
  interval: BillingInterval | null;
  trialEnd: string | null;
  periodEnd: string | null;
  cancelAtPeriodEnd: boolean;
  trialing: boolean;
  trialVideosUsed: number;
  trialVideos: number;
  needsCard?: boolean;
  exempt?: "admin" | "client" | "early" | "off";
}

async function post<T>(url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });
  const j = await res.json().catch(() => ({}));
  if (!res.ok || !j.ok) throw new Error(j.error || "Something went wrong. Please try again.");
  return j as T;
}

/** Choose a plan (card at checkout, trial included), or see and manage the one you have. */
export function BillingPage() {
  const { onboarded } = useStore();
  const [b, setB] = React.useState<Billing | null>(null);
  const [busy, setBusy] = React.useState<string | null>(null);
  const q = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : new URLSearchParams();
  const justPaid = q.get("checkout") === "done";

  // Back from paying, the webhook may not have landed yet: re-check every 2s for ~20s before showing the plans.
  const [confirming, setConfirming] = React.useState(false);

  React.useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    const session = p.get("session");
    const url = `/api/billing${session ? `?session=${encodeURIComponent(session)}` : ""}`;
    const load = () => fetch(url, { cache: "no-store" }).then((r) => r.json()).then((j) => (j.ok ? (j.billing as Billing) : null));
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = (left: number) => {
      timer = setTimeout(() => {
        load()
          .catch(() => null)
          .then((nb) => {
            if (stop) return;
            if (nb) setB(nb);
            if ((nb && (nb.active || !nb.required)) || left <= 1) setConfirming(false);
            else poll(left - 1);
          });
      }, 2000);
    };
    load()
      .then((nb) => {
        if (stop || !nb) return;
        setB(nb);
        if (p.get("checkout") === "done" && nb.required && !nb.active) {
          setConfirming(true);
          poll(10);
        }
      })
      .catch(() => toast.error("Couldn’t load billing"));
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, []);

  const go = async (what: "portal" | "start") => {
    setBusy(what);
    try {
      if (what === "portal") window.location.href = (await post<{ url: string }>("/api/billing/portal")).url;
      else {
        const r = await post<{ billing: Billing }>("/api/billing/start");
        setB(r.billing);
        toast.success("Your plan has started", { description: "Make as many videos as you like." });
        setBusy(null);
      }
    } catch (e) {
      toast.error((e as Error).message);
      setBusy(null);
    }
  };

  if (!b) return <div className="flex items-center gap-2 py-16 text-[14px] text-muted-foreground"><LoaderCircle className="size-4 animate-spin" /> Loading billing…</div>;

  if (justPaid && confirming && !b.active)
    return <div className="flex items-center justify-center gap-2 py-16 text-[14px] text-muted-foreground"><LoaderCircle className="size-4 animate-spin" /> Confirming your payment with Stripe…</div>;

  // Back from Checkout.
  if (justPaid && b.active)
    return (
      <div className="mx-auto max-w-lg py-10 text-center">
        <span className="mx-auto flex size-12 items-center justify-center rounded-full bg-success text-white"><Check className="size-6" /></span>
        <h1 className="mt-5 font-serif text-[34px] leading-tight">You’re in.</h1>
        <p className="mt-2 text-[15px] text-muted-foreground">
          {b.trialing && b.trialEnd ? `Your free trial runs until ${fmtDate(b.trialEnd)}, with up to ${b.trialVideos} finished videos. You won’t be charged before then.` : "Your plan is active."}
        </p>
        {!onboarded && (
          <ol className="mx-auto mt-6 max-w-sm space-y-2 text-left text-[14px]">
            {["Tell us about your practice and how you sound (about 5 minutes)", "Pick an idea; we write the script in your voice", "Record with the teleprompter, or upload a video you’ve made", "The AI edits it; you post it everywhere"].map((t, i) => (
              <li key={t} className="flex gap-3"><span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-brass-soft text-[12px] font-semibold text-primary">{i + 1}</span><span className="pt-0.5">{t}</span></li>
            ))}
          </ol>
        )}
        {/* A full load, so the studio starts with the new plan. */}
        <Button asChild className="mt-7 rounded-full px-6">
          <a href={onboarded ? "/" : "/welcome"}>{onboarded ? "Go to your studio" : "Set up your studio"} <ArrowRight /></a>
        </Button>
      </div>
    );

  if (!b.required)
    return (
      <div className="mx-auto max-w-xl py-10">
        <h1 className="font-serif text-[34px] leading-tight">Billing</h1>
        <p className="mt-3 text-[15px] text-muted-foreground">
          {b.exempt === "off" ? "Billing isn’t switched on for this studio yet." : b.exempt === "client" ? "Your studio was set up for you, and it’s billed separately. There’s nothing to do here." : b.exempt === "admin" ? "Admin accounts don’t need a plan." : "You joined during early access, so your studio doesn’t need a plan."}
        </p>
      </div>
    );

  if (!b.active && b.needsCard) return <AddCard plan={b.plan} />;
  if (!b.active) return <ChoosePlan ended={!!b.status} />;

  const plan = getPlan(b.plan);
  return (
    <div className="mx-auto max-w-2xl space-y-5 py-6">
      <h1 className="font-serif text-[34px] leading-tight">Billing</h1>
      <section className="rounded-2xl border border-border bg-card p-6 shadow-soft">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="text-[13px] text-muted-foreground">Your plan</div>
            <div className="mt-0.5 text-[22px] font-semibold">{plan?.name ?? "Renom"} <span className="text-[14px] font-normal text-muted-foreground">· billed {b.interval === "year" ? "annually" : "monthly"}</span></div>
            {plan && <div className="mt-1 text-[14px] text-muted-foreground">{b.interval === "year" ? `${money(plan.annual)}/yr (${money(effectiveMonthly(plan))}/mo)` : `${money(plan.monthly)}/mo`}</div>}
          </div>
          <span className={cn("rounded-full px-3 py-1 text-[12px] font-medium", b.trialing ? "bg-brass-soft text-primary" : b.status === "past_due" ? "bg-warning-soft text-destructive" : "bg-success-soft text-success")}>
            {b.trialing ? "Free trial" : b.status === "past_due" ? "Payment due" : b.cancelAtPeriodEnd ? "Cancels at period end" : "Active"}
          </span>
        </div>

        {b.trialing && (
          <div className="mt-5 rounded-xl bg-muted/60 p-4">
            <div className="flex items-center justify-between text-[13px]">
              <span>Trial videos</span>
              <span className="font-medium tnum">{b.trialVideosUsed} of {b.trialVideos}</span>
            </div>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-border">
              <div className="h-full rounded-full bg-primary" style={{ width: `${Math.min(100, (b.trialVideosUsed / b.trialVideos) * 100)}%` }} />
            </div>
            <p className="mt-2 text-[12px] text-muted-foreground">
              {b.trialVideosUsed >= b.trialVideos ? "You’ve made all your trial videos. Start your plan now to keep going." : `Your trial ends ${b.trialEnd ? fmtDate(b.trialEnd) : "soon"}; your card is charged then.`}
            </p>
            <Button className="mt-3 rounded-full" disabled={!!busy} onClick={() => go("start")}>
              {busy === "start" ? <LoaderCircle className="animate-spin" /> : <Sparkles />} Start my plan now
            </Button>
          </div>
        )}
        {!b.trialing && b.periodEnd && <p className="mt-4 text-[13px] text-muted-foreground">{b.cancelAtPeriodEnd ? "Access ends" : "Renews"} {fmtDate(b.periodEnd)}.</p>}
        {b.status === "past_due" && <p className="mt-3 text-[13px] text-destructive">Your last payment didn’t go through. Update your card to keep your studio.</p>}

        <div className="mt-6 border-t border-border pt-5">
          <Button variant="outline" className="rounded-full" disabled={!!busy} onClick={() => go("portal")}>
            {busy === "portal" ? <LoaderCircle className="animate-spin" /> : <CreditCard />} Manage billing
          </Button>
          <p className="mt-2 text-[12px] text-muted-foreground">Change plan or billing, update your card, see invoices, or cancel. Opens Stripe’s secure billing page.</p>
        </div>
      </section>
    </div>
  );
}

/** No plan yet (or it ended): the one plan, monthly by default, with a link to pay for the year. Checkout takes the card; the trial is free. */
function ChoosePlan({ ended }: { ended: boolean }) {
  const q = new URLSearchParams(typeof window !== "undefined" ? window.location.search : "");
  const preferred: BillingInterval = q.get("billing") === "year" ? "year" : "month";
  const [busy, setBusy] = React.useState<BillingInterval | null>(null);
  const p = getPlan(SALE_PLAN)!;

  const choose = async (interval: BillingInterval) => {
    setBusy(interval);
    try {
      window.location.href = (await post<{ url: string }>("/api/billing/checkout", { interval })).url;
    } catch (e) {
      toast.error((e as Error).message);
      setBusy(null);
    }
  };

  const yearly = (
    <>Or pay for the year: {money(p.annual)} (2 months free, save {money(annualSavings(p))})</>
  );

  return (
    <div className="mx-auto max-w-xl py-6">
      <div className="text-center">
        <h1 className="font-serif text-[34px] leading-tight sm:text-[40px]">{ended ? "Pick up where you left off" : "Start your free trial"}</h1>
        <p className="mx-auto mt-2 max-w-xl text-[15px] text-muted-foreground">
          {ended ? "Your studio, videos and drafts are all saved. Restart your plan to keep going." : `${TRIAL_DAYS} days free with up to ${TRIAL_VIDEOS} finished videos. Add a card to start; you won’t be charged until the trial ends, and you can cancel anytime before then.`}
        </p>
      </div>
      <div className="mt-8 rounded-2xl border-2 border-primary bg-card p-6 shadow-soft sm:p-8">
        <div className="text-[18px] font-semibold">{p.name}</div>
        <p className="mt-1 text-[14px] text-muted-foreground">{p.tagline}</p>
        <div className="mt-5 flex items-end gap-2">
          <span className="font-serif text-[48px] leading-none tnum">{money(preferred === "year" ? p.annual : p.monthly)}</span>
          <span className="pb-1.5 text-[14px] text-muted-foreground">/ {preferred === "year" ? "year" : "month"}</span>
        </div>
        <div className="mt-1.5 text-[13px] text-muted-foreground">
          {preferred === "year" ? (
            <>2 months free, save {money(annualSavings(p))} ·{" "}
              <button type="button" disabled={!!busy} onClick={() => choose("month")} className="cursor-pointer font-medium text-foreground underline underline-offset-2 hover:text-primary">
                pay monthly instead ({money(p.monthly)}/mo)
              </button>
            </>
          ) : (
            <button type="button" disabled={!!busy} onClick={() => choose("year")} className="cursor-pointer text-left underline underline-offset-2 hover:text-foreground">
              {yearly}
            </button>
          )}
        </div>
        <ul className="mt-6 space-y-3">
          {PLAN_HIGHLIGHTS.map(([lead, rest]) => (
            <li key={lead} className="flex gap-2.5 text-[14px] leading-snug">
              <Check className="mt-0.5 size-4 shrink-0 text-primary" />
              <span><span className="font-semibold">{lead}</span> {rest}</span>
            </li>
          ))}
        </ul>
        <Button className="mt-7 h-12 w-full rounded-full text-[15px]" disabled={!!busy} onClick={() => choose(preferred)}>
          {busy ? <LoaderCircle className="animate-spin" /> : null} {ended ? `Restart ${p.name}` : "See your first video free"} {!busy && <ArrowRight />}
        </Button>
      </div>
      <p className="mt-5 flex items-center justify-center gap-1.5 text-[12px] text-muted-foreground"><Lock className="size-3" /> Secure checkout by Stripe. Cancel anytime from this page.</p>
    </div>
  );
}

/** A trial that started without a card: save one to unlock the studio (nothing is charged now). */
function AddCard({ plan }: { plan: PlanId | null }) {
  const [busy, setBusy] = React.useState(false);
  const add = async () => {
    setBusy(true);
    try {
      window.location.href = (await post<{ url: string }>("/api/billing/card")).url;
    } catch (e) {
      toast.error((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <div className="mx-auto max-w-lg py-10 text-center">
      <span className="mx-auto flex size-12 items-center justify-center rounded-full bg-brass-soft text-primary"><CreditCard className="size-6" /></span>
      <h1 className="mt-5 font-serif text-[32px] leading-tight">Add your card to start your trial</h1>
      <p className="mt-2 text-[15px] text-muted-foreground">
        Your {getPlan(plan)?.name ?? ""} free trial is ready; it just needs a card on file. You won’t be charged until the trial ends, and you can cancel anytime before then.
      </p>
      <Button className="mt-7 rounded-full px-6" disabled={busy} onClick={add}>
        {busy ? <LoaderCircle className="animate-spin" /> : <Lock />} Add card securely
      </Button>
      <p className="mt-3 text-[12px] text-muted-foreground">Saved by Stripe; Renom never sees your card number.</p>
    </div>
  );
}
