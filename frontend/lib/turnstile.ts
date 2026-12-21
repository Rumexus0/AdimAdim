/**
 * Cloudflare Turnstile server-side verification.
 * Strictly enforced whenever a real TURNSTILE_SECRET_KEY is configured.
 * Falls back to allow-with-warning if unset so self-hosted/initial deploys do not break guest uploads.
 */
const DEV_TEST_SECRET = "1x0000000000000000000000000000000AA";

export function isTurnstileEnforced(): boolean {
  const secret = process.env.TURNSTILE_SECRET_KEY?.trim() || "";
  return Boolean(secret && secret !== DEV_TEST_SECRET);
}

export async function verifyTurnstile(token: string | null | undefined, ip?: string): Promise<boolean> {
  const secret = process.env.TURNSTILE_SECRET_KEY?.trim() || "";
  if (!secret || secret === DEV_TEST_SECRET) {
    if (process.env.NODE_ENV === "production" && process.env.NEXT_PHASE !== "phase-production-build") {
      console.warn("[turnstile] TURNSTILE_SECRET_KEY not configured; guest bot check bypassed.");
    }
    return true;
  }
  if (!token) return false;
  try {
    const form = new URLSearchParams({ secret, response: token });
    if (ip) form.set("remoteip", ip);
    const res = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", {
      method: "POST",
      body: form,
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
    });
    const data = (await res.json()) as { success?: boolean };
    return Boolean(data.success);
  } catch {
    return false;
  }
}
