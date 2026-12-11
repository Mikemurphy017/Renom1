import { ClientViewNotice } from "@/components/layout/client-view-notice";

export const metadata = { title: "Set up your studio" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <ClientViewNotice />
      {children}
    </>
  );
}
