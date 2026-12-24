import crypto from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { extractClientIp } from "./backend";

const IP_HMAC_SECRET = process.env.IP_HMAC_SECRET?.trim() || "dev-ip-secret-change-me";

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
  for (const cand of [
    h.get("x-forwarded-host")?.split(",")[0]?.trim(),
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

export async function readBoundedBody(
  req: NextRequest,
  maxBytes: number
): Promise<{ ok: true; text: string } | { ok: false; res: NextResponse }> {
  const cl = req.headers.get("content-length");
  if (cl) {
    const parsed = Number(cl);
    if (!Number.isFinite(parsed) || parsed < 0 || parsed > maxBytes) {
      return {
        ok: false,
        res: NextResponse.json(
          { detail: { code: "payload_too_large", message: "İstek boyutu sınırı aşıyor." } },
          { status: 413 }
        ),
      };
    }
  }
  const text = await req.text();
  if (Buffer.byteLength(text, "utf8") > maxBytes) {
    return {
      ok: false,
      res: NextResponse.json(
        { detail: { code: "payload_too_large", message: "İstek boyutu sınırı aşıyor." } },
        { status: 413 }
      ),
    };
  }
  return { ok: true, text };
}

function pdfTicketForBucket(ip: string, bucket: number): string {
  return crypto
    .createHmac("sha256", IP_HMAC_SECRET)
    .update(`pdf-switch:${ip}:${bucket}`)
    .digest("hex")
    .slice(0, 28);
}

export function createPdfPageTicket(ip: string): string {
  const bucket = Math.floor(Date.now() / 900_000); // 15-minute window
  return pdfTicketForBucket(ip, bucket);
}

export function verifyPdfPageTicket(ticket: string | null | undefined, ip: string): boolean {
  if (!ticket || ticket.length !== 28) return false;
  const bucket = Math.floor(Date.now() / 900_000);
  for (const b of [bucket, bucket - 1]) {
    const expected = pdfTicketForBucket(ip, b);
    if (
      expected.length === ticket.length &&
      crypto.timingSafeEqual(Buffer.from(expected, "utf8"), Buffer.from(ticket, "utf8"))
    ) {
      return true;
    }
  }
  return false;
}
