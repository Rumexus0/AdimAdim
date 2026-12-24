import crypto from "node:crypto";
import { headers } from "next/headers";
import { auth } from "./auth";

export const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:8000";
const INTERNAL_TOKEN = process.env.INTERNAL_TOKEN?.trim() || "dev-internal-token-change-me";
const IP_HMAC_SECRET = process.env.IP_HMAC_SECRET?.trim() || "dev-ip-secret-change-me";

const isProdRuntime =
  process.env.NODE_ENV === "production" &&
  process.env.NEXT_PHASE !== "phase-production-build";

function assertProductionSecrets(): void {
  if (!isProdRuntime) return;
  if (INTERNAL_TOKEN.startsWith("dev-") || INTERNAL_TOKEN.length < 24) {
    throw new Error(
      "[backend] Refusing to run in production: INTERNAL_TOKEN must be a strong secret (>= 24 chars, not 'dev-*')."
    );
  }
  if (IP_HMAC_SECRET.startsWith("dev-") || IP_HMAC_SECRET.length < 24) {
    throw new Error(
      "[backend] Refusing to run in production: IP_HMAC_SECRET must be a strong secret (>= 24 chars, not 'dev-*')."
    );
  }
}

export function extractClientIp(h: Headers): string {
  // Prefer platform-verified edge headers over user-spoofable X-Forwarded-For chains.
  const vercelIp = h.get("x-vercel-forwarded-for")?.split(",")[0]?.trim();
  if (vercelIp) return vercelIp;
  const cfIp = h.get("cf-connecting-ip")?.trim();
  if (cfIp) return cfIp;
  const realIp = h.get("x-real-ip")?.trim();
  if (realIp) return realIp;
  const xff = h.get("x-forwarded-for");
  if (xff) {
    const hops = xff.split(",").map((s) => s.trim()).filter(Boolean);
    if (hops.length > 0) return hops[hops.length - 1]!;
  }
  return "127.0.0.1";
}

export function getIpHmacSecret(): string {
  assertProductionSecrets();
  return IP_HMAC_SECRET;
}

export function computeClientKey(ip: string): string {
  return crypto
    .createHmac("sha256", getIpHmacSecret())
    .update(`${new Date().toISOString().slice(0, 10)}:${ip}`)
    .digest("hex")
    .slice(0, 32);
}

export async function getBackendHeaders(reqHeaders?: Headers): Promise<{
  headers: Record<string, string>;
  user: { id: string; email: string; name: string } | null;
  ip: string;
}> {
  assertProductionSecrets();
  const h = reqHeaders ?? (await headers());
  const ip = extractClientIp(h);

  let user: { id: string; email: string; name: string } | null = null;
  const cookieHeader = h.get("cookie") || "";
  if (cookieHeader.includes("better-auth")) {
    try {
      const session = await auth.api.getSession({ headers: h });
      if (session?.user?.id && session?.user?.email) {
        user = {
          id: session.user.id,
          email: session.user.email,
          name: session.user.name || session.user.email,
        };
      }
    } catch {
      // Guest request
    }
  }

  const out: Record<string, string> = {
    "X-Internal-Token": INTERNAL_TOKEN,
    "X-Client-Key": computeClientKey(ip),
  };
  if (user) {
    out["X-User-Id"] = user.id;
    out["X-User-Email"] = user.email;
  }
  return { headers: out, user, ip };
}
