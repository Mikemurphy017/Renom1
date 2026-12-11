"use client";

import * as React from "react";
import Link from "next/link";
import { KeyRound, LoaderCircle, Megaphone, PencilLine, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PageHeader } from "@/components/shared/page";
import { relativeTime } from "@/lib/utils";
import { CredentialsCard, type Credentials } from "./client-setup";
import { ViewAsButton } from "./view-as-button";

interface Row {
  id: string;
  email: string;
  name: string;
  firm: string;
  admin: boolean;
  disabled?: boolean;
  lastSignInAt?: string;
  onboarded: boolean;
  videos: number;
  grantedPlan: "starter" | "pro" | null;
  /** Features they get now (granted, subscribed, or Pro when no plan is needed). */
  tier: "starter" | "pro" | null;
}

/** Everyone who isn't an admin: set up their workspace, or hand them a new sign-in. */
export function ClientsList() {
  const [rows, setRows] = React.useState<Row[] | null>(null);
  const [busy, setBusy] = React.useState<string | null>(null);
  const [creds, setCreds] = React.useState<Credentials | null>(null);

  React.useEffect(() => {
    fetch("/api/admin", { cache: "no-store" })
      .then((r) => r.json())
      .then((j) => setRows((j.users as Row[]).filter((u) => !u.admin)))
      .catch(() => toast.error("Couldn’t load clients"));
  }, []);

  const setPlan = async (u: Row, plan: "starter" | "pro" | null) => {
    setBusy(u.id);
    try {
      const res = await fetch(`/api/admin/users/${u.id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "plan", plan }) });
      const j = await res.json();
      if (!res.ok || !j.ok) throw new Error(j.error || "Couldn’t change the plan.");
      setRows((rs) => rs && rs.map((r) => (r.id === u.id ? { ...r, grantedPlan: plan, tier: plan ?? r.tier } : r)));
      toast.success(plan ? `${u.name || u.email} now has ${plan === "pro" ? "Pro" : "Starter"}` : `${u.name || u.email} is back on their subscription`);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const newPassword = async (u: Row) => {
    // Only a password's hash is kept, so the message comes with a fresh temporary password.
    if (u.lastSignInAt && !window.confirm(`Get a new sign-in message for ${u.email}?\n\nIt comes with a new temporary password: their current password stops working and they’re signed out.`)) return;
    setBusy(u.id);
    try {
      const res = await fetch(`/api/admin/users/${u.id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: "password" }) });
      const j = await res.json();
      if (!res.ok || !j.ok) throw new Error(j.error || "Couldn’t make a new password.");
      setCreds({ name: u.name, email: u.email, password: j.password, signInUrl: j.signInUrl });
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Clients"
        description="Set up a client’s workspace for them and hand over their sign-in."
        actions={
          <Button asChild className="rounded-full">
            <Link href="/admin/clients/new"><UserPlus /> Set up a client</Link>
          </Button>
        }
      />
      {!rows ? (
        <div className="flex items-center gap-2 py-10 text-[14px] text-muted-foreground"><LoaderCircle className="size-4 animate-spin" /> Loading…</div>
      ) : !rows.length ? (
        <div className="rounded-2xl border border-dashed border-border p-10 text-center">
          <p className="font-serif text-xl">No clients yet</p>
          <p className="mt-1 text-[14px] text-muted-foreground">Set up your first client’s workspace, then copy their sign-in details to send them.</p>
          <Button asChild className="mt-5 rounded-full"><Link href="/admin/clients/new"><UserPlus /> Set up a client</Link></Button>
        </div>
      ) : (
        <div className="divide-y divide-border overflow-hidden rounded-2xl border border-border bg-card shadow-soft">
          {rows.map((u) => (
            <div key={u.id} className="flex flex-wrap items-center gap-3 px-4 py-3.5 sm:px-5">
              <div className="min-w-0 flex-1">
                <div className="truncate text-[14px] font-medium">{u.name || u.email}{u.disabled && <span className="ml-2 text-[12px] font-normal text-destructive">Disabled</span>}</div>
                <div className="truncate text-[12px] text-muted-foreground">
                  {u.email}{u.firm ? ` · ${u.firm}` : ""} · {u.lastSignInAt ? `signed in ${relativeTime(u.lastSignInAt)}` : "hasn’t signed in yet"} · {u.videos} video{u.videos === 1 ? "" : "s"}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <label className="flex items-center gap-1.5 text-[12px] text-muted-foreground">
                  Plan
                  <select
                    value={u.grantedPlan ?? ""}
                    disabled={busy === u.id}
                    onChange={(e) => void setPlan(u, (e.target.value || null) as "starter" | "pro" | null)}
                    className="h-8 cursor-pointer rounded-full border border-border bg-card px-2.5 text-[12px] font-medium text-foreground"
                    aria-label={`Plan for ${u.email}`}
                  >
                    <option value="pro">Pro</option>
                    <option value="starter">Starter</option>
                    <option value="">Their subscription{!u.grantedPlan && u.tier ? ` (${u.tier === "pro" ? "Pro" : "Starter"})` : !u.grantedPlan ? " (none)" : ""}</option>
                  </select>
                </label>
                {!u.disabled && <ViewAsButton clientId={u.id} />}
                <Button asChild size="sm" variant="ghost" className="rounded-full">
                  <Link href={`/admin/campaigns/${u.id}`}><Megaphone /> Campaigns</Link>
                </Button>
                <Button asChild size="sm" variant="outline" className="rounded-full">
                  <Link href={`/admin/clients/${u.id}`}><PencilLine /> {u.onboarded ? "Edit workspace" : "Set up workspace"}</Link>
                </Button>
                <Button size="sm" variant="ghost" className="rounded-full" disabled={busy === u.id} onClick={() => newPassword(u)}>
                  {busy === u.id ? <LoaderCircle className="animate-spin" /> : <KeyRound />} Copy sign-in message
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}
      <Dialog open={!!creds} onOpenChange={(o) => !o && setCreds(null)}>
        <DialogContent className="sm:max-w-[620px]">
          <DialogHeader><DialogTitle className="sr-only">New sign-in details</DialogTitle></DialogHeader>
          {creds && <CredentialsCard creds={creds} title="Sign-in message ready" onDone={() => setCreds(null)} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
