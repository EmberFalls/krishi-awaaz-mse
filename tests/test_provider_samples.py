"""Optional parsing checks for sanitized real provider payloads."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telephony.bolna_routes import _extract_buyer_reply, _validate_execution_payload

SAMPLES_DIR = Path(__file__).parents[1] / "docs" / "samples"
SAMPLES = sorted(SAMPLES_DIR.glob("bolna_webhook_*.json")) + sorted(
    SAMPLES_DIR.glob("bolna_execution_*.json")
)


@pytest.mark.parametrize("sample_path", SAMPLES or [None], ids=lambda path: path.name if path else "no-samples")
@pytest.mark.skipif(not SAMPLES, reason="No sanitized docs/samples/bolna_*.json provider samples are present.")
def test_sanitized_provider_sample_parses_through_execution_and_extraction_validation(sample_path) -> None:
    assert sample_path is not None
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    execution_id = payload.get("id") if isinstance(payload, dict) else None
    agent_id = payload.get("agent_id") if isinstance(payload, dict) else None
    parsed = _validate_execution_payload(payload, execution_id, agent_id)
    if isinstance(parsed.get("extracted_data"), dict):
        _extract_buyer_reply(parsed)
