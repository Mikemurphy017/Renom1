"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, CalendarRange, LoaderCircle, Plus } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/shared/page";
import { endDate, type Campaign } from "@/lib/campaigns";
import { relativeTime } from "@/lib/utils";
import { fmtDay } from "./campaigns-overview";
import { ViewAsButton } from "./view-as-button";

type Row = Campaign & { progress: { onCalendar: number; started: number } };

/** One client's campaigns. */
export function ClientCampaigns({ id }: { id: string }) {
  const router = useRouter();
  const [data, setData] = React.useState<{ client: { id: string; name: string; email: string }; campaigns: Row[] } | null>(null);
  const [error, setError] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  React.useEffect(() => {
    fetch(`/api/admin/clients/${id}/campaigns`, { cache: "no-store" })
      .then((r) => r.json())
      .then((j) => (j.ok ? setData(j) : setError(j.error || "Couldn’t load the campaigns.")))
      .catch(() => setError("Couldn’t load the campaigns."));
  }, [id]);

  const start = async () => {
    setBusy(true);
    try {
      const res = await fetch(`/api/admin/clients/${id}/campaigns`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      const j = await res.json();
      if (!res.ok || !j.ok) throw new Error(j.error || "Couldn’t start a campaign.");
      router.push(`/admin/campaigns/${id}/${j.campaign.id}`);
    } catch (e) {
      toast.error((e as Error).message);
      setBusy(false);
    }
  };

  if (error) return <p className="py-10 text-[14px] text-destructive">{error}</p>;
  if (!data) return <div className="flex items-center gap-2 py-10 text-[14px] text-muted-foreground"><LoaderCircle className="size-4 animate-spin" /> Loading…</div>;
  const who = data.client.name || data.client.email;
  return (
    <div>
      <Link href="/admin/campaigns" className="mb-4 inline-flex items-center gap-1.5 text-[13px] text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" /> All clients</Link>
      <PageHeader
        title={`${who}’s campaigns`}
        description="Plan a run of videos and posts around one theme, then publish it to their content calendar."
        actions={
          <div className="flex flex-wrap gap-2">
            <ViewAsButton clientId={id} to="/plan" label="Open their plan" />
            <Button className="rounded-full" disabled={busy} onClick={start}>{busy ? <LoaderCircle className="animate-spin" /> : <Plus />} New campaign</Button>
          </div>
        }
      />
      {!data.campaigns.length ? (
        <div className="rounded-2xl border border-dashed border-border p-10 text-center">
          <p className="font-serif text-xl">No campaigns yet</p>
          <p className="mt-1 text-[14px] text-muted-foreground">Start one: pick a theme and a cadence, and the writer drafts every piece in {who}’s voice.</p>
        </div>
      ) : (
        <div className="divide-y divide-border overflow-hidden rounded-2xl border border-border bg-card shadow-soft">
          {data.campaigns.map((c) => (
            <Link key={c.id} href={`/admin/campaigns/${id}/${c.id}`} className="flex flex-wrap items-center gap-3 px-4 py-3.5 hover:bg-secondary/50 sm:px-5">
              <CalendarRange className="size-5 shrink-0 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <div className="truncate text-[14px] font-medium">{c.name}</div>
                <div className="truncate text-[12px] text-muted-foreground">
                  {fmtDay(c.startDate)} – {fmtDay(endDate(c))} · {c.items.filter((i) => i.kind === "video").length} videos, {c.items.filter((i) => i.kind === "post").length} posts · edited {relativeTime(c.updatedAt)}
                </div>
              </div>
              {c.status === "published" && <span className="text-[12px] text-muted-foreground">{c.progress.started} of {c.progress.onCalendar} started</span>}
              <Badge variant={c.status === "published" ? "success" : "outline"}>{c.status === "published" ? "On their calendar" : "Draft"}</Badge>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
