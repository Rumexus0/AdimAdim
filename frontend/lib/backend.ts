import crypto from "node:crypto";
import { headers } from "next/headers";
import { auth } from "./auth";

export const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:8000";
const INTERNAL_TOKEN = process.env.INTERNAL_TOKEN || "dev-internal-token-change-me";
const IP_HMAC_SECRET = process.env.IP_HMAC_SECRET || "dev-ip-secret-change-me";

const isProdRuntime =
  process.env.NODE_ENV === "production" &&
  process.env.NEXT_PHASE !== "phase-production-build";

if (isProdRuntime && (INTERNAL_TOKEN.startsWith("dev-") || IP_HMAC_SECRET.startsWith("dev-"))) {
  console.warn("[backend] INTERNAL_TOKEN or IP_HMAC_SECRET is using a dev default in production.");
}

export function computeClientKey(ip: string): string {
  const day = new Date().toISOString().slice(0, 10);
  return crypto
    .createHmac("sha256", IP_HMAC_SECRET)
    .update(`${day}:${ip}`)
    .digest("hex")
    .slice(0, 32);
}

export async function getBackendHeaders(reqHeaders?: Headers): Promise<{
  headers: Record<string, string>;
  user: { id: string; email: string; name: string } | null;
}> {
  const h = reqHeaders ?? (await headers());
  const ip =
    h.get("x-forwarded-for")?.split(",")[0]?.trim() ||
    h.get("x-real-ip")?.trim() ||
    "127.0.0.1";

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
  return { headers: out, user };
}
