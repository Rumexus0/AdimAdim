import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import {
  assertSameOrigin,
  createPdfPageTicket,
  enforceEdgeRateLimit,
  verifyPdfPageTicket,
} from "@/lib/security";
import { verifyTurnstile } from "@/lib/turnstile";

export const maxDuration = 60;

export async function POST(req: NextRequest) {
  const csrfErr = assertSameOrigin(req);
  if (csrfErr) return csrfErr;
  const rateErr = enforceEdgeRateLimit(req, "heavy");
  if (rateErr) return rateErr;

  const cl = Number(req.headers.get("content-length") || "0");
  if (cl > 11 * 1024 * 1024) {
    return NextResponse.json(
      { detail: { code: "file_too_large", message: "Dosya boyutu 10 MB sınırını aşıyor." } },
      { status: 413 }
    );
  }

  const { headers, user, ip } = await getBackendHeaders(req.headers);
  const form = await req.formData();

  if (!user) {
    const pdfTicket = form.get("pdf_ticket");
    const hasValidTicket = typeof pdfTicket === "string" && verifyPdfPageTicket(pdfTicket, ip);
    if (!hasValidTicket) {
      const turnstileToken = form.get("turnstile_token");
      const ok = await verifyTurnstile(typeof turnstileToken === "string" ? turnstileToken : null, ip);
      if (!ok) {
        return NextResponse.json(
          { detail: { code: "bot_check", message: "Bot doğrulaması başarısız." } },
          { status: 403 }
        );
      }
    }
  }

  const file = form.get("file");
  if (!(file instanceof Blob)) {
    return NextResponse.json({ detail: { code: "missing_file", message: "Dosya bulunamadı." } }, { status: 400 });
  }
  const pageRaw = form.get("page");
  const pageNum = typeof pageRaw === "string" && /^\d+$/.test(pageRaw) ? pageRaw : "1";

  const outForm = new FormData();
  outForm.append("file", file, (file as File).name || "upload.bin");
  outForm.append("page", pageNum);

  const upstream = await fetch(`${BACKEND_URL}/v1/uploads`, {
    method: "POST",
    headers,
    body: outForm,
  });
  const body = await upstream.text();
  if (upstream.ok) {
    try {
      const parsed = JSON.parse(body) as Record<string, unknown>;
      if (typeof parsed.page_count === "number" && parsed.page_count > 1) {
        parsed.pdf_ticket = createPdfPageTicket(ip);
        return NextResponse.json(parsed, { status: upstream.status });
      }
    } catch {
      // fall through
    }
  }
  return new NextResponse(body, {
    status: upstream.status,
    headers: { "Content-Type": upstream.headers.get("content-type") || "application/json" },
  });
}
