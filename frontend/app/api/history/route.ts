import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import { enforceEdgeRateLimit } from "@/lib/security";

export async function GET(req: NextRequest) {
  const { headers, user } = await getBackendHeaders(req.headers);
  const rateErr = enforceEdgeRateLimit(req, "general", user?.id);
  if (rateErr) return rateErr;
  const qs = req.nextUrl.searchParams.toString();
  const upstream = await fetch(`${BACKEND_URL}/v1/history${qs ? `?${qs}` : ""}`, { headers });
  return new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}
