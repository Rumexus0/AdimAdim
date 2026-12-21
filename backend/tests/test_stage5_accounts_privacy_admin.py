"""Stage 5 tests: rate limits, IP-HMAC cookie reset resilience, budget warning/block,
1h privacy cleanup, saved history, no PII in logs, account deletion, chat, feedback, admin."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import json
import logging
from pathlib import Path

from PIL import Image

from app.db.models import CacheEntry, SolutionRecord, Upload
from app.llm.cost import check_budget_available, record_spend
from app.logging import RedactingFilter
from app.pipeline.cleanup import run_cleanup_once
from app.pipeline.limits import check_and_consume, compute_client_key, refund_quota


def _png() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (120, 80), (250, 250, 250)).save(b, format="PNG")
    return b.getvalue()


def _solve_req(text: str = "x^2 - 5x + 6 = 0", save: bool = False, upload_id: str | None = None) -> dict:
    return {
        "question": {"id": "q1", "latex": text, "plain_text": text, "subject": "math", "confidence": 0.95},
        "settings": {"mode": "detailed", "lang": "tr", "save_history": save},
        "upload_id": upload_id,
    }


def _last_sse(text: str) -> tuple[str, dict]:
    ev, data = "", {}
    for line in text.splitlines():
        if line.startswith("event: "):
            ev = line[7:].strip()
        elif line.startswith("data: "):
            data = json.loads(line[6:])
    return ev, data


def test_guest_sixth_solve_blocked_and_survives_cookie_reset(client, auth_headers):
    ck = compute_client_key("203.0.113.10", secret="test-ip-secret")
    headers = {**auth_headers, "X-Client-Key": ck}
    for i in range(5):
        r = client.post("/v1/solve", headers=headers, json=_solve_req())
        ev, _ = _last_sse(r.text)
        assert ev == "done"

    # 6th solve with cleared cookies (new request, same IP-HMAC) must be rate_limited
    r6 = client.post("/v1/solve", headers=headers, json=_solve_req())
    ev, data = _last_sse(r6.text)
    assert ev == "error" and data["code"] == "rate_limited"


def test_budget_warning_at_80pct_and_exceeded_blocks(db_session, test_settings):
    assert check_budget_available(db_session, settings=test_settings) is True
    row, warned = record_spend(db_session, cost_usd=4.1, settings=test_settings)
    assert warned is True and row.warned is True
    assert check_budget_available(db_session, settings=test_settings) is True
    record_spend(db_session, cost_usd=1.0, settings=test_settings)
    assert check_budget_available(db_session, settings=test_settings) is False


def test_guest_upload_deleted_after_1h_and_saved_kept(client, auth_headers, db_session, test_settings):
    # Guest upload (unsaved)
    u_guest = client.post("/v1/uploads", headers=auth_headers, files={"file": ("g.png", _png(), "image/png")}).json()
    guest_path = Path(db_session.get(Upload, u_guest["upload_id"]).file_path)
    assert guest_path.exists()

    # Signed-in user upload + saved solution
    u_headers = {**auth_headers, "X-User-Id": "user-1", "X-User-Email": "u1@test.local"}
    u_saved = client.post("/v1/uploads", headers=u_headers, files={"file": ("s.png", _png(), "image/png")}).json()
    r = client.post("/v1/solve", headers=u_headers, json=_solve_req(save=True, upload_id=u_saved["upload_id"]))
    assert _last_sse(r.text)[0] == "done"

    # Advance clock by 65 minutes and run cleanup
    future = datetime.now(timezone.utc) + timedelta(minutes=65)
    db_session.expire_all()
    stats = run_cleanup_once(db_session, now=future)
    assert stats["deleted_uploads"] == 1
    assert not guest_path.exists()

    # Saved upload & solution remain
    saved_row = db_session.get(Upload, u_saved["upload_id"])
    assert saved_row is not None and Path(saved_row.file_path).exists()

    hist = client.get("/v1/history", headers=u_headers).json()
    assert len(hist["items"]) == 1


def test_cache_entry_contains_no_user_fields():
    cols = set(CacheEntry.__table__.columns.keys())
    assert "user_id" not in cols
    assert "client_key" not in cols
    assert "email" not in cols


def test_logs_contain_no_pii_or_image(client, auth_headers, caplog):
    caplog.set_level(logging.INFO)
    caplog.handler.addFilter(RedactingFilter())
    req = _solve_req("Öğrenci ali@okul.edu.tr 10000000146 için x^2 - 5x + 6 = 0")
    r = client.post("/v1/solve", headers=auth_headers, json=req)
    assert r.status_code == 200
    combined = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "ali@okul.edu.tr" not in combined
    assert "10000000146" not in combined


def test_chat_feedback_admin_and_delete_account(client, auth_headers):
    u_headers = {**auth_headers, "X-User-Id": "u-42", "X-User-Email": "student@test.local"}
    r = client.post("/v1/solve", headers=u_headers, json=_solve_req("__mock_unverified__ eylemsizlik", save=True))
    ev, data = _last_sse(r.text)
    assert ev == "done"
    sol_id = data["solution_id"]

    # Follow-up chat (on-topic & off-topic)
    c1 = client.post(f"/v1/solutions/{sol_id}/chat", headers=u_headers, json={"message": "Bu adımı tekrar açıklar mısın?"})
    assert c1.status_code == 200 and "done" in c1.text
    c2 = client.post(f"/v1/solutions/{sol_id}/chat", headers=u_headers, json={"message": "Bana yemek tarifi ver"})
    assert "matematik, fizik ve kimya" in c2.text.lower()

    # Feedback
    fb = client.post(f"/v1/solutions/{sol_id}/feedback", headers=u_headers, json={"rating": "up", "comment": "Netti"})
    assert fb.status_code == 200 and fb.json()["ok"] is True

    # Admin requires admin header
    assert client.get("/v1/admin/overview", headers=u_headers).status_code == 403
    adm_headers = {**auth_headers, "X-User-Id": "adm-1", "X-User-Email": "admin@test.local"}
    ov = client.get("/v1/admin/overview", headers=adm_headers)
    assert ov.status_code == 200
    ov_json = ov.json()
    assert ov_json["counts"]["total_solutions"] >= 1
    assert any(item["id"] == sol_id for item in ov_json["review_queue"])

    # Account deletion removes user data
    d = client.delete("/v1/privacy/account", headers=u_headers)
    assert d.status_code == 200 and d.json()["deleted"]["solutions"] >= 1
    assert client.get("/v1/history", headers=u_headers).json()["items"] == []


def test_account_history_lists_unsaved_active_and_supports_save_delete(client, auth_headers):
    alice = {**auth_headers, "X-User-Id": "alice-h", "X-User-Email": "alice@test.local"}
    bob = {**auth_headers, "X-User-Id": "bob-h", "X-User-Email": "bob@test.local"}

    r = client.post("/v1/solve", headers=alice, json=_solve_req("x^2 - 5x + 6 = 0", save=False))
    ev, data = _last_sse(r.text)
    assert ev == "done"
    sol_id = data["solution_id"]

    # Appears in Alice's account list even before permanent save
    hist_all = client.get("/v1/history", headers=alice).json()
    assert hist_all["summary"]["total"] == 1
    assert hist_all["summary"]["saved"] == 0
    assert hist_all["items"][0]["saved"] is False
    assert client.get("/v1/history?saved_only=true", headers=alice).json()["items"] == []

    # Bob cannot save or delete Alice's solution
    assert client.patch(f"/v1/solutions/{sol_id}/save", headers=bob, json={"saved": True}).status_code == 403
    assert client.delete(f"/v1/solutions/{sol_id}", headers=bob).status_code == 403

    # Alice saves permanently, then deletes
    sv = client.patch(f"/v1/solutions/{sol_id}/save", headers=alice, json={"saved": True})
    assert sv.status_code == 200 and sv.json()["saved"] is True
    assert client.get("/v1/history?saved_only=true", headers=alice).json()["summary"]["saved"] == 1

    dl = client.delete(f"/v1/solutions/{sol_id}", headers=alice)
    assert dl.status_code == 200
    assert client.get("/v1/history", headers=alice).json()["items"] == []


def test_production_settings_validation_and_db_url_normalization():
    import pytest
    from app.config import Settings, normalize_database_url, validate_production_settings

    assert normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("postgresql://u:p@h/db?sslmode=require") == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert normalize_database_url("sqlite:///./data/app.db") == "sqlite:///./data/app.db"

    # Dev allows default tokens
    validate_production_settings(Settings(env="development", llm_provider="mock"))

    # Prod rejects dev-* defaults
    with pytest.raises(RuntimeError, match="INTERNAL_TOKEN"):
        validate_production_settings(Settings(env="production", llm_provider="mock"))

    # Prod accepts strong tokens
    validate_production_settings(
        Settings(
            env="production",
            llm_provider="gemini",
            gemini_api_key="real-key",
            internal_token="x" * 32,
            ip_hmac_secret="y" * 32,
        )
    )


def test_extract_and_chat_daily_limits(client, auth_headers, db_session):
    from app.pipeline.limits import check_daily_action, check_upload_burst

    for i in range(2):
        res = check_daily_action(db_session, action="extract", user_id=None, client_key="ck-lim", limit=2)
        assert res.allowed is True
    res3 = check_daily_action(db_session, action="extract", user_id=None, client_key="ck-lim", limit=2)
    assert res3.allowed is False

    # Upload burst limiter prunes stale entries cleanly
    assert check_upload_burst("old-ip", max_per_minute=2, now_ts=1.0) is True
    assert check_upload_burst("new-ip", max_per_minute=2, now_ts=200.0) is True
