"""Regression tests for the code-review hardening pass:
guest IDOR, share tokens, atomic quotas, DB image fallback, save/delete upload sync,
retention cleanup, and sign-aware DC circuit verification."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import io
import json
import math
from pathlib import Path

from PIL import Image

from app.db.models import CacheEntry, RequestLog, Upload, UsageCounter
from app.db.session import get_session_factory
from app.pipeline.cleanup import run_cleanup_once
from app.pipeline.limits import check_and_consume, compute_client_key
from app.schemas.formal import FormalProblem, NetlistItem
from app.schemas.solution import FinalAnswer
from app.tools.circuit_mna import solve_dc
from app.verify.circuit_checks import check_circuit


def _png() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (120, 80), (240, 240, 240)).save(b, format="PNG")
    return b.getvalue()


def _solve_req(text: str = "x^2 - 5x + 6 = 0", save: bool = False, upload_id: str | None = None) -> dict:
    return {
        "question": {"id": "q1", "latex": text, "plain_text": text, "subject": "math", "confidence": 0.95},
        "settings": {"mode": "detailed", "lang": "tr", "save_history": save},
        "upload_id": upload_id,
    }


def _final(text: str) -> dict:
    out: dict = {}
    ev = ""
    for line in text.splitlines():
        if line.startswith("event: "):
            ev = line[7:].strip()
        elif line.startswith("data: ") and ev == "final":
            out = json.loads(line[6:])
    return out


def _guest(auth_headers: dict, ip: str) -> dict:
    return {**auth_headers, "X-Client-Key": compute_client_key(ip, secret="test-ip-secret")}


def test_guest_solution_isolated_and_share_token_read_only(client, auth_headers):
    alice = _guest(auth_headers, "198.51.100.1")
    mallory = _guest(auth_headers, "198.51.100.66")

    r = client.post("/v1/solve", headers=alice, json=_solve_req())
    fin = _final(r.text)
    sol_id, token = fin["solution_id"], fin["share_token"]
    assert token

    assert client.get(f"/v1/solutions/{sol_id}", headers=alice).status_code == 200
    assert client.get(f"/v1/solutions/{sol_id}", headers=mallory).status_code == 403
    assert client.post(f"/v1/solutions/{sol_id}/chat", headers=mallory, json={"message": "selam"}).status_code == 403
    assert client.post(f"/v1/solutions/{sol_id}/feedback", headers=mallory, json={"rating": "down"}).status_code == 403
    assert client.get(f"/v1/solutions/{sol_id}?share=wrong", headers=mallory).status_code == 403

    shared = client.get(f"/v1/solutions/{sol_id}?share={token}", headers=mallory)
    assert shared.status_code == 200
    body = shared.json()
    assert body["read_only"] is True and body["messages"] == []
    # Share token never unlocks chat
    assert client.post(f"/v1/solutions/{sol_id}/chat?share={token}", headers=mallory, json={"message": "x"}).status_code == 403


def test_guest_upload_preview_isolated(client, auth_headers):
    alice = _guest(auth_headers, "198.51.100.2")
    mallory = _guest(auth_headers, "198.51.100.77")
    up = client.post("/v1/uploads", headers=alice, files={"file": ("a.png", _png(), "image/png")}).json()
    assert client.get(f"/v1/uploads/{up['upload_id']}/preview", headers=alice).status_code == 200
    assert client.get(f"/v1/uploads/{up['upload_id']}/preview", headers=mallory).status_code == 403
    r = client.post("/v1/extract", headers=mallory, json={"upload_id": up["upload_id"]})
    assert r.status_code == 403


def test_feedback_is_upserted(client, auth_headers):
    alice = _guest(auth_headers, "198.51.100.3")
    sol_id = _final(client.post("/v1/solve", headers=alice, json=_solve_req()).text)["solution_id"]
    a = client.post(f"/v1/solutions/{sol_id}/feedback", headers=alice, json={"rating": "up"}).json()
    b = client.post(f"/v1/solutions/{sol_id}/feedback", headers=alice, json={"rating": "down"}).json()
    assert a["id"] == b["id"] and b.get("updated") is True


def test_concurrent_quota_never_exceeds_limit(test_settings, db_session):
    factory = get_session_factory()

    def worker(_i: int) -> bool:
        db = factory()
        try:
            return check_and_consume(db, user_id=None, client_key="ck-race", settings=test_settings).allowed
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(worker, range(20)))
    assert sum(results) == test_settings.guest_daily_limit
    rows = db_session.query(UsageCounter).filter(UsageCounter.subject_key == "g:ck-race").all()
    assert len(rows) == 1 and rows[0].count == test_settings.guest_daily_limit


def test_preview_falls_back_to_db_bytes_after_disk_wipe(client, auth_headers, db_session):
    alice = _guest(auth_headers, "198.51.100.4")
    up = client.post("/v1/uploads", headers=alice, files={"file": ("a.png", _png(), "image/png")}).json()
    path = Path(db_session.get(Upload, up["upload_id"]).file_path)
    path.unlink()  # simulate Render container restart
    r = client.get(f"/v1/uploads/{up['upload_id']}/preview", headers=alice)
    assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    ext = client.post("/v1/extract", headers=alice, json={"upload_id": up["upload_id"]})
    assert ext.status_code == 200


def test_late_save_keeps_upload_and_delete_removes_it(client, auth_headers, db_session):
    user = {**auth_headers, "X-User-Id": "late-saver", "X-User-Email": "late@test.local"}
    up = client.post("/v1/uploads", headers=user, files={"file": ("a.png", _png(), "image/png")}).json()
    sol_id = _final(client.post("/v1/solve", headers=user, json=_solve_req(upload_id=up["upload_id"])).text)["solution_id"]

    assert client.patch(f"/v1/solutions/{sol_id}/save", headers=user, json={"saved": True}).json()["saved"] is True
    db_session.expire_all()
    row = db_session.get(Upload, up["upload_id"])
    assert row.saved is True

    run_cleanup_once(db_session, now=datetime.now(timezone.utc) + timedelta(hours=2))
    db_session.expire_all()
    assert db_session.get(Upload, up["upload_id"]) is not None

    assert client.delete(f"/v1/solutions/{sol_id}", headers=user).status_code == 200
    db_session.expire_all()
    assert db_session.get(Upload, up["upload_id"]) is None


def test_cleanup_prunes_stale_operational_rows(db_session):
    old = datetime.now(timezone.utc) - timedelta(days=120)
    db_session.add(UsageCounter(day="2000-01-01", subject_key="g:old", count=3))
    db_session.add(CacheEntry(cache_key="old-key", kind="solve", payload={}, prompt_version="v0", created_at=old))
    db_session.add(RequestLog(endpoint="/v1/solve", status_code=200, created_at=old))
    db_session.commit()
    stats = run_cleanup_once(db_session)
    assert stats["deleted_usage"] >= 1 and stats["deleted_cache"] >= 1 and stats["deleted_logs"] >= 1


def _formal(target: str, netlist: list[NetlistItem]) -> FormalProblem:
    return FormalProblem(kind="circuit_dc", checkable=True, netlist=netlist, circuit_target=target, tolerance_rel=0.01)


def test_dc_circuit_sign_convention_and_n0_ground():
    netlist = [
        NetlistItem(kind="V", name="V1", node_a="n1", node_b="n0", value=12.0),
        NetlistItem(kind="R", name="R1", node_a="n1", node_b="n0", value=4.0),
    ]
    res = solve_dc(netlist)
    assert math.isclose(res.branch_currents["V1"], 3.0, rel_tol=1e-9)  # delivered out of + terminal
    assert res.max_kcl_residual < 1e-9

    ok = check_circuit(_formal("I(V1)", netlist), FinalAnswer(latex="3", value=3.0, unit="A"))
    assert any(c.name == "circuit:mna:I(V1)" and c.passed for c in ok)

    wrong_sign_v = check_circuit(_formal("V(n0,n1)", netlist), FinalAnswer(latex="12", value=12.0, unit="V"))
    assert any(c.name.startswith("circuit:mna:V") and c.passed is False for c in wrong_sign_v)


def test_cropped_rotated_image_propagates_to_preview_solve_and_chat(client, auth_headers, db_session, test_settings):
    from app.pipeline.solve import load_upload_image_part
    from app.schemas.extraction import CropBox

    alice = _guest(auth_headers, "198.51.100.99")
    up = client.post("/v1/uploads", headers=alice, files={"file": ("diag.png", _png(), "image/png")}).json()
    uid = up["upload_id"]

    # Preview with rotation=90 and crop=10,10,40,30 produces a 40x30 PNG
    prev = client.get(f"/v1/uploads/{uid}/preview?rotation=90&crop=10,10,40,30", headers=alice)
    assert prev.status_code == 200
    with Image.open(io.BytesIO(prev.content)) as im:
        assert im.size == (40, 30)

    # Solve stores _crop & _rotation on SolutionRecord so follow-up chat also loads the cropped/rotated image
    req = {
        **_solve_req("Şekildeki açıyı bulunuz.", upload_id=uid),
        "crop": {"x": 10, "y": 10, "width": 40, "height": 30},
        "rotation": 90,
    }
    sol_id = _final(client.post("/v1/solve", headers=alice, json=req).text)["solution_id"]

    part = load_upload_image_part(
        db_session,
        upload_id=uid,
        user_id=None,
        client_key=alice["X-Client-Key"],
        s=test_settings,
        crop=CropBox(x=10, y=10, width=40, height=30),
        rotation=90,
    )
    assert part is not None and part.image_bytes
    with Image.open(io.BytesIO(part.image_bytes)) as im2:
        assert im2.size == (40, 30)

    c_resp = client.post(f"/v1/solutions/{sol_id}/chat", headers=alice, json={"message": "Şekildeki dik üçgeni açıklar mısın?"})
    assert c_resp.status_code == 200 and "done" in c_resp.text


def test_parse_expr_safe_blocks_code_execution_and_exponent_bombs():
    import pytest
    import sympy as sp
    from app.verify.sympy_checks import parse_expr_safe

    for payload in (
        "__import__('os').system('echo bad')",
        "().__class__.__base__",
        "lambda x: x",
        "9**9**9",
        "factorial(9999)",
        "open('/etc/passwd')",
    ):
        with pytest.raises(Exception):
            parse_expr_safe(payload)

    # Legitimate math, implicit multiplication, rationals, scientific notation, and LaTeX still parse cleanly
    assert sp.simplify(parse_expr_safe("2x^2 - 5x + 3") - (2 * sp.Symbol("x") ** 2 - 5 * sp.Symbol("x") + 3)) == 0
    assert sp.simplify(parse_expr_safe("(x-2)(x-3)") - ((sp.Symbol("x") - 2) * (sp.Symbol("x") - 3))) == 0
    assert parse_expr_safe("1/3") == sp.Rational(1, 3)
    assert math.isclose(float(sp.N(parse_expr_safe("1.6e-19 * 5"))), 8.0e-19, rel_tol=1e-9)
    assert math.isclose(float(sp.N(parse_expr_safe("log(8, 2)"))), 3.0, rel_tol=1e-9)


def test_expired_guest_records_rejected_immediately_before_sweeper(client, auth_headers, db_session):
    from app.db.models import SolutionRecord

    alice = _guest(auth_headers, "198.51.100.120")
    up = client.post("/v1/uploads", headers=alice, files={"file": ("e.png", _png(), "image/png")}).json()
    uid = up["upload_id"]
    sol_id = _final(client.post("/v1/solve", headers=alice, json=_solve_req(upload_id=uid)).text)["solution_id"]

    # Simulate Render sleeping past 1h expiry without cleanup loop running yet
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.get(Upload, uid).expires_at = past
    db_session.get(SolutionRecord, sol_id).expires_at = past
    db_session.commit()

    assert client.get(f"/v1/uploads/{uid}/preview", headers=alice).status_code == 404
    assert client.post("/v1/extract", headers=alice, json={"upload_id": uid}).status_code == 404
    assert client.get(f"/v1/solutions/{sol_id}", headers=alice).status_code == 404
    assert client.post(f"/v1/solutions/{sol_id}/chat", headers=alice, json={"message": "merhaba"}).status_code == 404


def test_sanitize_svg_blocks_entity_bombs_and_external_urls():
    from app.pipeline.safety import sanitize_svg

    bomb = """<!DOCTYPE svg [<!ENTITY a "1234567890"><!ENTITY b "&a;&a;">]><svg><text>&b;</text></svg>"""
    assert sanitize_svg(bomb) is None

    ext_url = '<svg viewBox="0 0 10 10"><line x1="0" y1="0" x2="5" y2="5" marker-end="url(https://evil.example/x)"/></svg>'
    cleaned_ext = sanitize_svg(ext_url)
    assert cleaned_ext is not None and "evil.example" not in cleaned_ext

    local_url = '<svg viewBox="0 0 10 10"><line x1="0" y1="0" x2="5" y2="5" marker-end="url(#arrow)"/></svg>'
    cleaned_local = sanitize_svg(local_url)
    assert cleaned_local is not None and "url(#arrow)" in cleaned_local


def test_admin_redacts_pii_and_privacy_export_works(client, auth_headers):
    user = {**auth_headers, "X-User-Id": "kvkk-u1", "X-User-Email": "kvkk@test.local"}
    r = client.post(
        "/v1/solve",
        headers=user,
        json=_solve_req("__mock_unverified__ ali@okul.edu.tr 10000000146 eylemsizlik", save=True),
    )
    sol_id = _final(r.text)["solution_id"]
    client.post(
        f"/v1/solutions/{sol_id}/feedback",
        headers=user,
        json={"rating": "down", "category": "other", "comment": "Bana veli@okul.edu.tr adresinden ulaşın"},
    )

    adm = {**auth_headers, "X-User-Id": "adm-1", "X-User-Email": "admin@test.local"}
    ov = client.get("/v1/admin/overview", headers=adm).json()
    raw_ov = json.dumps(ov, ensure_ascii=False)
    assert "ali@okul.edu.tr" not in raw_ov
    assert "veli@okul.edu.tr" not in raw_ov
    assert "10000000146" not in raw_ov

    exp = client.get("/v1/privacy/export", headers=user)
    assert exp.status_code == 200
    exp_json = exp.json()
    assert exp_json["policy_version"] == "2.0"
    assert any(s["id"] == sol_id for s in exp_json["solutions"])


def test_stream_parser_ignores_nested_or_string_steps():
    from app.pipeline.stream_parser import StepStreamParser

    payload = (
        '{"topic":"Test","analysis":{"question_intent":"Ignore \\"steps\\": [{\\"index\\":99}] in string"},'
        '"alternative":{"title":"Alt","summary":"s","steps":[{"index":88,"title":"wrong","explanation":"e"}]},'
        '"assumptions":["a1"],'
        '"steps":[{"index":1,"title":"Real Step","explanation":"ok","latex":"x=1","rule_used":"r"}]}'
    )
    p = StepStreamParser()
    events = []
    for i in range(0, len(payload), 17):
        events.extend(p.feed(payload[i : i + 17]))
    step_events = [v for k, v in events if k == "step"]
    assert len(step_events) == 1 and step_events[0]["index"] == 1


def test_deskew_shadow_tiling_and_pedagogical_local_solver():
    import cv2
    import numpy as np
    from app.pipeline.local_solver import try_solve_locally
    from app.pipeline.preprocess import bgr_to_png_bytes, deskew_bgr, preprocess_with_metrics
    from app.pipeline.tiling import make_tiles
    from app.schemas.extraction import ExtractedQuestion
    from app.schemas.solution import SolveRequest

    # 1. Coherent tilted text lines (4 lines tilted by +4 deg) get deskewed
    page = np.full((500, 700, 3), 245, dtype=np.uint8)
    for idx, y0 in enumerate((110, 180, 250, 320)):
        cv2.putText(page, f"Soru {idx+1}: 2x + 5 = 17 ise x degeri kactir?", (60, y0), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (25, 25, 25), 2)
    mat = cv2.getRotationMatrix2D((350.0, 250.0), -4.0, 1.0)
    tilted = cv2.warpAffine(page, mat, (700, 500), borderValue=(245, 245, 245))
    _straight, detected_skew = deskew_bgr(tilted)
    assert 2.5 <= abs(detected_skew) <= 5.5

    # Single geometric triangle must NOT trigger false text deskewing
    tri = np.full((400, 400, 3), 255, dtype=np.uint8)
    pts = np.array([[80, 320], [320, 320], [200, 110]], dtype=np.int32)
    cv2.polylines(tri, [pts], isClosed=True, color=(20, 20, 20), thickness=3)
    _tri_out, tri_skew = deskew_bgr(tri)
    assert tri_skew == 0.0

    # 2. Shadowed image preprocesses cleanly and 2048px normalized photo now triggers 4 zoomed tiles
    hi = np.full((1500, 2048, 3), 240, dtype=np.uint8)
    # Simulate phone shadow on right half
    hi[:, 1024:] = (hi[:, 1024:] * 0.65).astype(np.uint8)
    cv2.putText(hi, "f(x) = 3x^3 - 4x + 7", (200, 400), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (20, 20, 20), 3)
    prep = preprocess_with_metrics(bgr_to_png_bytes(hi))
    tiles = make_tiles(prep.enhanced_png, original_longest_side=2048)
    assert len(tiles) == 4

    # 3. Pedagogical local solver produces `why`, term-by-term derivative steps, and `key_takeaway`
    q_deriv = ExtractedQuestion(id="qd", latex="3x^3 - 4x + 7 türevini al", plain_text="3x^3 - 4x + 7 türevini bulunuz", subject="math", confidence=0.99)
    hit = try_solve_locally(SolveRequest(question=q_deriv))
    assert hit is not None
    sol, _eng = hit
    assert len(sol.steps) == 2
    assert all(st.why for st in sol.steps)
    assert sol.key_takeaway


def _make_pdf_bytes(page_sizes: list[tuple[int, int]]) -> bytes:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument.new()
    try:
        for pw, ph in page_sizes:
            p = doc.new_page(pw, ph)
            p.close()
        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()
    finally:
        doc.close()


def test_multipage_pdf_upload_polyglot_block_and_page_selection(client, auth_headers):
    alice = _guest(auth_headers, "198.51.100.201")
    pdf_bytes = _make_pdf_bytes([(300, 400), (500, 300), (400, 400)])

    # Page 1 upload rasterizes cleanly to PNG
    r1 = client.post(
        "/v1/uploads",
        headers=alice,
        files={"file": ("deneme.pdf", pdf_bytes, "application/pdf")},
        data={"page": "1"},
    )
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["original_kind"] == "pdf"
    assert b1["page_count"] == 3 and b1["current_page"] == 1
    prev1 = client.get(f"/v1/uploads/{b1['upload_id']}/preview", headers=alice)
    assert prev1.status_code == 200 and prev1.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Page 2 upload selects landscape page 2
    r2 = client.post(
        "/v1/uploads",
        headers=alice,
        files={"file": ("deneme.pdf", pdf_bytes, "application/pdf")},
        data={"page": "2"},
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["current_page"] == 2 and b2["width"] > b2["height"]

    # Out-of-range page rejected cleanly
    r_bad_page = client.post(
        "/v1/uploads",
        headers=alice,
        files={"file": ("deneme.pdf", pdf_bytes, "application/pdf")},
        data={"page": "9"},
    )
    assert r_bad_page.status_code == 400

    # HTML+PDF polyglot prepended with script bytes is rejected by magic-byte sniffer
    polyglot = b"<html><script>alert(1)</script></html>" + pdf_bytes
    r_poly = client.post(
        "/v1/uploads",
        headers=alice,
        files={"file": ("evil.pdf", polyglot, "application/pdf")},
    )
    assert r_poly.status_code == 400

    # Corrupt PDF rejected cleanly without crashing
    r_corrupt = client.post(
        "/v1/uploads",
        headers=alice,
        files={"file": ("broken.pdf", b"%PDF-1.7\nnot-a-valid-pdf-stream", "application/pdf")},
    )
    assert r_corrupt.status_code == 400


def test_ddos_shield_payload_caps_burst_limits_and_lru_bound(client, auth_headers):
    from app.security_middleware import _BoundedSlidingLimiter

    attacker = _guest(auth_headers, "203.0.113.250")
    normal_student = _guest(auth_headers, "203.0.113.251")

    # 1. Defensive headers present
    h_resp = client.get("/health")
    assert h_resp.headers.get("x-content-type-options") == "nosniff"
    assert h_resp.headers.get("x-frame-options") == "DENY"

    # 2. Oversized URI (>4096 bytes) blocked with 414
    assert client.get("/v1/history?" + ("a" * 5000), headers=attacker).status_code == 414

    # 3. Header flood (>100 headers) blocked with 431
    many_headers = {**attacker, **{f"X-Flood-{i}": "1" for i in range(105)}}
    assert client.get("/v1/history", headers=many_headers).status_code == 431

    # 4. Oversized JSON payload (>256 KB) blocked at ASGI stream level with 413
    huge_json = json.dumps({"upload_id": "x" * (300 * 1024)})
    r_big = client.post(
        "/v1/extract",
        headers={**attacker, "Content-Type": "application/json"},
        content=huge_json,
    )
    assert r_big.status_code == 413

    # 5. Per-client heavy burst limit triggers 429 for attacker without affecting normal_student
    codes = [
        client.post("/v1/extract", headers=attacker, json={"upload_id": "missing"}).status_code
        for _ in range(32)
    ]
    assert 429 in codes
    # Innocent student on another IP is completely unaffected (gets normal 404 for missing upload_id, not 429)
    assert client.post("/v1/extract", headers=normal_student, json={"upload_id": "missing"}).status_code == 404

    # 6. Memory-bounded LRU rate limiter never grows past max_keys under spoofed-IP botnet flood
    lim = _BoundedSlidingLimiter(max_keys=16)
    for idx in range(200):
        lim.allow(f"bot-{idx}", limit=5, now_ts=10.0)
    assert len(lim._windows) <= 16

    # 7. Unauthenticated direct caller rotating fake X-Client-Key headers CANNOT bypass burst limit
    # (middleware ignores X-Client-Key unless X-Internal-Token is valid, keying on peer socket IP instead)
    from app.security_middleware import reset_security_shield_state
    reset_security_shield_state()
    spoof_codes = [
        client.post("/v1/extract", headers={"X-Client-Key": f"fake-{i}"}, json={"upload_id": "missing"}).status_code
        for i in range(32)
    ]
    assert 429 in spoof_codes
    assert all(c in (401, 429) for c in spoof_codes)

    # 8. Hybrid user_id + IP limiting: student A flooding from a shared IP gets 429,
    # while signed-in student B on the EXACT SAME IP/X-Client-Key is completely unaffected
    reset_security_shield_state()
    shared_ck = compute_client_key("198.51.100.55", secret="test-ip-secret")
    student_a = {**auth_headers, "X-Client-Key": shared_ck, "X-User-Id": "student-a"}
    student_b = {**auth_headers, "X-Client-Key": shared_ck, "X-User-Id": "student-b"}
    a_codes = [client.post("/v1/extract", headers=student_a, json={"upload_id": "missing"}).status_code for _ in range(32)]
    assert 429 in a_codes
    assert client.post("/v1/extract", headers=student_b, json={"upload_id": "missing"}).status_code == 404


def test_free_account_archive_expires_after_24_hours(client, auth_headers, db_session):
    from app.db.models import SolutionRecord

    user = {**auth_headers, "X-User-Id": "archive-24h", "X-User-Email": "arch@test.local"}
    up = client.post("/v1/uploads", headers=user, files={"file": ("a.png", _png(), "image/png")}).json()
    uid = up["upload_id"]
    req = _solve_req(save=True, upload_id=uid)
    sol_id = _final(client.post("/v1/solve", headers=user, json=req).text)["solution_id"]

    # Survives past 1h unsaved window (checked at +2h)
    now = datetime.now(timezone.utc)
    run_cleanup_once(db_session, now=now + timedelta(hours=2))
    db_session.expire_all()
    assert db_session.get(SolutionRecord, sol_id) is not None
    assert db_session.get(Upload, uid) is not None

    # Automatically expires and gets swept after 24h (checked at +25h)
    stats = run_cleanup_once(db_session, now=now + timedelta(hours=25))
    assert stats["deleted_solutions"] >= 1 and stats["deleted_uploads"] >= 1
    db_session.expire_all()
    assert db_session.get(SolutionRecord, sol_id) is None
    assert db_session.get(Upload, uid) is None







