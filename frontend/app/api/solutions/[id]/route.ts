import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";

export async function GET(req: NextRequest, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  const { headers } = await getBackendHeaders(req.headers);
  const upstream = await fetch(`${BACKEND_URL}/v1/solutions/${encodeURIComponent(id)}`, { headers });
  return new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}

export async function DELETE(req: NextRequest, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  const { headers } = await getBackendHeaders(req.headers);
  const upstream = await fetch(`${BACKEND_URL}/v1/solutions/${encodeURIComponent(id)}`, {
    method: "DELETE",
    headers,
  });
  return new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}
