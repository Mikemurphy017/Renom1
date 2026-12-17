import { NextResponse } from "next/server";
import { currentUser } from "@/lib/auth/server";
import { checkoutUrl, billingFail } from "@/lib/billing/server";
import { SALE_PLAN } from "@/lib/pricing";

export const dynamic = "force-dynamic";

/** The Stripe Payment Link for the plan on sale (card and trial are set on the link), tagged with this account. Body: { interval }; monthly unless "year". */
export async function POST(request: Request) {
  const user = await currentUser(request);
  if (!user) return NextResponse.json({ ok: false, error: "Sign in first." }, { status: 401 });
  const b = (await request.json().catch(() => ({}))) as { interval?: string };
  try {
    const url = await checkoutUrl(user, SALE_PLAN, b.interval === "year" ? "year" : "month");
    return NextResponse.json({ ok: true, url });
  } catch (e) {
    return billingFail(e);
  }
}
