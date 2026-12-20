"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { NAV, isNavActive } from "./nav";

/** Phones and tablets: the five main sections along the bottom (Approvals is in the account menu). */
export function TabBar() {
  const pathname = usePathname();
  return (
    <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-card/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl lg:hidden" aria-label="Main">
      <div className="mx-auto flex max-w-lg items-stretch px-1">
        {NAV.filter((n) => n.href !== "/approve").map((n) => {
          const active = isNavActive(n.href, pathname);
          return (
            <Link
              key={n.href}
              href={n.href}
              aria-current={active ? "page" : undefined}
              className={cn("relative flex flex-1 flex-col items-center gap-1 pt-2.5 pb-2 text-[11px]", active ? "font-semibold text-foreground" : "text-muted-foreground")}
            >
              {active && <span className="absolute top-0 h-[3px] w-8 rounded-b-full bg-primary" aria-hidden />}
              <n.icon className="size-[22px]" strokeWidth={active ? 2.1 : 1.7} />
              {n.short}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
