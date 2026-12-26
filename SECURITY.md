# Security Policy / Güvenlik Politikası

## Supported Versions / Desteklenen Sürümler

| Branch | Supported |
|---|---|
| `main` | Yes |

## Reporting a Vulnerability / Güvenlik Açığı Bildirimi

Please **do not** open a public GitHub issue for security vulnerabilities.
Güvenlik açıklarını lütfen herkese açık GitHub issue olarak **açmayın**.

Report privately via **GitHub Security Advisories** (`Security → Report a vulnerability` on this repository). Include:
- Affected endpoint or file path
- Minimal reproduction steps
- Expected vs. actual impact

## Security Architecture Highlights

- **BFF isolation:** Browser traffic only hits Next.js `/api/*`. `GEMINI_API_KEY`, `INTERNAL_TOKEN`, `IP_HMAC_SECRET`, and `TURNSTILE_SECRET_KEY` remain server-side only.
- **Upload & PDF hardening:** Strict magic-byte validation, `<=10 MB` cap, pixel-bomb guards, EXIF/GPS stripping, safe `pypdfium2` rasterization (max 50 pages), SVG sanitization, and bounded streaming body reads.
- **Math sandbox:** No `eval()` or raw `sp.sympify()` on untrusted strings; AST-whitelisted expression parsing only.
- **Abuse & DDoS protection:** CSRF `Origin`/`Sec-Fetch-Site` checks, pure-ASGI request limits (`414`/`431`/`413`/`429`/`503`), hybrid per-`user_id` + shared-IP rate limiting, concurrent vision semaphore, and production `/docs` / `/openapi.json` disabled.
- **Privacy (KVKK/GDPR):** Salted daily HMAC IP hashes (no raw IPs stored), 1-hour TTL for guest uploads/solutions, 24-hour retention for free-account archived items, and one-click JSON export (`/v1/privacy/export`).
- **Fail-fast secrets:** Production refuses to start with missing or default secrets. Never commit `.env` files, API keys, OAuth secrets, or database URLs.
