/**
 * Cloudflare Turnstile server-side verification.
 * Uses Cloudflare's always-pass test secret in local dev/CI when TURNSTILE_SECRET_KEY is unset.
 */
const DEV_TEST_SECRET = "1x0000000000000000000000000000000AA";

export async function verifyTurnstile(token: string | null | undefined, ip?: string): Promise<boolean> {
  const secret = process.env.TURNSTILE_SECRET_KEY || DEV_TEST_SECRET;
  if (process.env.NODE_ENV !== "production" && secret === DEV_TEST_SECRET) {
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
