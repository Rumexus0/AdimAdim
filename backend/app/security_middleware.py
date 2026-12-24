"""Pure-ASGI DDoS & resource-exhaustion shield middleware (zero SSE buffering):
1. Rejects oversized URLs and HTTP header floods (414 / 431).
2. Enforces streaming request-body byte limits on both Content-Length and chunked transfers (413).
3. Enforces bounded sliding-window per-client burst rate limits (429, capped at 8,192 keys against OOM).
4. Enforces per-client simultaneous in-flight heavy request caps (/v1/solve, /v1/extract, /chat).
5. Injects strict defensive security headers on every HTTP response."""
from __future__ import annotations

from collections import OrderedDict, deque
import json
import secrets
import time
from typing import Callable

from app.config import Settings, get_settings

MAX_TRACKED_CLIENTS = 8192
MAX_URI_BYTES = 4096
MAX_HEADER_BYTES = 32_768
MAX_HEADER_COUNT = 100


class _BoundedSlidingLimiter:
    """Memory-bounded sliding-window rate limiter (LRU-evicts beyond MAX_TRACKED_CLIENTS)."""

    def __init__(self, max_keys: int = MAX_TRACKED_CLIENTS) -> None:
        self._max_keys = max_keys
        self._windows: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, key: str, limit: int, window_sec: float = 60.0, now_ts: float | None = None) -> bool:
        t = time.monotonic() if now_ts is None else now_ts
        cutoff = t - window_sec
        dq = self._windows.get(key)
        if dq is not None:
            while dq and dq[0] < cutoff:
                dq.popleft()
            self._windows.move_to_end(key)
        else:
            if len(self._windows) >= self._max_keys:
                self._windows.popitem(last=False)
            dq = deque()
            self._windows[key] = dq
        if len(dq) >= limit:
            return False
        dq.append(t)
        return True

    def clear(self) -> None:
        self._windows.clear()


_burst_limiter = _BoundedSlidingLimiter()
_inflight_heavy: OrderedDict[str, int] = OrderedDict()


def reset_security_shield_state() -> None:
    """Reset in-memory burst & concurrency counters (used by isolated tests)."""
    _burst_limiter.clear()
    _inflight_heavy.clear()


def _is_heavy_path(path: str, method: str) -> bool:
    if method != "POST":
        return False
    return path in ("/v1/solve", "/v1/extract") or path.endswith("/chat")


async def _send_json_error(send: Callable, status: int, code: str, message: str, extra_headers: list[tuple[bytes, bytes]] | None = None) -> None:
    body = json.dumps({"detail": {"code": code, "message": message}}, ensure_ascii=False).encode("utf-8")
    headers: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"content-length", str(len(body)).encode("ascii")),
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"DENY"),
        (b"cache-control", b"no-store"),
    ]
    if extra_headers:
        headers.extend(extra_headers)
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class _BodyTooLarge(Exception):
    pass


