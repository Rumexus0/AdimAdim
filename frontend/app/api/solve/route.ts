import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import { assertSameOrigin, enforceEdgeRateLimit, readBoundedBody } from "@/lib/security";

export const maxDuration = 60;

export async function POST(req: NextRequest) {
  const csrfErr = assertSameOrigin(req);
  if (csrfErr) return csrfErr;
  const { headers, user } = await getBackendHeaders(req.headers);
  const rateErr = enforceEdgeRateLimit(req, "heavy", user?.id);
  if (rateErr) return rateErr;
  const body = await readBoundedBody(req, 192 * 1024);
  if (!body.ok) return body.res;

  const upstream = await fetch(`${BACKEND_URL}/v1/solve`, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: body.text,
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
