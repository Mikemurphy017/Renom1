import { House, CalendarDays, Video, ChartNoAxesColumn, Share2, ShieldCheck } from "lucide-react";

/**
 * The app's main sections. `short` is the phone tab label. Approvals (or Archive, when
 * approval is off) sits in the desktop sidebar and the phone account menu, not the tab bar.
 */
export const NAV = [
  { href: "/", label: "Home", short: "Home", icon: House },
  { href: "/videos", label: "Videos", short: "Videos", icon: Video },
  { href: "/posts", label: "Social posts", short: "Posts", icon: Share2 },
  { href: "/plan", label: "Content calendar", short: "Calendar", icon: CalendarDays },
  { href: "/analyze", label: "Results", short: "Results", icon: ChartNoAxesColumn },
  { href: "/approve", label: "Approvals", short: "Approvals", icon: ShieldCheck },
] as const;

export type NavItem = (typeof NAV)[number];

/** Where a path belongs in NAV (the studio is part of Videos). */
export function isNavActive(href: string, pathname: string) {
  if (href === "/") return pathname === "/";
  return pathname.startsWith(href) || (href === "/videos" && pathname.startsWith("/studio"));
}

/** The label to show for a section (Approvals reads Archive when approval is off). */
export const navLabel = (n: NavItem, requireApproval: boolean, short = false) => (n.href === "/approve" && !requireApproval ? "Archive" : short ? n.short : n.label);
