"""Locust load test for 50 concurrent users against the FastAPI mock backend.
Run from backend/:
    .\\.venv\\Scripts\\locust -f loadtest/locustfile.py --host http://127.0.0.1:8000 --headless -u 50 -r 10 -t 30s
Note: real LLM throughput is bounded by provider quota; this validates server concurrency, SSE, and DB handling.
"""
from __future__ import annotations

import os
import uuid
from locust import HttpUser, between, task

TOKEN = os.getenv("INTERNAL_TOKEN", "dev-internal-token-change-me")


class SolverUser(HttpUser):
    wait_time = between(0.2, 0.8)

    @task(1)
    def health(self) -> None:
        self.client.get("/health")

    @task(4)
    def solve_stream(self) -> None:
        client_key = uuid.uuid4().hex
        headers = {"X-Internal-Token": TOKEN, "X-Client-Key": client_key}
        payload = {
            "question": {
                "id": "q1",
                "latex": "x^2 - 5x + 6 = 0",
                "plain_text": "x^2 - 5x + 6 = 0",
                "subject": "math",
                "confidence": 0.95,
            },
            "settings": {"mode": "detailed", "lang": "tr"},
        }
        with self.client.post("/v1/solve", json=payload, headers=headers, catch_response=True) as res:
            if res.status_code != 200 or "event: done" not in res.text:
                res.failure(f"Bad SSE response: {res.status_code}")
            else:
                res.success()
