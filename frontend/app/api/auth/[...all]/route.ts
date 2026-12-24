import { toNextJsHandler } from "better-auth/next-js";
import { NextRequest } from "next/server";
import { auth, ensureAuthSchema } from "@/lib/auth";
import { assertSameOrigin, enforceEdgeRateLimit } from "@/lib/security";

const handler = toNextJsHandler(auth);

export async function GET(req: NextRequest) {
  // Skip cold-start DDL checks on read-only get-session calls; run only on OAuth callbacks
  if (!req.nextUrl.pathname.endsWith("/get-session")) {
    await ensureAuthSchema();
  }
  return handler.GET(req);
}

export async function POST(req: NextRequest) {
  const csrfErr = assertSameOrigin(req);
  if (csrfErr) return csrfErr;
  const rateErr = enforceEdgeRateLimit(req, "auth");
  if (rateErr) return rateErr;

  if (!req.nextUrl.pathname.endsWith("/sign-out")) {
    await ensureAuthSchema();
  }
  return handler.POST(req);
}
