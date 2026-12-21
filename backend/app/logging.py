"""JSON logging with PII redaction. Question text and image bytes are never logged."""
from __future__ import annotations

import json
import logging
import re
import sys
import time

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6 = re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){2,7}[0-9a-fA-F]{1,4}\b")
_TCKN = re.compile(r"\b[1-9]\d{10}\b")
_B64 = re.compile(r"[A-Za-z0-9+/]{200,}={0,2}")
_PHONE = re.compile(r"\+?\d[\d \-]{9,}\d")


def redact(text: str) -> str:
    text = _B64.sub("[BLOB]", text)
    text = _EMAIL.sub("[EMAIL]", text)
    text = _IPV6.sub("[IP]", text)
    text = _IPV4.sub("[IP]", text)
    text = _TCKN.sub("[ID]", text)
    text = _PHONE.sub("[PHONE]", text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        record.msg = redact(msg)
        record.args = ()
        extra = getattr(record, "data", None)
        if isinstance(extra, dict):
            record.data = {k: redact(str(v)) for k, v in extra.items()}
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        data = getattr(record, "data", None)
        if isinstance(data, dict):
            payload.update(data)
        if record.exc_info:
            payload["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    for h in list(root.handlers):
        if getattr(h, "_adimadim", False):
            root.removeHandler(h)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RedactingFilter())
    handler._adimadim = True  # type: ignore[attr-defined]
    root.addHandler(handler)
    root.setLevel(level)


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not any(isinstance(f, RedactingFilter) for f in logger.filters):
        logger.addFilter(RedactingFilter())
    return logger
