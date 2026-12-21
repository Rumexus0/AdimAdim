"""Content-addressed DB cache (SHA-256 + crop + rotation + prompt version + mode + edits).
Privacy invariant: CacheEntry NEVER stores user_id, client_key, or history metadata."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import CacheEntry


def make_cache_key(kind: str, parts: dict[str, Any]) -> str:
    canonical = json.dumps({"kind": kind, **parts}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"{kind}:{digest}"


def cache_get(db: Session, key: str) -> dict | None:
    row = db.get(CacheEntry, key)
    return row.payload if row is not None else None


def cache_set(db: Session, key: str, kind: str, payload: dict, prompt_version: str) -> None:
    existing = db.get(CacheEntry, key)
    if existing is not None:
        existing.payload = payload
        existing.prompt_version = prompt_version
    else:
        db.add(CacheEntry(cache_key=key, kind=kind, payload=payload, prompt_version=prompt_version))
    db.commit()
