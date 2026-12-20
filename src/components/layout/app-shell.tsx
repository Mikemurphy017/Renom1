"use client";

import { AutopilotSync } from "@/components/plan/autopilot-sync";
import { TrialBanner } from "@/components/guide/guide";
import * as React from "react";
import Link from "next/link";
import { Eye } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useStore } from "@/lib/store";
import { usePostingSync } from "@/lib/posting/use-posting";
import { Navbar, Sidebar, SIDEBAR_W } from "./navbar";
import { TabBar } from "./tab-bar";
import { CommandPalette } from "./command-palette";
import { NewVideoDialog } from "./new-video-dialog";
import { ShellContext } from "./shell-context";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

/** While the studio loads: the page's outline instead of a blank screen. */
function ShellSkeleton() {
  return (
    <div className="mx-auto w-full max-w-[1200px] space-y-6 px-4 pt-10 sm:px-8" aria-busy="true" aria-label="Loading">
      <Skeleton className="h-10 w-56 rounded-lg" />
      <Skeleton className="h-4 w-80 max-w-full" />
      <div className="grid gap-5 pt-4 sm:grid-cols-2 lg:grid-cols-3">
        {[0, 1, 2].map((i) => <Skeleton key={i} className="h-48 rounded-2xl" />)}
      </div>
    </div>
  );
}

/** Shown while the advisor is still on the temporary password the admin gave them. */
function TempPasswordBanner() {
  const [done, setDone] = React.useState(false);
  React.useEffect(() => {
    const on = () => setDone(true);
    window.addEventListener("renom:password-set", on);
    return () => window.removeEventListener("renom:password-set", on);
  }, []);
  if (done) return null;
  return (
    <div className="border-b border-primary/20 bg-brass-soft px-4 py-2.5 text-center text-[13px]">
      You’re signed in with a temporary password.{" "}
      <Link href="/settings#account" className="font-medium text-primary underline underline-offset-2">Choose your own password</Link>
    </div>
  );
}

/** An admin is looking at a client's dashboard: say whose, and how to get back. */
export function ClientViewBanner({ name, email }: { name: string; email: string }) {
  const { leaveClientView, saveState } = useStore();
  const [leaving, setLeaving] = React.useState(false);
  return (
    <div className="relative z-50 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-[#0B1F3A] px-4 py-2 text-center text-[13px] text-white">
      <Eye className="size-4 shrink-0 text-[#D2B07A]" aria-hidden />
      <span>
        You’re viewing <strong className="font-semibold">{name || email}</strong>’s dashboard as an admin. Changes save to their account
        {saveState === "saving" ? " (saving…)" : saveState === "error" ? " (last save failed)" : ""}.
      </span>
      <button
        type="button"
        disabled={leaving}
        onClick={() => {
          setLeaving(true);
          void leaveClientView();
        }}
        className="rounded-full bg-white/15 px-3 py-0.5 font-medium hover:bg-white/25 disabled:opacity-60"
      >
        {leaving ? "Leaving…" : "Back to admin"}
      </button>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  // The studio has its own controls along the bottom on phones.
  const inStudio = pathname.startsWith("/studio");
  const { hydrated, onboarded, account, profile, updateProfile } = useStore();
  // Reminders go out on the advisor's record day in their own time zone.
  React.useEffect(() => {
    if (!hydrated || !account) return;
    let tz = "";
    try {
      tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    } catch {
      return;
    }
    if (tz && profile.timezone !== tz) updateProfile({ timezone: tz });
  }, [hydrated, account, profile.timezone, updateProfile]);
  usePostingSync();
  const [palette, setPalette] = React.useState(false);
  const [newVideo, setNewVideo] = React.useState(false);

  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // A plan first (card at sign-up, or after a trial or plan ends), then setup, then the studio.
  const onBilling = pathname.startsWith("/billing");
  // An admin viewing a client's dashboard sees it even when the client has no plan.
  const needsPlan = hydrated && !account?.viewedBy && !!account?.billing?.required && !account.billing.active && !onBilling && !pathname.startsWith("/admin");
  // First run: send people to setup before anything else (the admin dashboard and billing excepted).
  const needsSetup = hydrated && !needsPlan && !onboarded && !account?.viewedBy && !pathname.startsWith("/admin") && !onBilling;
  React.useEffect(() => {
    if (needsPlan) router.replace("/billing");
    else if (needsSetup) router.replace("/welcome");
  }, [needsPlan, needsSetup, router]);

  // The app's own type and colours (globals.css, body.app-ui); on <body> so dialogs and menus get them too.
  React.useEffect(() => {
    document.body.classList.add("app-ui");
    return () => document.body.classList.remove("app-ui");
  }, []);

  const ctx = React.useMemo(() => ({ openPalette: () => setPalette(true), openNewVideo: () => setNewVideo(true) }), []);

  return (
    <ShellContext.Provider value={ctx}>
      <Sidebar />
      <div className={cn("flex min-h-screen flex-col", SIDEBAR_W)}>
        {/* In the studio, phones get the studio header only. */}
        {account?.viewedBy && <ClientViewBanner name={account.name} email={account.email} />}
        <Navbar className={cn(inStudio && "hidden md:block")} />
        {account?.tempPassword && !account.viewedBy && <TempPasswordBanner />}
        {!inStudio && <TrialBanner />}
        <main className={cn("flex-1", !inStudio && "pb-[calc(5rem+env(safe-area-inset-bottom))] lg:pb-0")}>{hydrated && !needsSetup && !needsPlan ? children : <ShellSkeleton />}</main>
      </div>
      {!inStudio && <TabBar />}
      <CommandPalette open={palette} onOpenChange={setPalette} onNewVideo={() => setNewVideo(true)} />
      <NewVideoDialog open={newVideo} onOpenChange={setNewVideo} />
      {hydrated && <AutopilotSync />}
    </ShellContext.Provider>
  );
}
