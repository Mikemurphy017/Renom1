import { serveObject } from "@/lib/storage/objects";
import { uploadKey } from "@/lib/video/storage";
import { isReelId, sourceTokenOk, sourceUploadFor } from "@/lib/reel/server";

export const dynamic = "force-dynamic";

/** The take for one finish job, for the reel worker only: needs the job's signed token, and only while the job is running. */
export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!isReelId(id) || !sourceTokenOk(id, new URL(request.url).searchParams.get("t"))) return Response.json({ error: "Not found" }, { status: 404 });
  const rec = await sourceUploadFor(id);
  if (!rec) return Response.json({ error: "Not found" }, { status: 404 });
  return serveObject(request, uploadKey(rec), "private, no-store");
}
