"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CircleHelp, Command, CreditCard, LogOut, Moon, Settings, ShieldCheck, Sun, UserRound } from "lucide-react";
import { useTheme } from "next-themes";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { useStore } from "@/lib/store";
import { cn } from "@/lib/utils";
import { Logo } from "./logo";
import { NAV, isNavActive, navLabel } from "./nav";
import { useShell } from "./shell-context";
import { NotificationsBell } from "./notifications";
import { BRAND } from "@/lib/brand";

/** Width of the desktop sidebar; the shell pads the page by the same amount. */
export const SIDEBAR_W = "lg:pl-[248px]";

/** Pages outside NAV that still get a title in the top bar. */
const OTHER_TITLES: [string, string][] = [
  ["/settings", "Settings"],
  ["/help", "Help"],
  ["/billing", "Billing"],
  ["/admin", "Admin"],
];

function pageTitle(pathname: string, requireApproval: boolean) {
  const n = NAV.find((x) => isNavActive(x.href, pathname));
  if (n) return navLabel(n, requireApproval);
  return OTHER_TITLES.find(([p]) => pathname.startsWith(p))?.[1] ?? "";
}

/** Desktop: the navy sidebar with the main sections, Settings at the bottom. */
export function Sidebar() {
  const pathname = usePathname();
  const { reviews, requireApproval } = useStore();
  const waiting = reviews.filter((r) => r.status === "submitted").length;
  const item = (href: string, label: string, Icon: React.ElementType, badge = 0) => {
    const active = href === "/settings" ? pathname.startsWith("/settings") : isNavActive(href, pathname);
    return (
      <Link
        key={href}
        href={href}
        aria-current={active ? "page" : undefined}
        className={cn(
          "flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-[15px] transition-colors",
          active ? "bg-white/[0.08] font-semibold text-white" : "text-[#AAB4C4] hover:bg-white/[0.04] hover:text-white",
        )}
      >
        <Icon className="size-[19px] shrink-0" strokeWidth={1.8} />
        <span className="flex-1">{label}</span>
        {badge > 0 && <span className="flex min-w-5 items-center justify-center rounded-full bg-primary px-1.5 text-[11px] leading-5 font-semibold text-[#14213a] tnum">{badge}</span>}
      </Link>
    );
  };
  return (
    <aside className="fixed inset-y-0 left-0 z-40 hidden w-[248px] flex-col bg-[#13213f] px-4 pt-7 pb-5 lg:flex dark:bg-sidebar" aria-label="Main">
      <Link href="/" aria-label={`${BRAND.name} home`} className="px-3.5">
        <Logo onDark />
      </Link>
      <nav className="mt-9 flex flex-col gap-1">
        {NAV.map((n) => item(n.href, navLabel(n, requireApproval), n.icon, n.href === "/approve" ? waiting : 0))}
      </nav>
      <div className="mt-auto border-t border-white/10 pt-4">{item("/settings", "Settings", Settings)}</div>
    </aside>
  );
}

