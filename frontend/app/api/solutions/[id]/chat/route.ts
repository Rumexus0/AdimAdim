import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";

export const maxDuration = 60;

export async function POST(req: NextRequest, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  const { headers } = await getBackendHeaders(req.headers);
  const payload = await req.text();
  const upstream = await fetch(`${BACKEND_URL}/v1/solutions/${encodeURIComponent(id)}/chat`, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: payload,
  });
  if (!upstream.ok || !upstream.body) {
    return new NextResponse(await upstream.text(), { status: upstream.status });
  }
  return new NextResponse(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
    },
  });
}
