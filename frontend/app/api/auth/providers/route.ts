import { NextResponse } from "next/server";
import { isGoogleAuthEnabled } from "@/lib/auth";

export async function GET() {
  return NextResponse.json(
    { google: isGoogleAuthEnabled() },
    { headers: { "Cache-Control": "public, s-maxage=300, stale-while-revalidate=3600" } }
  );
}
