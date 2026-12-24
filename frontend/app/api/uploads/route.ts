import crypto from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { BACKEND_URL, getBackendHeaders } from "@/lib/backend";
import {
  assertSameOrigin,
  createPdfPageTicket,
  enforceEdgeRateLimit,
  readBoundedBytes,
  verifyPdfPageTicket,
} from "@/lib/security";
import { verifyTurnstile } from "@/lib/turnstile";

export const maxDuration = 60;

const MAX_UPLOAD_FILE_BYTES = 10 * 1024 * 1024;
const MAX_MULTIPART_BYTES = MAX_UPLOAD_FILE_BYTES + 1024 * 1024;

export async function POST(req: NextRequest) {
  const csrfErr = assertSameOrigin(req);
  if (csrfErr) return csrfErr;

  const { headers, user, ip } = await getBackendHeaders(req.headers);
  const rateErr = enforceEdgeRateLimit(req, "heavy", user?.id);
  if (rateErr) return rateErr;

  // Stream-cap request body BEFORE multipart parsing to block chunked upload RAM floods
  const bodyRes = await readBoundedBytes(
    req,
    MAX_MULTIPART_BYTES,
    "Dosya boyutu 10 MB sınırını aşıyor.",
    "file_too_large"
  );
  if (!bodyRes.ok) return bodyRes.res;

  const contentType = req.headers.get("content-type") || "";
  if (!contentType.toLowerCase().includes("multipart/form-data")) {
    return NextResponse.json(
      { detail: { code: "bad_content_type", message: "Geçersiz yükleme isteği." } },
      { status: 400 }
    );
  }

  let form: FormData;
  try {
    form = await new Response(new Uint8Array(bodyRes.buffer), {
      headers: { "content-type": contentType },
    }).formData();
  } catch {
    return NextResponse.json(
      { detail: { code: "bad_multipart", message: "Yüklenen form verisi okunamadı." } },
      { status: 400 }
    );
  }

  const file = form.get("file");
  if (!(file instanceof Blob)) {
    return NextResponse.json({ detail: { code: "missing_file", message: "Dosya bulunamadı." } }, { status: 400 });
  }
  if (file.size > MAX_UPLOAD_FILE_BYTES) {
    return NextResponse.json(
      { detail: { code: "file_too_large", message: "Dosya boyutu 10 MB sınırını aşıyor." } },
      { status: 413 }
    );
  }

  const pageRaw = form.get("page");
  let pageNum = 1;
  if (typeof pageRaw === "string" && pageRaw.trim() !== "") {
    if (!/^\d+$/.test(pageRaw.trim())) {
      return NextResponse.json(
        { detail: { code: "invalid_pdf_page", message: "Geçersiz PDF sayfa numarası." } },
        { status: 400 }
      );
    }
    pageNum = Number(pageRaw.trim());
    if (!Number.isInteger(pageNum) || pageNum < 1 || pageNum > 50) {
      return NextResponse.json(
        { detail: { code: "invalid_pdf_page", message: "Sayfa numarası 1 ile 50 arasında olmalıdır." } },
        { status: 400 }
      );
    }
  }

  const fileBytes = Buffer.from(await file.arrayBuffer());
  const fileSha256 = crypto.createHash("sha256").update(fileBytes).digest("hex");

  if (!user) {
    const pdfTicket = form.get("pdf_ticket");
    const hasValidTicket =
      typeof pdfTicket === "string" && verifyPdfPageTicket(pdfTicket, ip, fileSha256);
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

  const outForm = new FormData();
  outForm.append("file", new Blob([fileBytes], { type: file.type || "application/octet-stream" }), (file as File).name || "upload.bin");
  outForm.append("page", String(pageNum));

  const upstream = await fetch(`${BACKEND_URL}/v1/uploads`, {
    method: "POST",
    headers,
    body: outForm,
  });
  const body = await upstream.text();
  if (upstream.ok && !user) {
    try {
      const parsed = JSON.parse(body) as Record<string, unknown>;
      if (typeof parsed.page_count === "number" && parsed.page_count > 1) {
        parsed.pdf_ticket = createPdfPageTicket(ip, fileSha256);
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
