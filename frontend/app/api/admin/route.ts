import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import { countAuthUsers } from "@/lib/auth";

export async function GET(req: NextRequest) {
  const { headers } = await getBackendHeaders(req.headers);
  const upstream = await fetch(`${BACKEND_URL}/v1/admin/overview`, { headers });
  if (!upstream.ok) {
    return new NextResponse(await upstream.text(), { status: upstream.status, headers: { "Content-Type": "application/json" } });
  }
  const data = await upstream.json();
  data.counts = { ...data.counts, registered_users: await countAuthUsers() };
  return NextResponse.json(data);
}
