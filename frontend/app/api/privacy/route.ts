import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import { deleteAuthUser } from "@/lib/auth";
import { assertSameOrigin, enforceEdgeRateLimit, readBoundedBody } from "@/lib/security";

export async function GET(req: NextRequest) {
  const { headers, user } = await getBackendHeaders(req.headers);
  const rateErr = enforceEdgeRateLimit(req, "general", user?.id);
  if (rateErr) return rateErr;
  if (!user) {
    return NextResponse.json({ detail: "Giriş yapmanız gerekiyor." }, { status: 401 });
  }
  const upstream = await fetch(`${BACKEND_URL}/v1/privacy/export`, { headers });
  if (!upstream.ok) {
    return new NextResponse(await upstream.text(), {
      status: upstream.status,
      headers: { "Content-Type": "application/json" },
    });
  }
  const backendData = await upstream.json();
  return NextResponse.json({
    account: { id: user.id, email: user.email, name: user.name },
    ...backendData,
  });
}

export async function POST(req: NextRequest) {
  const csrfErr = assertSameOrigin(req);
  if (csrfErr) return csrfErr;
  const { headers, user } = await getBackendHeaders(req.headers);
  const rateErr = enforceEdgeRateLimit(req, "general", user?.id);
  if (rateErr) return rateErr;
  const body = await readBoundedBody(req, 8 * 1024);
  if (!body.ok) return body.res;
  const upstream = await fetch(`${BACKEND_URL}/v1/privacy/consent`, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: body.text,
  });
  return new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}

export async function DELETE(req: NextRequest) {
  const csrfErr = assertSameOrigin(req);
  if (csrfErr) return csrfErr;

  const { headers, user } = await getBackendHeaders(req.headers);
  const rateErr = enforceEdgeRateLimit(req, "general", user?.id);
  if (rateErr) return rateErr;
  if (!user) {
    return NextResponse.json({ detail: "Giriş yapmanız gerekiyor." }, { status: 401 });
  }
  const upstream = await fetch(`${BACKEND_URL}/v1/privacy/account`, { method: "DELETE", headers });
  const text = await upstream.text();
  if (upstream.ok) {
    await deleteAuthUser(user.id);
  }
  return new NextResponse(text, {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}
