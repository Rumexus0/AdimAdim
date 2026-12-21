import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";

export const maxDuration = 60;

export async function POST(req: NextRequest) {
  const { headers } = await getBackendHeaders(req.headers);
  const payload = await req.text();
  const mockHint = req.headers.get("x-mock-hint");
  const upstream = await fetch(`${BACKEND_URL}/v1/extract`, {
    method: "POST",
    headers: {
      ...headers,
      "Content-Type": "application/json",
      ...(mockHint ? { "X-Mock-Hint": mockHint } : {}),
    },
    body: payload,
  });
  return new NextResponse(await upstream.text(), {
    status: upstream.status,
    headers: { "Content-Type": "application/json" },
  });
}
