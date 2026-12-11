from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any, ClassVar, Self

from fastapi.testclient import TestClient

from telephony import edesy_routes
from telephony.edesy_routes import create_edesy_app

WEBHOOK_SECRET = "local-edesy-webhook-secret"
TOOL_TOKEN = "local-bolna-tool-token-long-enough-123456"


class FakeStore:
    def __init__(self) -> None:
        self.events: dict[str, dict[str, Any]] = {}

    def stage_edesy_intake_event(self, **values: Any) -> bool:
        key = values["event_key"]
        if key in self.events:
            return False
        self.events[key] = {**values}
        return True

    def get_edesy_intake_event(self, event_key: str) -> dict[str, Any] | None:
        event = self.events.get(event_key)
        if event is None:
            return None
        return {
            "event_key": event["event_key"],
            "conversation_id": event["conversation_id"],
            "event_type": event["event_type"],
            "extraction": event["extraction"],
            "status": event["status"],
        }

    def update_edesy_intake_event_status(self, event_key: str, status: str) -> None:
        self.events[event_key]["status"] = status


class FakeBolnaResponse:
    status_code = 200

    @staticmethod
    def json() -> dict[str, str]:
        return {"status": "started", "run_id": "test-run"}


class FakeAsyncClient:
    posts: ClassVar[list[dict[str, Any]]] = []

    def __init__(self, **_kwargs: Any) -> None:
        pass

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def post(self, url: str, **kwargs: Any) -> FakeBolnaResponse:
        self.posts.append({"url": url, **kwargs})
        return FakeBolnaResponse()


def signed_headers(body: bytes) -> dict[str, str]:
    timestamp = str(int(time.time()))
    signed = timestamp.encode("ascii") + b"." + body
    signature = hmac.new(WEBHOOK_SECRET.encode(), signed, hashlib.sha256).hexdigest()
    return {"X-Webhook-Signature": f"t={timestamp},v1={signature}"}


def event(*, include_pickup_preference: bool = True) -> dict[str, Any]:
    extracted_data: dict[str, Any] = {
        "crop": "onion",
        "village": "रहीमपुर",
        "harvest_date": "2026-12-08",
        "quality_grade": "तीन Plus",
        "farmer_confirmed": True,
        "quantity_quintal": 10,
        "minimum_price_per_quintal": 2000,
    }
    if include_pickup_preference:
        extracted_data["pickup_preferred"] = False
    return {
        "id": "event-test-1",
        "type": "call.analyzed",
        "data": {
            "conversation_id": "conversation-test-1",
            "agent_id": "73300",
            "extracted_data": extracted_data,
        },
    }


def post_event(client: TestClient, payload: dict[str, Any]):
    body = json.dumps(payload, separators=(",", ":")).encode()
    return client.post("/webhooks/edesy", content=body, headers=signed_headers(body))


def test_confirmed_intake_hands_off_without_optional_pickup_arrangement(monkeypatch) -> None:
    FakeAsyncClient.posts = []
    monkeypatch.setenv("EDESY_WEBHOOK_SECRET", WEBHOOK_SECRET)
    monkeypatch.setenv("BOLNA_TOOL_TOKEN", TOOL_TOKEN)
    monkeypatch.setenv("BOLNA_INTERNAL_URL", "http://bolna.test")
    monkeypatch.setattr(edesy_routes.httpx, "AsyncClient", FakeAsyncClient)
    store = FakeStore()

    with TestClient(create_edesy_app(store=store)) as client:
        response = post_event(client, event())

    assert response.status_code == 200
    assert response.json()["intake_status"] == "bolna_started"
    assert len(FakeAsyncClient.posts) == 1
    sent = FakeAsyncClient.posts[0]
    assert sent["url"] == "http://bolna.test/integrations/edesy/start-demo"
    assert sent["headers"]["Authorization"] == f"Bearer {TOOL_TOKEN}"
    assert sent["json"]["pickup_preferred"] is False
    assert sent["json"]["pickup_arrangement"] is None


def test_missing_boolean_pickup_preference_stays_incomplete(monkeypatch) -> None:
    FakeAsyncClient.posts = []
    monkeypatch.setenv("EDESY_WEBHOOK_SECRET", WEBHOOK_SECRET)
    monkeypatch.setenv("BOLNA_TOOL_TOKEN", TOOL_TOKEN)
    monkeypatch.setattr(edesy_routes.httpx, "AsyncClient", FakeAsyncClient)
    store = FakeStore()

    with TestClient(create_edesy_app(store=store)) as client:
        response = post_event(client, event(include_pickup_preference=False))

    assert response.status_code == 200
    assert response.json()["intake_status"] == "staged_incomplete"
    assert FakeAsyncClient.posts == []
