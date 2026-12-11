"use client";

import * as React from "react";
import Link from "next/link";
import { CalendarRange, LoaderCircle, Megaphone, Plus, Search } from "lucide-react";
import { toast } from "sonner";
import { useRouter } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/shared/page";
import { relativeTime } from "@/lib/utils";
import { ViewAsButton } from "./view-as-button";

interface CampaignRow {
  id: string;
  name: string;
  status: "draft" | "published";
  startDate: string;
  endDate: string;
  items: number;
  updatedAt: string;
}
interface ClientRow {
  id: string;
  email: string;
  name: string;
  firm: string;
  onboarded: boolean;
  disabled: boolean;
  lastSignInAt: string | null;
  campaigns: CampaignRow[];
}

export const fmtDay = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" });

/** Admins: every client, their dashboard one click away, and the campaigns being built for them. */
export function CampaignsOverview() {
  const router = useRouter();
  const [rows, setRows] = React.useState<ClientRow[] | null>(null);
  const [q, setQ] = React.useState("");
  const [busy, setBusy] = React.useState<string | null>(null);

  React.useEffect(() => {
    fetch("/api/admin/campaigns", { cache: "no-store" })
      .then((r) => r.json())
      .then((j) => (j.ok ? setRows(j.clients) : Promise.reject(new Error(j.error))))
      .catch(() => toast.error("Couldn’t load clients"));
  }, []);

  const start = async (c: ClientRow) => {
    setBusy(c.id);
    try {
      const res = await fetch(`/api/admin/clients/${c.id}/campaigns`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      const j = await res.json();
      if (!res.ok || !j.ok) throw new Error(j.error || "Couldn’t start a campaign.");
      router.push(`/admin/campaigns/${c.id}/${j.campaign.id}`);
    } catch (e) {
      toast.error((e as Error).message);
      setBusy(null);
    }
  };

  const shown = (rows ?? []).filter((c) => !q.trim() || `${c.name} ${c.email} ${c.firm}`.toLowerCase().includes(q.trim().toLowerCase()));
  const live = (rows ?? []).reduce((n, c) => n + c.campaigns.filter((x) => x.status === "published").length, 0);
  const drafts = (rows ?? []).reduce((n, c) => n + c.campaigns.filter((x) => x.status === "draft").length, 0);

  return (
    <div>
      <PageHeader title="Client dashboards & campaigns" description="Open any client’s dashboard to work in it as them, or plan a content campaign that lands on their calendar." />
      {rows && (
        <div className="mb-6 grid grid-cols-3 gap-3">
          {[
            { label: "Clients", value: rows.length },
            { label: "Live campaigns", value: live },
            { label: "Drafts", value: drafts },
          ].map((s) => (
            <div key={s.label} className="rounded-2xl border border-border bg-card p-4 shadow-soft">
              <div className="text-[12px] text-muted-foreground">{s.label}</div>
              <div className="mt-1 font-serif text-2xl tnum">{s.value}</div>
            </div>
          ))}
        </div>
      )}
      {rows && rows.length > 4 && (
        <div className="relative mb-4 max-w-sm">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a client" className="rounded-full pl-9" aria-label="Find a client" />
        </div>
      )}
      {!rows ? (
        <div className="flex items-center gap-2 py-10 text-[14px] text-muted-foreground"><LoaderCircle className="size-4 animate-spin" /> Loading…</div>
      ) : !rows.length ? (
        <div className="rounded-2xl border border-dashed border-border p-10 text-center">
          <p className="font-serif text-xl">No clients yet</p>
          <p className="mt-1 text-[14px] text-muted-foreground">Set up a client first, then build their campaigns here.</p>
          <Button asChild className="mt-5 rounded-full"><Link href="/admin/clients/new"><Plus /> Set up a client</Link></Button>
        </div>
      ) : (
        <div className="space-y-3">
          {shown.map((c) => (
            <div key={c.id} className="rounded-2xl border border-border bg-card p-4 shadow-soft sm:p-5">
              <div className="flex flex-wrap items-start gap-3">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[15px] font-medium">
                    {c.name || c.email}
                    {c.disabled && <span className="ml-2 text-[12px] font-normal text-destructive">Disabled</span>}
                    {!c.onboarded && <span className="ml-2 text-[12px] font-normal text-muted-foreground">Workspace not set up</span>}
                  </div>
                  <div className="truncate text-[12px] text-muted-foreground">{c.email}{c.firm ? ` · ${c.firm}` : ""} · {c.lastSignInAt ? `signed in ${relativeTime(c.lastSignInAt)}` : "hasn’t signed in yet"}</div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {!c.disabled && <ViewAsButton clientId={c.id} />}
                  <Button size="sm" variant="ghost" className="rounded-full" asChild><Link href={`/admin/campaigns/${c.id}`}><Megaphone /> Campaigns</Link></Button>
                  <Button size="sm" className="rounded-full" disabled={busy === c.id || !c.onboarded} title={c.onboarded ? undefined : "Set up their workspace first"} onClick={() => start(c)}>
                    {busy === c.id ? <LoaderCircle className="animate-spin" /> : <Plus />} New campaign
                  </Button>
                </div>
              </div>
              {c.campaigns.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {c.campaigns.slice(0, 6).map((x) => (
                    <Link key={x.id} href={`/admin/campaigns/${c.id}/${x.id}`} className="flex items-center gap-2 rounded-full border border-border px-3 py-1 text-[12px] hover:bg-secondary">
                      <CalendarRange className="size-3.5 text-muted-foreground" />
                      <span className="max-w-[220px] truncate font-medium">{x.name}</span>
                      <span className="text-muted-foreground">{fmtDay(x.startDate)}–{fmtDay(x.endDate)} · {x.items}</span>
                      <Badge variant={x.status === "published" ? "success" : "outline"} className="px-1.5 py-0 text-[10px]">{x.status === "published" ? "Live" : "Draft"}</Badge>
                    </Link>
                  ))}
                  {c.campaigns.length > 6 && <Link href={`/admin/campaigns/${c.id}`} className="px-2 py-1 text-[12px] text-muted-foreground underline">+{c.campaigns.length - 6} more</Link>}
                </div>
              )}
            </div>
          ))}
          {!shown.length && <p className="py-6 text-[14px] text-muted-foreground">No client matches “{q}”.</p>}
        </div>
      )}
    </div>
  );
}
