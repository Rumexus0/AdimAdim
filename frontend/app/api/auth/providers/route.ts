import { NextResponse } from "next/server";
import { isGoogleAuthEnabled } from "@/lib/auth";

export const dynamic = "force-dynamic";

export async function GET() {
  return NextResponse.json(
    { google: isGoogleAuthEnabled() },
    { headers: { "Cache-Control": "no-store" } }
  );
}
