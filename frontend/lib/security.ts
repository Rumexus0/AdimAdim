import crypto from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { extractClientIp, getIpHmacSecret } from "./backend";

const MAX_RATE_KEYS = 8192;
const BUCKET_LIMITS = {
  auth: 15, // 15 login/signup attempts per minute per IP
  heavy: 25, // 25 upload/extract/solve/chat requests per minute per IP
  general: 120, // 120 read/save/feedback calls per minute per IP
} as const;

const rateWindows = new Map<string, number[]>();

export function enforceEdgeRateLimit(
  req: NextRequest,
  bucket: keyof typeof BUCKET_LIMITS
): NextResponse | null {
  const ip = extractClientIp(req.headers);
  const key = `${bucket}:${ip}`;
  const now = Date.now();
  const cutoff = now - 60_000;

  let timestamps = rateWindows.get(key);
  if (timestamps) {
    timestamps = timestamps.filter((t) => t > cutoff);
    rateWindows.delete(key);
    rateWindows.set(key, timestamps);
  } else {
    if (rateWindows.size >= MAX_RATE_KEYS) {
      const oldestKey = rateWindows.keys().next().value;
      if (oldestKey !== undefined) rateWindows.delete(oldestKey);
    }
    timestamps = [];
    rateWindows.set(key, timestamps);
  }

  if (timestamps.length >= BUCKET_LIMITS[bucket]) {
    return NextResponse.json(
      {
        detail: {
          code: "rate_limited",
          message: "Çok hızlı istek gönderildi. Lütfen birkaç saniye bekleyip tekrar deneyin.",
        },
      },
      { status: 429, headers: { "Retry-After": "30" } }
    );
  }
  timestamps.push(now);
  return null;
}

function getAllowedHosts(req: NextRequest): Set<string> {
  const allowed = new Set<string>();
  const h = req.headers;
  const trustForwardedHost = Boolean(h.get("x-vercel-forwarded-for") || h.get("x-vercel-id"));
  for (const cand of [
    trustForwardedHost ? h.get("x-forwarded-host")?.split(",")[0]?.trim() : undefined,
    h.get("host")?.trim(),
    req.nextUrl.host,
    process.env.VERCEL_URL?.trim(),
  ]) {
    if (cand) allowed.add(cand.toLowerCase());
  }
  const betterUrl = process.env.BETTER_AUTH_URL?.trim();
  if (betterUrl) {
    try {
      allowed.add(new URL(betterUrl).host.toLowerCase());
    } catch {
      // ignore
    }
  }
  return allowed;
}

export function assertSameOrigin(req: NextRequest): NextResponse | null {
  const method = req.method.toUpperCase();
  if (method === "GET" || method === "HEAD" || method === "OPTIONS") {
    return null;
  }
  const secSite = req.headers.get("sec-fetch-site")?.toLowerCase();
  if (secSite === "cross-site") {
    return NextResponse.json(
      { detail: { code: "csrf_blocked", message: "Çapraz site isteği güvenlik nedeniyle engellendi." } },
      { status: 403 }
    );
  }
  const origin = req.headers.get("origin");
  if (origin) {
    try {
      const originHost = new URL(origin).host.toLowerCase();
      if (!getAllowedHosts(req).has(originHost)) {
        return NextResponse.json(
          { detail: { code: "csrf_blocked", message: "Geçersiz kaynak (Origin) başlığı." } },
          { status: 403 }
        );
      }
    } catch {
      return NextResponse.json(
        { detail: { code: "csrf_blocked", message: "Geçersiz kaynak (Origin) başlığı." } },
        { status: 403 }
      );
    }
  }
  return null;
}

export async function readBoundedBytes(
  req: NextRequest,
  maxBytes: number,
  tooLargeMessage = "İstek boyutu sınırı aşıyor.",
  code = "payload_too_large"
): Promise<{ ok: true; buffer: Buffer } | { ok: false; res: NextResponse }> {
  const cl = req.headers.get("content-length");
  if (cl) {
    const parsed = Number(cl);
    if (!Number.isFinite(parsed) || parsed < 0 || parsed > maxBytes) {
      return {
        ok: false,
        res: NextResponse.json({ detail: { code, message: tooLargeMessage } }, { status: 413 }),
      };
    }
  }
  if (!req.body) {
    return { ok: true, buffer: Buffer.alloc(0) };
  }
  const reader = req.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      if (value) {
        total += value.byteLength;
        if (total > maxBytes) {
          await reader.cancel().catch(() => {});
          return {
            ok: false,
            res: NextResponse.json({ detail: { code, message: tooLargeMessage } }, { status: 413 }),
          };
        }
        chunks.push(value);
      }
    }
  } finally {
    reader.releaseLock();
  }
  return { ok: true, buffer: Buffer.concat(chunks, total) };
}

export async function readBoundedBody(
  req: NextRequest,
  maxBytes: number
): Promise<{ ok: true; text: string } | { ok: false; res: NextResponse }> {
  const res = await readBoundedBytes(req, maxBytes);
  if (!res.ok) return res;
  return { ok: true, text: res.buffer.toString("utf8") };
}

function pdfTicketForBucket(ip: string, fileSha256: string, bucket: number): string {
  return crypto
    .createHmac("sha256", getIpHmacSecret())
    .update(`pdf-switch:${ip}:${fileSha256}:${bucket}`)
    .digest("hex")
    .slice(0, 32);
}

/**
 * Binds the PDF page-switch ticket strictly to the caller IP AND exact PDF bytes (SHA-256)
 * so it can never be reused to bypass Turnstile on different files.
 */
export function createPdfPageTicket(ip: string, fileSha256: string): string {
  const bucket = Math.floor(Date.now() / 900_000); // 15-minute window
  return pdfTicketForBucket(ip, fileSha256, bucket);
}

export function verifyPdfPageTicket(
  ticket: string | null | undefined,
  ip: string,
  fileSha256: string
): boolean {
  if (!ticket || ticket.length !== 32 || !fileSha256) return false;
  const bucket = Math.floor(Date.now() / 900_000);
  for (const b of [bucket, bucket - 1]) {
    const expected = pdfTicketForBucket(ip, fileSha256, b);
    if (
      expected.length === ticket.length &&
      crypto.timingSafeEqual(Buffer.from(expected, "utf8"), Buffer.from(ticket, "utf8"))
    ) {
      return true;
    }
  }
  return false;
}
