"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, CalendarCheck, CalendarX, ChevronDown, Clapperboard, LoaderCircle, Plus, Save, Sparkles, Trash2, Type } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { PageHeader } from "@/components/shared/page";
import { ANGLE_LABELS } from "@/lib/ai/angles";
import { campaignSlots, endDate, LIMITS, newId, type Campaign, type CampaignItem } from "@/lib/campaigns";
import { addDays, parseYmd, startOfWeek, ymd } from "@/lib/plan";
import { cn } from "@/lib/utils";
import { fmtDay } from "./campaigns-overview";
import { ViewAsButton } from "./view-as-button";

function Field({ label, hint, children, className }: { label: string; hint?: string; children: React.ReactNode; className?: string }) {
  return (
    <label className={cn("block", className)}>
      <span className="mb-1.5 flex items-baseline justify-between gap-3 text-[13px] font-medium">
        {label}
        {hint && <span className="text-[12px] font-normal text-muted-foreground">{hint}</span>}
      </span>
      {children}
    </label>
  );
}

function Toggle<T extends string>({ value, options, onChange, label }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <ToggleGroup type="single" value={value} onValueChange={(v) => v && onChange(v as T)} className="w-full" aria-label={label}>
      {options.map((o) => <ToggleGroupItem key={o.value} value={o.value} className="flex-1 text-[13px]">{o.label}</ToggleGroupItem>)}
    </ToggleGroup>
  );
}

const num = (v: string, lo: number, hi: number) => Math.min(hi, Math.max(lo, Math.round(Number(v) || 0)));

/** One piece of the campaign, editable in place. */
function ItemRow({ item, onChange, onRemove }: { item: CampaignItem; onChange: (p: Partial<CampaignItem>) => void; onRemove: () => void }) {
  const [open, setOpen] = React.useState(false);
  return (
    <div className="px-4 py-3 sm:px-5">
      <div className="flex flex-wrap items-center gap-2">
        <Input type="date" value={item.date} onChange={(e) => e.target.value && onChange({ date: e.target.value })} className="h-9 w-[150px] shrink-0" aria-label="Date" />
        <button
          type="button"
          onClick={() => onChange({ kind: item.kind === "video" ? "post" : "video" })}
          className={cn("flex h-9 shrink-0 items-center gap-1.5 rounded-full border px-3 text-[12px] font-medium", item.kind === "video" ? "border-primary/30 bg-brass-soft text-[#7d6238] dark:text-primary" : "border-border bg-secondary")}
          title="Switch between video and post"
        >
          {item.kind === "video" ? <Clapperboard className="size-3.5" /> : <Type className="size-3.5" />} {item.kind === "video" ? "Video" : "Post"}
        </button>
        <Input value={item.title} maxLength={LIMITS.title} onChange={(e) => onChange({ title: e.target.value })} className="h-9 min-w-[200px] flex-1" placeholder="Title" aria-label="Title" />
        <Button size="icon" variant="ghost" className="size-9 rounded-full" onClick={() => setOpen((o) => !o)} aria-label={open ? "Hide details" : "Show details"}>
          <ChevronDown className={cn("transition-transform", open && "rotate-180")} />
        </Button>
        <Button size="icon" variant="ghost" className="size-9 rounded-full text-muted-foreground hover:text-destructive" onClick={onRemove} aria-label="Remove"><Trash2 /></Button>
      </div>
      {!open && (item.angle || item.why) && <p className="mt-1 truncate pl-1 text-[12px] text-muted-foreground">{[item.subject, item.angle].filter(Boolean).join(" · ")}{item.why ? ` — ${item.why}` : ""}</p>}
      {open && (
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Field label="Subject"><Input value={item.subject ?? ""} onChange={(e) => onChange({ subject: e.target.value })} placeholder="Roth conversions" /></Field>
          <Field label="Angle">
            <Input list="campaign-angles" value={item.angle ?? ""} onChange={(e) => onChange({ angle: e.target.value })} placeholder="Pick or type an angle" />
          </Field>
          {item.kind === "video" ? (
            <Field label="Format"><Toggle value={item.format ?? "short"} label="Format" options={[{ value: "short", label: "Short" }, { value: "long", label: "Long" }]} onChange={(format) => onChange({ format })} /></Field>
          ) : (
            <Field label="Post"><Toggle value={item.postKind ?? "image"} label="Post kind" options={[{ value: "image", label: "Image" }, { value: "text", label: "Text" }]} onChange={(postKind) => onChange({ postKind })} /></Field>
          )}
          <Field label="Outline" hint="One beat per line" className="sm:col-span-2">
            <Textarea rows={4} value={(item.outline ?? []).join("\n")} onChange={(e) => onChange({ outline: e.target.value.split("\n").slice(0, 8) })} />
          </Field>
          {item.why && <p className="text-[12px] text-muted-foreground sm:col-span-2">Why it lands: {item.why}</p>}
        </div>
      )}
    </div>
  );
}

