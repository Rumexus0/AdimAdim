import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import { verifyTurnstile } from "@/lib/turnstile";

export async function POST(req: NextRequest) {
  const { headers, user } = await getBackendHeaders(req.headers);
  const form = await req.formData();

  if (!user) {
    const turnstileToken = form.get("turnstile_token");
    const ip = req.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "127.0.0.1";
    const ok = await verifyTurnstile(typeof turnstileToken === "string" ? turnstileToken : null, ip);
    if (!ok) {
      return NextResponse.json({ detail: { code: "bot_check", message: "Bot doğrulaması başarısız." } }, { status: 403 });
    }
  }

  const file = form.get("file");
  if (!(file instanceof Blob)) {
    return NextResponse.json({ detail: { code: "missing_file", message: "Dosya bulunamadı." } }, { status: 400 });
  }
  const outForm = new FormData();
  outForm.append("file", file, (file as File).name || "upload.bin");

  const upstream = await fetch(`${BACKEND_URL}/v1/uploads`, {
    method: "POST",
    headers,
    body: outForm,
  });
  const body = await upstream.text();
  return new NextResponse(body, {
    status: upstream.status,
    headers: { "Content-Type": upstream.headers.get("content-type") || "application/json" },
  });
}
