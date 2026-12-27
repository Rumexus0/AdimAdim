import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import { enforceEdgeRateLimit } from "@/lib/security";

export async function GET(req: NextRequest, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  const { headers, user } = await getBackendHeaders(req.headers);
  const rateErr = enforceEdgeRateLimit(req, "general", user?.id);
  if (rateErr) return rateErr;

  const outParams = new URLSearchParams();
  const crop = req.nextUrl.searchParams.get("crop");
  if (crop && /^\d{1,5},\d{1,5},\d{1,5},\d{1,5}$/.test(crop)) {
    outParams.set("crop", crop);
  }
  const rotation = req.nextUrl.searchParams.get("rotation");
  if (rotation && /^(0|90|180|270)$/.test(rotation)) {
    outParams.set("rotation", rotation);
  }
  const qs = outParams.toString();
  const upstream = await fetch(`${BACKEND_URL}/v1/uploads/${encodeURIComponent(id)}/preview${qs ? `?${qs}` : ""}`, { headers });
  if (!upstream.ok) {
    return new NextResponse(await upstream.text(), {
      status: upstream.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  const buf = await upstream.arrayBuffer();
  return new NextResponse(buf, {
    status: 200,
    headers: {
      "Content-Type": "image/png",
      "Cache-Control": "private, max-age=300",
      "X-Content-Type-Options": "nosniff",
      "Content-Security-Policy": "default-src 'none'",
    },
  });
}
