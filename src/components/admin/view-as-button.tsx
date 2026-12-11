"use client";

import * as React from "react";
import { LoaderCircle, MonitorSmartphone } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";

/** Opens a client's dashboard: the app reloads as that client, with a banner to come back. */
export function ViewAsButton({ clientId, to = "/", label = "Open dashboard", size = "sm", variant = "outline" }: { clientId: string; to?: string; label?: string; size?: "sm" | "default"; variant?: "outline" | "ghost" | "default" }) {
  const [busy, setBusy] = React.useState(false);
  const open = async () => {
    setBusy(true);
    try {
      const res = await fetch("/api/admin/view-as", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ userId: clientId }) });
      const j = await res.json();
      if (!res.ok || !j.ok) throw new Error(j.error || "Couldn’t open their dashboard.");
      // A full load, so the app's saved studio is the client's from the start.
      window.location.href = to;
    } catch (e) {
      toast.error((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <Button size={size} variant={variant} className="rounded-full" disabled={busy} onClick={open}>
      {busy ? <LoaderCircle className="animate-spin" /> : <MonitorSmartphone />} {label}
    </Button>
  );
}
