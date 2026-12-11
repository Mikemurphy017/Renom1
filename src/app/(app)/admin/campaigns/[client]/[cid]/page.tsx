import { CampaignEditor } from "@/components/admin/campaign-editor";

export const metadata = { title: "Campaign" };

export default async function CampaignPage({ params }: { params: Promise<{ client: string; cid: string }> }) {
  const { client, cid } = await params;
  return <CampaignEditor clientId={client} campaignId={cid} />;
}
