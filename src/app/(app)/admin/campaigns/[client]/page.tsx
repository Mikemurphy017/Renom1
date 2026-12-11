import { ClientCampaigns } from "@/components/admin/client-campaigns";

export const metadata = { title: "Client campaigns" };

export default async function ClientCampaignsPage({ params }: { params: Promise<{ client: string }> }) {
  return <ClientCampaigns id={(await params).client} />;
}
