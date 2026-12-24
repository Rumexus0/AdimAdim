import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";

export async function GET(req: NextRequest, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  const { headers } = await getBackendHeaders(req.headers);
  const qs = req.nextUrl.search || "";
  const upstream = await fetch(`${BACKEND_URL}/v1/uploads/${encodeURIComponent(id)}/preview${qs}`, { headers });
  if (!upstream.ok) {
    return new NextResponse(await upstream.text(), { status: upstream.status });
  }
  const buf = await upstream.arrayBuffer();
  return new NextResponse(buf, {
    status: 200,
    headers: {
      "Content-Type": "image/png",
      "Cache-Control": "private, max-age=300",
    },
  });
}