/** Builds one content campaign for one client: settings, the drafted pieces, and publishing to their calendar. */
export function CampaignEditor({ clientId, campaignId }: { clientId: string; campaignId: string }) {
  const router = useRouter();
  const url = `/api/admin/clients/${clientId}/campaigns/${campaignId}`;
  const [client, setClient] = React.useState<{ name: string; email: string } | null>(null);
  const [c, setC] = React.useState<Campaign | null>(null);
  const [progress, setProgress] = React.useState<{ onCalendar: number; started: number } | null>(null);
  const [writer, setWriter] = React.useState(true);
  const [dirty, setDirty] = React.useState(false);
  const [busy, setBusy] = React.useState<null | "save" | "draft" | "publish" | "unpublish" | "delete">(null);
  const [error, setError] = React.useState("");

  React.useEffect(() => {
    fetch(url, { cache: "no-store" })
      .then((r) => r.json())
      .then((j) => {
        if (!j.ok) return setError(j.error || "Couldn’t load the campaign.");
        setClient(j.client);
        setC(j.campaign);
        setProgress(j.progress);
        setWriter(j.writer);
      })
      .catch(() => setError("Couldn’t load the campaign."));
  }, [url]);

  // Don't lose edits to a stray click away.
  React.useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  if (error) return <p className="py-10 text-[14px] text-destructive">{error}</p>;
  if (!c || !client) return <div className="flex items-center gap-2 py-10 text-[14px] text-muted-foreground"><LoaderCircle className="size-4 animate-spin" /> Loading…</div>;

  const who = client.name || client.email;
  const set = (patch: Partial<Campaign>) => {
    setC((x) => (x ? { ...x, ...patch } : x));
    setDirty(true);
  };
  const setItem = (id: string, patch: Partial<CampaignItem>) => set({ items: c.items.map((i) => (i.id === id ? { ...i, ...patch } : i)) });

  const call = async (method: "PUT" | "POST" | "DELETE", body?: unknown) => {
    const res = await fetch(url, { method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
    const j = await res.json().catch(() => ({}));
    if (!res.ok || !j.ok) throw new Error(j.error || "That didn’t work. Please try again.");
    return j;
  };
  const save = async () => {
    const j = await call("PUT", c);
    setC(j.campaign);
    setDirty(false);
    return j.campaign as Campaign;
  };
  const run = async (what: NonNullable<typeof busy>, fn: () => Promise<void>) => {
    setBusy(what);
    try {
      await fn();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const slots = campaignSlots(c);
  const draft = () =>
    run("draft", async () => {
      if (c.items.length && !window.confirm(`Replace the ${c.items.length} pieces with a fresh draft?`)) return;
      await save();
      const j = await call("POST", { action: "draft" });
      setC(j.campaign);
      setDirty(false);
      toast.success(`Drafted ${j.campaign.items.length} pieces in ${who}’s voice`);
    });
  const publish = () =>
    run("publish", async () => {
      if (dirty) await save();
      const j = await call("POST", { action: "publish" });
      setC(j.campaign);
      setProgress((p) => ({ onCalendar: j.added + j.kept, started: p?.started ?? 0 }));
      toast.success(`On ${who}’s calendar: ${j.added} piece${j.added === 1 ? "" : "s"}${j.kept ? `, ${j.kept} already started kept as they are` : ""}`);
    });
  const unpublish = () =>
    run("unpublish", async () => {
      if (!window.confirm(`Take this campaign off ${who}’s calendar? Pieces they’ve already started stay.`)) return;
      const j = await call("POST", { action: "unpublish" });
      setC(j.campaign);
      setProgress((p) => (p ? { ...p, onCalendar: p.started } : p));
      toast.success(`Taken off: ${j.removed} piece${j.removed === 1 ? "" : "s"}`);
    });
  const remove = () =>
    run("delete", async () => {
      if (!window.confirm(`Delete “${c.name}”?${c.status === "published" ? " Pieces not yet started come off their calendar too." : ""}`)) return;
      await call("DELETE");
      setDirty(false);
      router.push(`/admin/campaigns/${clientId}`);
    });
  const addPiece = () => {
    const last = c.items[c.items.length - 1]?.date ?? c.startDate;
    set({ items: [...c.items, { id: newId("i"), date: last, kind: "post", title: "", postKind: c.postKind }] });
  };

  // Pieces grouped by week, Monday first.
  const weeks = new Map<string, CampaignItem[]>();
  for (const i of [...c.items].sort((a, b) => a.date.localeCompare(b.date))) {
    const k = ymd(startOfWeek(parseYmd(i.date)));
    weeks.set(k, [...(weeks.get(k) ?? []), i]);
  }
  const videos = c.items.filter((i) => i.kind === "video").length;
  const outside = c.items.filter((i) => i.date < c.startDate || i.date > endDate(c)).length;

  return (
    <div className="pb-24">
      <Link href={`/admin/campaigns/${clientId}`} className="mb-4 inline-flex items-center gap-1.5 text-[13px] text-muted-foreground hover:text-foreground"><ArrowLeft className="size-4" /> {who}’s campaigns</Link>
      <PageHeader
        eyebrow={`Campaign for ${who}`}
        title={c.name || "Untitled campaign"}
        description={`${fmtDay(c.startDate)} – ${fmtDay(endDate(c))} · ${videos} video${videos === 1 ? "" : "s"}, ${c.items.length - videos} post${c.items.length - videos === 1 ? "" : "s"}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={c.status === "published" ? "success" : "outline"}>{c.status === "published" ? "On their calendar" : "Draft"}</Badge>
            <ViewAsButton clientId={clientId} to="/plan" label="See it on their plan" />
          </div>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <section className="h-fit space-y-4 rounded-2xl border border-border bg-card p-5 shadow-soft">
          <Field label="Name"><Input value={c.name} maxLength={120} onChange={(e) => set({ name: e.target.value })} placeholder="Year-end tax moves" /></Field>
          <Field label="Theme" hint="What every piece serves">
            <Textarea rows={3} value={c.theme} onChange={(e) => set({ theme: e.target.value })} placeholder="Tax moves to make before December 31 for tech employees with RSUs" />
          </Field>
          <Field label="Notes for the writer" hint="Optional">
            <Textarea rows={3} value={c.notes} onChange={(e) => set({ notes: e.target.value })} placeholder="Audience, tone, a call to action, anything to avoid" />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Starts"><Input type="date" value={c.startDate} onChange={(e) => e.target.value && set({ startDate: e.target.value })} /></Field>
            <Field label="Weeks"><Input type="number" min={1} max={LIMITS.weeks} value={c.weeks} onChange={(e) => set({ weeks: num(e.target.value, 1, LIMITS.weeks) })} /></Field>
            <Field label="Videos a week"><Input type="number" min={0} max={LIMITS.perWeek} value={c.videosPerWeek} onChange={(e) => set({ videosPerWeek: num(e.target.value, 0, LIMITS.perWeek) })} /></Field>
            <Field label="Posts a week"><Input type="number" min={0} max={LIMITS.perWeek} value={c.postsPerWeek} onChange={(e) => set({ postsPerWeek: num(e.target.value, 0, LIMITS.perWeek) })} /></Field>
          </div>
          <Field label="Videos"><Toggle value={c.format} label="Video format" options={[{ value: "short", label: "Short (vertical)" }, { value: "long", label: "Long" }]} onChange={(format) => set({ format })} /></Field>
          <Field label="Posts"><Toggle value={c.postKind} label="Post kind" options={[{ value: "image", label: "Image" }, { value: "text", label: "Text" }]} onChange={(postKind) => set({ postKind })} /></Field>
          <Field label="Ideas"><Toggle value={c.mode} label="Timing" options={[{ value: "evergreen", label: "Evergreen" }, { value: "timely", label: "Timely" }]} onChange={(mode) => set({ mode })} /></Field>
          <Button className="w-full rounded-full" disabled={!!busy || !writer || !slots.length} onClick={draft} title={!writer ? "Writing isn’t switched on" : undefined}>
            {busy === "draft" ? <LoaderCircle className="animate-spin" /> : <Sparkles />} {busy === "draft" ? `Writing ${slots.length} pieces…` : c.items.length ? "Redraft every piece" : `Draft ${slots.length} pieces`}
          </Button>
          <p className="text-[12px] text-muted-foreground">The writer uses {who}’s profile and voice, steers clear of what they’ve already made, and spreads the pieces across the weeks. Nothing reaches their calendar until you publish.</p>
        </section>

        <section className="min-w-0">
          {!c.items.length ? (
            <div className="rounded-2xl border border-dashed border-border p-10 text-center">
              <p className="font-serif text-xl">No pieces yet</p>
              <p className="mt-1 text-[14px] text-muted-foreground">Set the theme and cadence, then draft them, or add pieces by hand.</p>
              <Button variant="outline" className="mt-5 rounded-full" onClick={addPiece}><Plus /> Add a piece</Button>
            </div>
          ) : (
            <div className="space-y-4">
              {outside > 0 && <p className="rounded-xl bg-warning-soft px-4 py-2 text-[13px]">{outside} piece{outside === 1 ? " is" : "s are"} outside the campaign’s dates. They still publish on the day shown.</p>}
              {[...weeks.entries()].map(([wk, list]) => (
                <div key={wk} className="overflow-hidden rounded-2xl border border-border bg-card shadow-soft">
                  <div className="border-b border-border bg-secondary/40 px-4 py-2 text-[12px] font-medium text-muted-foreground sm:px-5">Week of {fmtDay(wk)} – {fmtDay(ymd(addDays(parseYmd(wk), 6)))}</div>
                  <div className="divide-y divide-border">
                    {list.map((i) => <ItemRow key={i.id} item={i} onChange={(p) => setItem(i.id, p)} onRemove={() => set({ items: c.items.filter((x) => x.id !== i.id) })} />)}
                  </div>
                </div>
              ))}
              <Button variant="outline" className="rounded-full" onClick={addPiece} disabled={c.items.length >= LIMITS.items}><Plus /> Add a piece</Button>
            </div>
          )}
        </section>
      </div>
      <datalist id="campaign-angles">{ANGLE_LABELS.map((a) => <option key={a} value={a} />)}</datalist>

      <div className="sticky bottom-4 z-10 mt-8 flex flex-wrap items-center gap-2 rounded-2xl border border-border bg-card/95 p-3 shadow-lg backdrop-blur">
        <Button variant="ghost" className="rounded-full text-muted-foreground hover:text-destructive" disabled={!!busy} onClick={remove}>{busy === "delete" ? <LoaderCircle className="animate-spin" /> : <Trash2 />} Delete</Button>
        <span className="mr-auto text-[12px] text-muted-foreground">
          {dirty ? "Unsaved changes" : c.status === "published" && progress ? `${progress.started} of ${progress.onCalendar} on their calendar started` : "Saved"}
        </span>
        {c.status === "published" && <Button variant="outline" className="rounded-full" disabled={!!busy} onClick={unpublish}>{busy === "unpublish" ? <LoaderCircle className="animate-spin" /> : <CalendarX />} Take off calendar</Button>}
        <Button variant="outline" className="rounded-full" disabled={!!busy || !dirty} onClick={() => run("save", async () => { await save(); toast.success("Saved"); })}>{busy === "save" ? <LoaderCircle className="animate-spin" /> : <Save />} Save</Button>
        <Button className="rounded-full" disabled={!!busy || !c.items.length || c.items.some((i) => !i.title.trim())} onClick={publish} title={c.items.some((i) => !i.title.trim()) ? "Every piece needs a title" : undefined}>
          {busy === "publish" ? <LoaderCircle className="animate-spin" /> : <CalendarCheck />} {c.status === "published" ? "Update their calendar" : "Publish to their calendar"}
        </Button>
      </div>
    </div>
  );
}
