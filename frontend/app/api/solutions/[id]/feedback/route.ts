import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import { assertSameOrigin, enforceEdgeRateLimit, readBoundedBody } from "@/lib/security";

export async function POST(req: NextRequest, ctx: { params: Promise<{ id: string }> }) {
  const csrfErr = assertSameOrigin(req);
  if (csrfErr) return csrfErr;
  const { headers, user } = await getBackendHeaders(req.headers);
  const rateErr = enforceEdgeRateLimit(req, "general", user?.id);
  if (rateErr) return rateErr;
  const body = await readBoundedBody(req, 16 * 1024);
  if (!body.ok) return body.res;

  const { id } = await ctx.params;
  const upstream = await fetch(`${BACKEND_URL}/v1/solutions/${encodeURIComponent(id)}/feedback`, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: body.text,
  });
  return new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}
