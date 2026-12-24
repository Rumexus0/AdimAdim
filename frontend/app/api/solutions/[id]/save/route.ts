import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import { assertSameOrigin, enforceEdgeRateLimit, readBoundedBody } from "@/lib/security";

export async function PATCH(req: NextRequest, ctx: { params: Promise<{ id: string }> }) {
  const csrfErr = assertSameOrigin(req);
  if (csrfErr) return csrfErr;
  const rateErr = enforceEdgeRateLimit(req, "general");
  if (rateErr) return rateErr;
  const body = await readBoundedBody(req, 4 * 1024);
  if (!body.ok) return body.res;

  const { id } = await ctx.params;
  const { headers } = await getBackendHeaders(req.headers);
  const upstream = await fetch(`${BACKEND_URL}/v1/solutions/${encodeURIComponent(id)}/save`, {
    method: "PATCH",
    headers: { ...headers, "Content-Type": "application/json" },
    body: body.text,
  });
  return new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}
