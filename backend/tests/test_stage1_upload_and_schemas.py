"""Stage 1 tests: health, PII log redaction, magic bytes, EXIF/GPS strip, HEIC, polyglot, tiling, faces, schemas."""
from __future__ import annotations

import io
import logging

import cv2
import numpy as np
from PIL import Image
import pillow_heif
import pytest

from app.logging import RedactingFilter, redact
from app.pipeline.tiling import make_tiles
from app.pipeline.upload_validation import UploadValidationError, normalize_image, sniff_type
from app.schemas.extraction import ExtractionResult
from app.schemas.solution import Solution
from app.tools.faces import detect_faces


def _png_bytes(w: int = 200, h: int = 120, color=(255, 255, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_redacting_filter_masks_email_ip_tckn():
    sample = "User ali.veli@example.com from 192.168.1.42 with ID 10000000146 sent " + "A" * 240
    cleaned = redact(sample)
    assert "ali.veli@example.com" not in cleaned
    assert "192.168.1.42" not in cleaned
    assert "10000000146" not in cleaned
    assert "[EMAIL]" in cleaned and "[IP]" in cleaned and "[ID]" in cleaned and "[BLOB]" in cleaned

    rec = logging.LogRecord("t", logging.INFO, "", 0, "mail=%s", ("x@y.com",), None)
    RedactingFilter().filter(rec)
    assert "x@y.com" not in rec.getMessage()


def test_magic_bytes_each_format():
    jpg_buf = io.BytesIO()
    Image.new("RGB", (20, 20), (10, 20, 30)).save(jpg_buf, format="JPEG")
    assert sniff_type(jpg_buf.getvalue()) == "jpeg"

    assert sniff_type(_png_bytes(20, 20)) == "png"

    webp_buf = io.BytesIO()
    Image.new("RGB", (20, 20), (10, 20, 30)).save(webp_buf, format="WEBP")
    assert sniff_type(webp_buf.getvalue()) == "webp"

    heif_buf = io.BytesIO()
    heif_img = pillow_heif.from_pillow(Image.new("RGB", (24, 24), (10, 20, 30)))
    heif_img.save(heif_buf, format="HEIF")
    assert sniff_type(heif_buf.getvalue()) == "heic"


def test_pdf_renamed_jpg_rejected(client, auth_headers):
    # Unsupported script/executable disguised as .jpg is strictly rejected by magic bytes
    fake_exe = b"MZ\x90\x00\x03\x00\x00\x00<html><script>alert(1)</script></html>"
    assert sniff_type(fake_exe) is None
    r_exe = client.post(
        "/v1/uploads",
        headers=auth_headers,
        files={"file": ("homework.jpg", fake_exe, "image/jpeg")},
    )
    assert r_exe.status_code == 400
    assert r_exe.json()["detail"]["code"] == "unsupported_format"

    # Real PDF magic bytes are now intentionally supported and validated by PDFium (malformed PDFs rejected)
    bad_pdf = b"%PDF-1.7\n1 0 obj <<>> endobj\n%%EOF"
    assert sniff_type(bad_pdf) == "pdf"
    r_pdf = client.post(
        "/v1/uploads",
        headers=auth_headers,
        files={"file": ("homework.jpg", bad_pdf, "image/jpeg")},
    )
    assert r_pdf.status_code == 400
    assert r_pdf.json()["detail"]["code"] == "corrupt_pdf"


def test_over_10mb_rejected_413(client, auth_headers):
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (10 * 1024 * 1024 + 10)
    r = client.post(
        "/v1/uploads",
        headers=auth_headers,
        files={"file": ("huge.png", big, "image/png")},
    )
    assert r.status_code == 413


def test_heic_orientation_and_gps_stripped():
    # Create a 60x30 image with EXIF Orientation=6 (90 CW) + GPSInfo tag inside HEIC
    im = Image.new("RGB", (60, 30), (240, 240, 240))
    exif = Image.Exif()
    exif[274] = 6  # Orientation: Rotate 90 CW -> normalized should become 30x60
    exif[34853] = {1: "N", 2: (41.0, 0.0, 0.0)}  # GPSInfo
    heif_buf = io.BytesIO()
    heif_img = pillow_heif.from_pillow(im)
    heif_img.save(heif_buf, format="HEIF", exif=exif.tobytes())

    norm = normalize_image(heif_buf.getvalue())
    assert norm.original_kind == "heic"
    assert norm.width == 30 and norm.height == 60
    out_im = Image.open(io.BytesIO(norm.png_bytes))
    assert len(out_im.getexif()) == 0
    assert "exif" not in out_im.info


def test_polyglot_png_trailing_zip_removed():
    raw_png = _png_bytes(40, 40)
    polyglot = raw_png + b"PK\x03\x04FAKE_ZIP_PAYLOAD_SECRET"
    norm = normalize_image(polyglot)
    assert b"PK\x03\x04" not in norm.png_bytes
    assert b"FAKE_ZIP_PAYLOAD_SECRET" not in norm.png_bytes


def test_longest_side_2048():
    big = _png_bytes(3000, 1500)
    norm = normalize_image(big)
    assert norm.width == 2048
    assert norm.height == 1024


def test_tiles_cover_image_with_overlap():
    img = _png_bytes(2048, 2048)
    tiles = make_tiles(img, original_longest_side=3200)
    assert len(tiles) == 4
    # Left and right tiles overlap around x=0.5
    assert tiles[0].bbox_norm[2] > 0.5 and tiles[1].bbox_norm[0] < 0.5
    # Low-res image produces no tiles
    assert make_tiles(_png_bytes(800, 600), original_longest_side=800) == []


def test_face_fixture_sets_pii_flag():
    # Draw a synthetic skin-colored oval with two dark eye spots on a white background
    canvas = np.full((300, 300, 3), 255, dtype=np.uint8)
    # BGR skin color ~(130, 165, 215) -> YCrCb inside skin range
    cv2.ellipse(canvas, (150, 150), (55, 75), 0, 0, 360, (130, 165, 215), -1)
    cv2.circle(canvas, (130, 130), 8, (30, 30, 30), -1)
    cv2.circle(canvas, (170, 130), 8, (30, 30, 30), -1)
    cv2.ellipse(canvas, (150, 180), (18, 6), 0, 0, 180, (60, 60, 120), 2)
    ok, enc = cv2.imencode(".png", canvas)
    assert ok
    boxes = detect_faces(enc.tobytes())
    assert len(boxes) >= 1


def test_spec_example_json_validates():
    ext = ExtractionResult.model_validate(
        {
            "questions": [
                {
                    "id": "q1",
                    "latex": "2x + 3 = 7",
                    "plain_text": "2x + 3 = 7",
                    "subject": "math",
                    "confidence": 0.95,
                    "warnings": [],
                }
            ]
        }
    )
    assert ext.questions[0].subject == "math"

    sol = Solution.model_validate(
        {
            "topic": "Lineer denklemler",
            "difficulty": "easy",
            "assumptions": [],
            "steps": [{"index": 1, "title": "Çıkar", "explanation": "Her iki taraftan 3 çıkar", "latex": "2x=4", "rule_used": "Eşitlik"}],
            "final_answer": {"latex": "x=2", "value": 2, "unit": "", "sig_figs": 1},
            "verification": {"method": "SymPy", "status": "verified", "detail": "ok"},
            "common_mistakes": [],
            "similar_problem": "3x + 1 = 10",
        }
    )
    assert sol.final_answer.value == 2


def test_invalid_confidence_rejected():
    with pytest.raises(Exception):
        ExtractionResult.model_validate(
            {
                "questions": [
                    {"id": "q1", "latex": "x", "plain_text": "x", "subject": "math", "confidence": 1.5}
                ]
            }
        )
