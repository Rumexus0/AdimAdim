import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";

export const maxDuration = 60;

export async function POST(req: NextRequest) {
  const { headers } = await getBackendHeaders(req.headers);
  const payload = await req.text();
  const upstream = await fetch(`${BACKEND_URL}/v1/solve`, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: payload,
  });
  if (!upstream.ok || !upstream.body) {
    return new NextResponse(await upstream.text(), {
      status: upstream.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  return new NextResponse(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
