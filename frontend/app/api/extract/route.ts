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
  const body = await readBoundedBody(req, 64 * 1024);
  if (!body.ok) return body.res;

  const mockHint = process.env.NODE_ENV !== "production" ? req.headers.get("x-mock-hint") : null;
  const upstream = await fetch(`${BACKEND_URL}/v1/extract`, {
    method: "POST",
    headers: {
      ...headers,
      "Content-Type": "application/json",
      ...(mockHint ? { "X-Mock-Hint": mockHint } : {}),
    },
    body: body.text,
  });
  return new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}