function AccountMenu({ tone }: { tone: "navy" | "gold" }) {
  const { profile, requireApproval, account, signOut, leaveClientView } = useStore();
  const { openPalette } = useShell();
  const { resolvedTheme, setTheme } = useTheme();
  const name = profile.name || account?.name || "";
  const credential = profile.credentials.split(",")[0]?.trim();
  const monogram = (name || account?.email || "").split(/\s+/).filter(Boolean).map((w) => w[0]!.toUpperCase()).join("").slice(0, 2);
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className={cn(
          "flex size-9 cursor-pointer items-center justify-center rounded-full text-[13px] font-semibold outline-none focus-visible:ring-2 focus-visible:ring-ring/50 lg:size-10",
          tone === "navy" ? "bg-[#13213f] text-[#D2B07A] dark:bg-primary dark:text-[#0b1f3a]" : "bg-gradient-to-br from-[#D2B07A] to-[#B08D57] text-[#13213f]",
        )}
        aria-label="Account"
      >
        {monogram}
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        {/* Not DropdownMenuLabel: its eyebrow style would put the name in small caps. */}
        <div className="min-w-0 px-2 py-1.5">
          {name && <div className="truncate text-[13px] font-medium text-foreground">{name}{credential ? `, ${credential}` : ""}</div>}
          {profile.firm && <div className="truncate text-[12px] font-normal text-muted-foreground">{profile.firm}</div>}
          {account && <div className="truncate text-[12px] font-normal text-muted-foreground">{account.email}</div>}
        </div>
        <DropdownMenuSeparator />
        {/* Phones: Approvals isn't in the tab bar, so it's here. */}
        <DropdownMenuItem asChild className="lg:hidden"><Link href="/approve"><ShieldCheck /> {requireApproval ? "Approvals" : "Archive"}</Link></DropdownMenuItem>
        <DropdownMenuItem asChild><Link href="/settings#voice"><UserRound /> Your voice</Link></DropdownMenuItem>
        <DropdownMenuItem asChild><Link href="/settings"><Settings /> Settings</Link></DropdownMenuItem>
        {account?.billing?.required && !account.viewedBy && <DropdownMenuItem asChild><Link href="/billing"><CreditCard /> Billing</Link></DropdownMenuItem>}
        {account?.admin && <DropdownMenuItem asChild><Link href="/admin"><ShieldCheck /> Admin</Link></DropdownMenuItem>}
        {account?.viewedBy && <DropdownMenuItem onSelect={() => void leaveClientView(`/admin/campaigns/${account.id}`)}><ShieldCheck /> This client’s campaigns</DropdownMenuItem>}
        <DropdownMenuItem onSelect={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}>
          {resolvedTheme === "dark" ? <Sun /> : <Moon />} {resolvedTheme === "dark" ? "Light mode" : "Navy mode"}
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={openPalette}><Command /> Quick jump <span className="ml-auto hidden text-[11px] text-muted-foreground md:inline">⌘K</span></DropdownMenuItem>
        <DropdownMenuSeparator />
        {account?.viewedBy ? (
          <DropdownMenuItem onSelect={() => void leaveClientView()}><LogOut /> Back to admin</DropdownMenuItem>
        ) : (
          <DropdownMenuItem onSelect={() => void signOut()}><LogOut /> Sign out</DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/**
 * The top bar. Desktop: the page's name, then Help and the account menu, on the page colour
 * beside the sidebar. Phones and tablets: a navy bar with the logo (the tab bar is at the bottom).
 */
export function Navbar({ className }: { className?: string }) {
  const pathname = usePathname();
  const { requireApproval } = useStore();
  const title = pageTitle(pathname, requireApproval);
  return (
    <header className={cn("sticky top-0 z-30", className)}>
      {/* Phones and tablets */}
      <div className="bg-[#13213f] pt-[env(safe-area-inset-top)] text-white lg:hidden dark:bg-sidebar">
        <div className="flex h-14 items-center gap-2 px-4 sm:px-6">
          <Link href="/" aria-label={`${BRAND.name} home`} className="mr-auto"><Logo onDark /></Link>
          <span className="[&_button]:text-white/80 [&_button:hover]:bg-white/10 [&_button:hover]:text-white"><NotificationsBell /></span>
          <Link href="/help" aria-label="Help" className="flex size-9 items-center justify-center rounded-full text-white/80 hover:bg-white/10 hover:text-white">
            <CircleHelp className="size-5" strokeWidth={1.8} />
          </Link>
          <AccountMenu tone="gold" />
        </div>
      </div>
      {/* Desktop */}
      <div className="hidden border-b border-border bg-background/85 backdrop-blur-xl lg:block">
        <div className="flex h-16 items-center gap-3 px-10">
          <div className="mr-auto truncate text-[15px] text-muted-foreground">{title}</div>
          <NotificationsBell />
          <Link href="/help" className={cn("rounded-full px-3 py-1.5 text-[15px] font-semibold hover:bg-muted", pathname.startsWith("/help") ? "text-primary" : "text-foreground")}>Help</Link>
          <AccountMenu tone="navy" />
        </div>
      </div>
    </header>
  );
}
