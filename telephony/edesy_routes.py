"""Standalone Edesy extraction receiver, isolated from Bolna call recovery."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
from datetime import date
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import FastAPI, Header, HTTPException, Request

from db.database import PostgresStore

# This receiver stages general farmer intake and hands confirmed, complete
# listings to the separately running Bolna buyer-call service.

_MAX_WEBHOOK_BYTES = 1_000_000
_CALL_REFERENCE = re.compile(r"^[A-Za-z0-9_-]{1,150}$")
_TEXT_FIELDS = {
    "crop": 100,
    "village": 150,
    "quality_grade": 150,
}
_OPTIONAL_TEXT_FIELDS = {"pickup_arrangement": 300}
_NUMERIC_FIELDS = {"quantity_quintal", "minimum_price_per_quintal"}
_DATE_FIELD = "harvest_date"
_CONFIRMATION_FIELD = "farmer_confirmed"
_PICKUP_BOOLEAN_FIELD = "pickup_preferred"


def create_edesy_app(*, store: PostgresStore | None = None) -> FastAPI:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if store is None:
        if not database_url:
            raise RuntimeError("DATABASE_URL is required for the Edesy intake receiver")
        store = PostgresStore(database_url)
        store.create_schema()

    app = FastAPI(title="Krishi Awaaz Edesy Intake Receiver", version="0.2.0")
    app.state.store = store

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "provider": "edesy-intake"}

    @app.post("/webhooks/edesy")
    async def receive_edesy_event(
        request: Request,
        x_webhook_signature: str | None = Header(default=None),
    ) -> dict[str, str]:
        secret = os.getenv("EDESY_WEBHOOK_SECRET", "").strip()
        if not secret:
            raise HTTPException(status_code=503, detail="Edesy webhook secret is not configured")

        raw_body = await request.body()
        if len(raw_body) > _MAX_WEBHOOK_BYTES:
            raise HTTPException(status_code=413, detail="Webhook payload is too large")
        if not x_webhook_signature or not _verify_signature(raw_body, x_webhook_signature, secret):
            raise HTTPException(status_code=401, detail="Invalid webhook signature")
        try:
            event = json.loads(raw_body)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise HTTPException(status_code=400, detail="Webhook body must be JSON") from exc
        if not isinstance(event, dict):
            raise HTTPException(status_code=400, detail="Webhook body must be a JSON object")

        data = event.get("data") if isinstance(event.get("data"), dict) else event
        event_type = event.get("type") or event.get("event_type") or data.get("event_type")
        if event_type not in {"call.analyzed", "call.extracted"}:
            return {"status": "ignored_event"}
        extracted = data.get("extracted_data")
        if not isinstance(extracted, dict):
            extracted = data
        conversation_id = data.get("conversation_id") or data.get("call_id")
        if not isinstance(conversation_id, str) or not _CALL_REFERENCE.fullmatch(conversation_id):
            return {"status": "ignored_missing_conversation_id"}

        accepted_keys = {
            *_TEXT_FIELDS, *_OPTIONAL_TEXT_FIELDS, *_NUMERIC_FIELDS, _DATE_FIELD,
            _CONFIRMATION_FIELD, _PICKUP_BOOLEAN_FIELD,
        }
        if not any(key in extracted for key in accepted_keys):
            return {"status": "accepted_no_extraction"}

        # Keep only the general produce-listing fields and explicit confirmation.
        # This deliberately does not store transcripts, phone numbers, summaries,
        # recordings, or unrelated provider payload fields.
        extraction = {key: extracted[key] for key in accepted_keys if key in extracted}
        pickup_arrangement = extracted.get("pickup_arrangement")
        if isinstance(pickup_arrangement, str):
            pickup_arrangement = pickup_arrangement.strip() or None
            if pickup_arrangement and len(pickup_arrangement) > _OPTIONAL_TEXT_FIELDS["pickup_arrangement"]:
                pickup_arrangement = None
        else:
            pickup_arrangement = None
        extraction["pickup_arrangement"] = pickup_arrangement
        confirmation = extracted.get(_CONFIRMATION_FIELD)
        # Only a JSON boolean true counts as consent; strings and other truthy
        # values must never authorize a later handoff.
        extraction[_CONFIRMATION_FIELD] = confirmation if isinstance(confirmation, bool) else None
        pickup_preferred = extracted.get(_PICKUP_BOOLEAN_FIELD)
        extraction[_PICKUP_BOOLEAN_FIELD] = pickup_preferred if isinstance(pickup_preferred, bool) else None

        # Intake completeness is checked before any Bolna buyer-call handoff.
        if not _is_complete_general_listing(extraction):
            status = "staged_incomplete"
        elif extraction[_CONFIRMATION_FIELD] is True:
            status = "staged_confirmed_intake"
        elif extraction[_CONFIRMATION_FIELD] is False:
            status = "staged_confirmation_rejected"
        else:
            status = "staged_confirmation_missing"

        provider_event_id = event.get("id")
        event_key_source = (
            provider_event_id
            if isinstance(provider_event_id, str) and provider_event_id
            else raw_body
        )
        event_key = hashlib.sha256(
            event_key_source.encode("utf-8")
            if isinstance(event_key_source, str)
            else event_key_source
        ).hexdigest()
        inserted = store.stage_edesy_intake_event(
            event_key=event_key,
            conversation_id=conversation_id,
            event_type=str(event_type),
            agent_id=str(data["agent_id"]) if data.get("agent_id") is not None else None,
            extraction=extraction,
            status=status,
        )
        if status != "staged_confirmed_intake":
            return {"status": "staged" if inserted else "duplicate", "intake_status": status}

        prior = store.get_edesy_intake_event(event_key)
        if prior and prior["status"] in {"bolna_started", "bolna_already_started"}:
            return {"status": "already_dispatched", "intake_status": prior["status"]}

        store.update_edesy_intake_event_status(event_key, "bolna_handoff_pending")
        bolna_url = os.getenv("BOLNA_INTERNAL_URL", "http://127.0.0.1:8000").rstrip("/")
        tool_token = os.getenv("BOLNA_TOOL_TOKEN", "").strip()
        if not tool_token:
            store.update_edesy_intake_event_status(event_key, "bolna_handoff_needs_configuration")
            raise HTTPException(status_code=503, detail="Bolna handoff is not configured; retry later")

        bolna_payload = {
            "call_sid": "edesy-" + hashlib.sha256(conversation_id.encode("utf-8")).hexdigest(),
            "crop": extraction["crop"],
            "quantity_quintal": extraction["quantity_quintal"],
            "minimum_price_per_quintal": extraction["minimum_price_per_quintal"],
            "village": extraction["village"],
            "quality_grade": extraction["quality_grade"],
            "harvest_date": extraction["harvest_date"],
            "pickup_preferred": extraction["pickup_preferred"],
            "pickup_arrangement": extraction["pickup_arrangement"],
            "farmer_confirmed": True,
        }
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(12.0)) as client:
                response = await client.post(
                    f"{bolna_url}/integrations/edesy/start-demo",
                    headers={"Authorization": f"Bearer {tool_token}"},
                    json=bolna_payload,
                )
        except httpx.HTTPError as exc:
            store.update_edesy_intake_event_status(event_key, "bolna_handoff_failed")
            raise HTTPException(status_code=503, detail="Bolna handoff failed; Edesy may retry") from exc

        if response.status_code == 422:
            # Invalid or unsupported scenario data is not transient. Preserve the
            # confirmed intake for review and avoid retry loops.
            store.update_edesy_intake_event_status(event_key, "bolna_handoff_rejected")
            return {"status": "staged", "intake_status": "bolna_handoff_rejected"}
        if response.status_code >= 500 or response.status_code in {401, 403, 404}:
            store.update_edesy_intake_event_status(event_key, "bolna_handoff_failed")
            raise HTTPException(status_code=503, detail="Bolna handoff failed; Edesy may retry")
        if response.status_code >= 400:
            store.update_edesy_intake_event_status(event_key, "bolna_handoff_rejected")
            return {"status": "staged", "intake_status": "bolna_handoff_rejected"}
        try:
            handoff = response.json()
        except ValueError:
            handoff = {}
        handoff_status = handoff.get("status") if isinstance(handoff, dict) else None
        final_status = "bolna_already_started" if handoff_status == "already_started" else "bolna_started"
        store.update_edesy_intake_event_status(event_key, final_status)
        return {"status": "dispatched", "intake_status": final_status}

    return app


def _is_complete_general_listing(extraction: dict[str, object]) -> bool:
    """Return whether every general farmer-provided listing field is valid."""
    for field, max_length in _TEXT_FIELDS.items():
        value = extraction.get(field)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_length:
            return False

    harvest_date = extraction.get(_DATE_FIELD)
    if not isinstance(harvest_date, str):
        return False
    try:
        date.fromisoformat(harvest_date.strip())
    except ValueError:
        return False

    for field in _NUMERIC_FIELDS:
        value = extraction.get(field)
        if isinstance(value, bool) or value is None:
            return False
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError):
            return False
        if not number.is_finite() or number <= 0:
            return False
    return isinstance(extraction.get(_PICKUP_BOOLEAN_FIELD), bool)


def _verify_signature(raw_body: bytes, signature_header: str, secret: str) -> bool:
    """Verify Edesy's HMAC-SHA256 signature and five-minute timestamp."""
    parts: dict[str, str] = {}
    for item in signature_header.split(","):
        key, separator, value = item.strip().partition("=")
        if not separator or key in parts:
            return False
        parts[key] = value
    timestamp = parts.get("t", "")
    signature = parts.get("v1", "")
    if not timestamp.isdigit() or not re.fullmatch(r"[0-9a-fA-F]{64}", signature):
        return False
    if abs(int(time.time()) - int(timestamp)) > 300:
        return False
    signed = timestamp.encode("ascii") + b"." + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature.lower(), expected)
