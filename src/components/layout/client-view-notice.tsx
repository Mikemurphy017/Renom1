"use client";

import { useStore } from "@/lib/store";
import { ClientViewBanner } from "./app-shell";

/** The "viewing a client's dashboard" bar, for pages outside the app shell. */
export function ClientViewNotice() {
  const { account } = useStore();
  return account?.viewedBy ? <ClientViewBanner name={account.name} email={account.email} /> : null;
}