class SecurityShieldMiddleware:
    def __init__(self, app, settings_getter: Callable[[], Settings] = get_settings) -> None:
        self.app = app
        self._get_settings = settings_getter

    async def __call__(self, scope: dict, receive: Callable, send: Callable) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        qs: bytes = scope.get("query_string", b"")
        method: str = scope.get("method", "GET").upper()
        raw_headers: list[tuple[bytes, bytes]] = scope.get("headers", [])

        # 1. URL & Header flood guard
        if len(path.encode("utf-8")) + len(qs) > MAX_URI_BYTES:
            await _send_json_error(send, 414, "uri_too_long", "İstek adresi çok uzun.")
            return
        if len(raw_headers) > MAX_HEADER_COUNT or sum(len(k) + len(v) for k, v in raw_headers) > MAX_HEADER_BYTES:
            await _send_json_error(send, 431, "headers_too_large", "İstek başlıkları sınırı aşıyor.")
            return

        s = self._get_settings()
        hdr_map: dict[bytes, bytes] = {}
        for k, v in raw_headers:
            hdr_map[k.lower()] = v

        # 2. Early Content-Length check + streaming chunk byte counter
        is_upload = path.startswith("/v1/uploads") and method == "POST"
        max_body = (s.max_upload_bytes + 512 * 1024) if is_upload else s.max_json_body_bytes
        cl_raw = hdr_map.get(b"content-length")
        if cl_raw is not None:
            try:
                cl_val = int(cl_raw.decode("ascii").strip())
                if cl_val < 0 or cl_val > max_body:
                    msg = (
                        f"Dosya boyutu {s.max_upload_bytes // (1024 * 1024)} MB sınırını aşıyor."
                        if is_upload
                        else "İstek gövdesi izin verilen boyutu aşıyor."
                    )
                    await _send_json_error(send, 413, "file_too_large" if is_upload else "payload_too_large", msg)
                    return
            except ValueError:
                await _send_json_error(send, 400, "bad_content_length", "Geçersiz Content-Length başlığı.")
                return

        # 3. Hybrid per-subject sliding-window burst limit & concurrent heavy-stream cap (skip /health).
        # Security: ONLY trust X-Client-Key / X-User-Id when caller presents a valid X-Internal-Token;
        # otherwise key strictly by peer socket IP so direct attackers cannot rotate fake headers.
        # Signed-in users get their own per-user bucket (fair on shared school Wi-Fi / mobile CGNAT),
        # backed by a higher shared-IP DDoS ceiling.
        client_host = (scope.get("client") or ("127.0.0.1", 0))[0] or "127.0.0.1"
        tok_raw = hdr_map.get(b"x-internal-token", b"").decode("latin-1", errors="ignore")
        has_valid_internal = bool(tok_raw and s.internal_token and secrets.compare_digest(tok_raw, s.internal_token))
        ck_raw = hdr_map.get(b"x-client-key", b"").decode("latin-1", errors="ignore").strip()[:64] if has_valid_internal else ""
        uid_raw = hdr_map.get(b"x-user-id", b"").decode("latin-1", errors="ignore").strip()[:64] if has_valid_internal else ""
        ip_id = ck_raw or f"ip:{client_host}"
        subject_id = f"u:{uid_raw}" if uid_raw else f"g:{ip_id}"
        heavy = _is_heavy_path(path, method)

        if path != "/health":
            kind = "heavy" if heavy else "gen"
            limit = s.burst_heavy_per_min if heavy else s.burst_general_per_min
            if not _burst_limiter.allow(f"{kind}:{subject_id}", limit=limit, window_sec=60.0):
                await _send_json_error(
                    send,
                    429,
                    "rate_limited",
                    "Çok hızlı istek gönderildi. Lütfen birkaç saniye bekleyip tekrar deneyin.",
                    extra_headers=[(b"retry-after", b"20")],
                )
                return
            if uid_raw:
                ip_cap = max(limit * max(1, s.burst_ip_safety_multiplier), 120)
                if not _burst_limiter.allow(f"{kind}_ip:{ip_id}", limit=ip_cap, window_sec=60.0):
                    await _send_json_error(
                        send,
                        429,
                        "rate_limited",
                        "Ağınızdan çok fazla istek gönderildi. Lütfen birkaç saniye bekleyip tekrar deneyin.",
                        extra_headers=[(b"retry-after", b"20")],
                    )
                    return

        tracked_heavy = False
        if heavy:
            cur = _inflight_heavy.get(subject_id, 0)
            if cur >= s.max_concurrent_heavy_per_client:
                await _send_json_error(
                    send,
                    429,
                    "too_many_concurrent",
                    "Aynı anda çok fazla aktif çözüm başlattınız. Mevcut işlemin tamamlanmasını bekleyin.",
                    extra_headers=[(b"retry-after", b"5")],
                )
                return
            # Refuse new heavy work if active-client table is full instead of evicting live clients
            if subject_id not in _inflight_heavy and len(_inflight_heavy) >= MAX_TRACKED_CLIENTS:
                await _send_json_error(
                    send,
                    503,
                    "server_busy",
                    "Sunucu şu an çok yoğun. Lütfen birkaç saniye sonra tekrar deneyin.",
                    extra_headers=[(b"retry-after", b"5")],
                )
                return
            _inflight_heavy[subject_id] = cur + 1
            tracked_heavy = True

        seen_bytes = 0
        response_started = False

        async def guarded_receive():
            nonlocal seen_bytes
            msg = await receive()
            if msg.get("type") == "http.request":
                chunk = msg.get("body", b"") or b""
                seen_bytes += len(chunk)
                if seen_bytes > max_body:
                    raise _BodyTooLarge()
            return msg

        async def guarded_send(msg: dict) -> None:
            nonlocal response_started
            if msg.get("type") == "http.response.start":
                response_started = True
                hdrs = list(msg.get("headers", []))
                existing = {k.lower() for k, _ in hdrs}
                if b"x-content-type-options" not in existing:
                    hdrs.append((b"x-content-type-options", b"nosniff"))
                if b"x-frame-options" not in existing:
                    hdrs.append((b"x-frame-options", b"DENY"))
                if b"referrer-policy" not in existing:
                    hdrs.append((b"referrer-policy", b"no-referrer"))
                msg = {**msg, "headers": hdrs}
            await send(msg)

        try:
            await self.app(scope, guarded_receive, guarded_send)
        except _BodyTooLarge:
            if not response_started:
                msg = (
                    f"Dosya boyutu {s.max_upload_bytes // (1024 * 1024)} MB sınırını aşıyor."
                    if is_upload
                    else "İstek gövdesi izin verilen boyutu aşıyor."
                )
                await _send_json_error(send, 413, "file_too_large" if is_upload else "payload_too_large", msg)
        finally:
            if tracked_heavy:
                rem = _inflight_heavy.get(subject_id, 1) - 1
                if rem <= 0:
                    _inflight_heavy.pop(subject_id, None)
                else:
                    _inflight_heavy[subject_id] = rem
