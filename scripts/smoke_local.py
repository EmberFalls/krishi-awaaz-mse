#!/usr/bin/env python3
"""Local-only API contract smoke checks; never calls external providers."""

from __future__ import annotations

import json
import os
import sys
from datetime import date, timedelta
from urllib.parse import urlparse

import httpx
from sqlalchemy import create_engine, text

TOOL_TOKEN = "smoke-test-tool-token-not-secret"
SENTINEL = "exotel-integration-test"


def looks_real(value: str) -> bool:
    if not value.strip():
        return False
    import re

    return not bool(re.search(r"(?i)(dummy|test|example|replace|your|changeme|smoke)", value))


def main() -> int:
    if os.getenv("SMOKE_TEST_MODE") != "1":
        print("FAIL: set SMOKE_TEST_MODE=1 for the local app and this script")
        return 2
    if looks_real(os.getenv("BOLNA_API_KEY", "")) or looks_real(os.getenv("TELEGRAM_BOT_TOKEN", "")):
        print("FAIL: remove real-looking BOLNA_API_KEY and TELEGRAM_BOT_TOKEN values first")
        return 2
    base_url = os.getenv("SMOKE_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        print("FAIL: SMOKE_BASE_URL must point to localhost")
        return 2
    database_url = os.getenv("DATABASE_URL", "")
    if not database_url:
        print("FAIL: DATABASE_URL is required to verify that the sentinel created no run")
        return 2

    payload: dict[str, object] = {
        "call_sid": SENTINEL,
        "crop": "onion",
        "quantity_quintal": "10",
        "minimum_price_per_quintal": "1800",
        "village": "Smoke Test Village",
        "quality_grade": "Grade A",
        "harvest_date": date.today().isoformat(),
        "pickup_preferred": "true",
    }
    results: list[tuple[str, bool]] = []

    def record(label: str, passed: bool, detail: str = "") -> None:
        results.append((label, passed))
        state = "PASS" if passed else "FAIL"
        print(f"{state}: {label}" + (f" — {detail}" if detail else ""))

    try:
        with httpx.Client(base_url=base_url, timeout=5.0) as client:
            health = client.get("/healthz")
            try:
                health_body = health.json()
            except ValueError:
                health_body = {"body": health.text[:500]}
            print("Health response:", json.dumps(health_body, ensure_ascii=False))
            record("GET /healthz", health.status_code == 200, f"HTTP {health.status_code}")

            auth_headers = {"Authorization": f"Bearer {TOOL_TOKEN}"}
            accepted = client.post("/integrations/exotel/start-demo", json=payload, headers=auth_headers)
            try:
                accepted_body = accepted.json()
            except ValueError:
                accepted_body = {}
            no_run_row = False
            try:
                engine = create_engine(database_url)
                with engine.connect() as connection:
                    no_run_row = connection.scalar(
                        text("SELECT count(*) FROM bolna_demo_runs WHERE inbound_call_sid = :sid"),
                        {"sid": SENTINEL},
                    ) == 0
                engine.dispose()
            except Exception:
                no_run_row = False
            record(
                "authenticated sentinel validates without run_id or DB row",
                accepted.status_code == 200
                and accepted_body.get("status") == "validated"
                and "run_id" not in accepted_body
                and no_run_row,
                f"HTTP {accepted.status_code}; DB row absent={no_run_row}",
            )

            missing = client.post("/integrations/exotel/start-demo", json=payload)
            record("missing token rejected", missing.status_code in {401, 403}, f"HTTP {missing.status_code}")
            wrong = client.post(
                "/integrations/exotel/start-demo", json=payload,
                headers={"Authorization": "Bearer smoke-test-wrong-token"},
            )
            record("wrong token rejected", wrong.status_code in {401, 403}, f"HTTP {wrong.status_code}")

            invalid_cases = [
                ("unsupported crop rejected", {**payload, "crop": "wheat"}),
                ("whitespace village rejected", {**payload, "village": "   "}),
                ("future harvest date rejected", {
                    **payload, "harvest_date": (date.today() + timedelta(days=1)).isoformat()
                }),
            ]
            for label, invalid_payload in invalid_cases:
                response = client.post(
                    "/integrations/exotel/start-demo", json=invalid_payload, headers=auth_headers
                )
                record(label, response.status_code == 422, f"HTTP {response.status_code}")
    except httpx.HTTPError:
        record("local app reachable", False, "request to localhost failed")

    failed = [label for label, passed in results if not passed]
    print(f"\nSmoke checks: {len(results) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
