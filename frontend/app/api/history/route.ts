import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";

export async function GET(req: NextRequest) {
  const { headers } = await getBackendHeaders(req.headers);
  const qs = req.nextUrl.searchParams.toString();
  const upstream = await fetch(`${BACKEND_URL}/v1/history${qs ? `?${qs}` : ""}`, { headers });
  return new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}
