from __future__ import annotations

import asyncio
import threading
import time
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agents.live_market import BuyerReply
from db.database import BolnaBuyerCallRow, BolnaDemoRunRow
from telephony.bolna_routes import (
    FarmerListingInput,
    _dispatch_pending,
    _extract_buyer_reply,
    _finalize_if_done,
    _recover_run_executions,
    _worker_count_from_environment,
    create_bolna_app,
)
from telephony.bolna_settings import BolnaSettings


TOOL_TOKEN = "local-test-tool-token-long-enough-123456"
WEBHOOK_TOKEN = "local-test-webhook-token-long-enough-456"
EXECUTION_ID = "123e4567-e89b-12d3-a456-426614174000"


def configured_settings(**changes: object) -> BolnaSettings:
    values: dict[str, Any] = {
        "api_key": "test-api-key",
        "farmer_agent_id": "",
        "buyer_agent_id": "buyer-agent-test",
        "outbound_from_number": "",
        "tool_token": TOOL_TOKEN,
        "webhook_token": WEBHOOK_TOKEN,
        "database_url": "postgresql+psycopg://test:test@localhost/test",
        "public_base_url": "https://example.invalid",
        "scenario_id": "nashik-onion-001",
        "telegram_bot_token": "test-telegram-token",
        "telegram_chat_id": "test-chat-id",
        "buyer_numbers": {"middleman-vilas-patil": "+919999999991"},
        "max_concurrent_calls": 2,
        "webhook_allowed_ips": (),
        "run_deadline_seconds": 300,
    }
    values.update(changes)
    return BolnaSettings(**values)


def listing(call_sid: str = "exotel-call-1", **changes: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "call_sid": call_sid,
        "crop": "onion",
        "quantity_quintal": 10,
        "minimum_price_per_quintal": 1800,
        "village": " Test Village ",
        "quality_grade": " Grade A ",
        "harvest_date": date.today().isoformat(),
        "pickup_preferred": True,
    }
    payload.update(changes)
    return payload


def valid_farmer_request() -> dict[str, Any]:
    return {
        "farmer_id": "farmer-nashik-onion", "farmer_name": "Demo Farmer",
        "location": {"village": "Test Village", "district": "Nashik", "state": "Maharashtra", "country": "India"},
        "preferred_language": "Hindi", "listing_id": "nashik-onion-listing",
        "crop": "onion", "crop_local_name": "कांदा", "variety": "Nashik Red",
        "quantity_quintal": "10", "quality_grade": "Grade A",
        "minimum_price_per_quintal": "1800", "urgency_hours": 24,
        "pickup_preferred": True, "notes": "",
    }


def completed_execution(execution_id: str = EXECUTION_ID) -> dict[str, object]:
    fields = {
        "price_per_quintal": "2200", "pickup_available": "true",
        "farmer_transport_cost_total": "0", "handling_cost_total": "0",
        "payment_delay_days": "0", "confirms_quantity_and_grade": "true",
        "accepts_agent_counter": "true", "firm_quote": "true",
        "intent": "offer_terms", "raw_text": "Firm quote at 2200 per quintal",
    }
    return {
        "id": execution_id, "agent_id": "buyer-agent-test", "status": "completed",
        "conversation_duration": 60, "termination_reason": "completed",
        "extracted_data": {
            "Buyer Quote": {
                **{
                    name: {"objective": value, "confidence": 0.9, "status": "success"}
                    for name, value in fields.items()
                },
                "confidence": {"objective": 0.9, "status": "success"},
            }
        },
    }


class FakeTelegram:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []

    async def send_message(self, chat_id: str, text: str) -> int:
        self.messages.append((chat_id, text))
        return 77


class FakeBolnaClient:
    def __init__(
        self, *, delay: float = 0, fail: bool = False,
        execution_payload: dict[str, object] | None = None, fail_fetch: bool = False,
    ) -> None:
        self.delay = delay
        self.fail = fail
        self.execution_payload = execution_payload
        self.fail_fetch = fail_fetch
        self.calls: list[dict[str, object]] = []
        self.fetches: list[str] = []

    async def place_call(
        self,
        agent_id: str,
        recipient: str,
        user_data: dict[str, str],
        from_phone_number: str | None = None,
    ) -> str:
        self.calls.append({
            "agent_id": agent_id,
            "recipient": recipient,
            "user_data": user_data,
            "from_phone_number": from_phone_number,
        })
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("simulated provider failure")
        return EXECUTION_ID

    async def get_execution(self, execution_id: str) -> dict[str, object]:
        self.fetches.append(execution_id)
        if self.fail_fetch:
            raise RuntimeError("simulated execution fetch failure")
        if self.execution_payload is not None:
            return {**self.execution_payload}
        return {
            "id": execution_id,
            "agent_id": "buyer-agent-test",
            "status": "no-answer",
            "conversation_duration": 0,
            "termination_reason": "no_answer",
        }


class FakeStore:
    def __init__(self, *, mapping_after: int = 0) -> None:
        self.lock = threading.Lock()
        self.runs: dict[str, dict[str, Any]] = {}
        self.sid_index: dict[str, str] = {}
        self.mapping_after = mapping_after
        self.mapping_checks = 0
        self.create_count = 0
        self.finalize_claims = 0
        self.notification_claims = 0

    def seed_scenarios(self, scenarios: object) -> None:
        pass

    def create_bolna_demo_run(
        self,
        run_id: str,
        inbound_call_sid: str,
        scenario_id: str,
        farmer_request: dict[str, Any],
        buyer_ids: list[str],
        deadline_seconds: int = 300,
    ) -> None:
        with self.lock:
            if inbound_call_sid in self.sid_index:
                raise RuntimeError("unique call reference")
            now = datetime.now(UTC)
            self.create_count += 1
            self.sid_index[inbound_call_sid] = run_id
            self.runs[run_id] = {
                "id": run_id,
                "scenario_id": scenario_id,
                "farmer_request": farmer_request,
                "buyer_ids": buyer_ids,
                "status": "pending",
                "result": None,
                "notification_status": "pending",
                "notification_message_id": None,
                "dispatch_errors": [],
                "deadline_at": now + timedelta(seconds=deadline_seconds),
                "calls": [
                    {
                        "id": f"{run_id}:{buyer_id}",
                        "middleman_id": buyer_id,
                        "execution_id": None,
                        "status": "pending",
                        "reply": None,
                        "termination_reason": None,
                        "conversation_duration": 0,
                    }
                    for buyer_id in buyer_ids
                ],
            }

    def get_bolna_run_by_inbound_call(self, call_sid: str) -> str | None:
        return self.sid_index.get(call_sid)

    def get_bolna_demo_run(self, run_id: str) -> dict[str, Any] | None:
        return self.runs.get(run_id)

    def count_active_bolna_buyer_calls(self, active_statuses: list[str]) -> int:
        return sum(
            call["status"] in active_statuses
            for run in self.runs.values()
            for call in run["calls"]
        )

    def claim_next_bolna_buyer_call(self, run_id: str) -> dict[str, str] | None:
        run = self.runs[run_id]
        for call in run["calls"]:
            if call["status"] == "pending":
                call["status"] = "launching"
                run["status"] = "calling"
                return {"id": call["id"], "middleman_id": call["middleman_id"]}
        return None

    def set_bolna_call_execution(
        self, call_row_id: str, execution_id: str | None, status: str,
        termination_reason: str | None = None,
    ) -> None:
        for run in self.runs.values():
            for call in run["calls"]:
                if call["id"] == call_row_id:
                    call.update(execution_id=execution_id, status=status, termination_reason=termination_reason)
                    if termination_reason:
                        run["dispatch_errors"].append({
                            "middleman_id": call["middleman_id"], "reason": termination_reason
                        })
                    return
        raise KeyError(call_row_id)

    def find_bolna_call_by_execution(self, execution_id: str) -> dict[str, object] | None:
        self.mapping_checks += 1
        if self.mapping_checks <= self.mapping_after:
            return None
        for run in self.runs.values():
            for call in run["calls"]:
                if call["execution_id"] == execution_id:
                    return {"id": call["id"], "run_id": run["id"], "middleman_id": call["middleman_id"]}
        return None

    def list_unresolved_bolna_calls(self, run_id: str) -> list[dict[str, object]]:
        return [
            {"id": call["id"], "run_id": run_id, "middleman_id": call["middleman_id"],
             "execution_id": call["execution_id"], "status": call["status"]}
            for call in self.runs[run_id]["calls"]
            if call["execution_id"] is not None and call["status"] in {
                "launching", "queued", "scheduled", "rescheduled", "initiated", "ringing", "in-progress", "call-disconnected"
            }
        ]

    def timeout_bolna_buyer_call(self, execution_id: str, reason: str) -> bool:
        for run in self.runs.values():
            for call in run["calls"]:
                if call["execution_id"] == execution_id and call["status"] in {
                    "launching", "queued", "scheduled", "rescheduled", "initiated", "ringing", "in-progress", "call-disconnected"
                }:
                    call.update(status="timed_out", termination_reason=reason)
                    return True
        return False

    def finish_bolna_buyer_call(
        self, execution_id: str, status: str, reply: dict[str, Any] | None,
        termination_reason: str | None, conversation_duration: int,
    ) -> dict[str, object] | None:
        mapping = self.find_bolna_call_by_execution_after_lookup(execution_id)
        if mapping is None:
            return None
        run = self.runs[str(mapping["run_id"])]
        call = next(c for c in run["calls"] if c["execution_id"] == execution_id)
        was_terminal = call["status"] in {
            "completed", "no-answer", "busy", "failed", "canceled", "stopped", "error", "balance-low", "timed_out"
        }
        if not was_terminal:
            call.update(
                status=status, reply=reply, termination_reason=termination_reason,
                conversation_duration=conversation_duration,
            )
        return {"run_id": run["id"], "already_terminal": was_terminal}

    def find_bolna_call_by_execution_after_lookup(self, execution_id: str) -> dict[str, object] | None:
        for run in self.runs.values():
            for call in run["calls"]:
                if call["execution_id"] == execution_id:
                    return {"run_id": run["id"], "middleman_id": call["middleman_id"]}
        return None

    def claim_bolna_run_finalization(self, run_id: str, now: datetime) -> bool:
        run = self.runs[run_id]
        if run["result"] is not None or run["status"] == "finalizing":
            return False
        expired = run["deadline_at"] <= now
        terminal = {"completed", "no-answer", "busy", "failed", "canceled", "stopped", "error", "balance-low", "timed_out"}
        if expired and any(
            call["execution_id"] is not None and call["status"] not in terminal
            for call in run["calls"]
        ):
            return False
        if not expired and any(call["status"] not in terminal for call in run["calls"]):
            return False
        if expired:
            for call in run["calls"]:
                if call["status"] not in terminal:
                    if call["execution_id"] is None:
                        call.update(status="failed", termination_reason="run_deadline_before_execution_id")
                    else:
                        raise AssertionError("placed executions must be timed out by recovery first")
        run["status"] = "finalizing"
        self.finalize_claims += 1
        return True

    def update_bolna_run_result(self, run_id: str, status: str, result: dict[str, Any], notification_status: str) -> None:
        self.runs[run_id].update(status=status, result=result, notification_status=notification_status)

    def claim_bolna_notification(self, run_id: str) -> bool:
        run = self.runs[run_id]
        if run["result"] is None or run["notification_status"] not in {"pending", "failed"}:
            return False
        run["notification_status"] = "sending"
        self.notification_claims += 1
        return True

    def set_bolna_notification_status(self, run_id: str, status: str, message_id: int | None = None) -> None:
        self.runs[run_id]["notification_status"] = status
        if message_id is not None:
            self.runs[run_id]["notification_message_id"] = message_id

    def retry_stale_bolna_notifications(self, timeout_seconds: int) -> list[str]:
        return []

    def list_retryable_bolna_notification_run_ids(self) -> list[str]:
        return []

    def list_pending_bolna_run_ids(self) -> list[str]:
        return [
            run["id"] for run in self.runs.values()
            if any(call["status"] == "pending" for call in run["calls"])
        ]

    def list_unfinalized_bolna_run_ids(self) -> list[str]:
        return [run["id"] for run in self.runs.values() if run["result"] is None]


def app_parts(
    *, settings: BolnaSettings | None = None,
    store: FakeStore | None = None,
    client: FakeBolnaClient | None = None,
    telegram: FakeTelegram | None = None,
) -> tuple[Any, FakeStore | None, FakeBolnaClient | None, FakeTelegram | None]:
    store = store if store is not None else None
    client = client if client is not None else None
    telegram = telegram if telegram is not None else None
    app = create_bolna_app(settings=settings or configured_settings(), store=store, bolna_client=client, telegram=telegram)
    return app, store, client, telegram


def test_exotel_sentinel_requires_token_and_runs_without_runtime_configuration() -> None:
    settings = configured_settings(
        tool_token=TOOL_TOKEN,
        api_key="",
        buyer_agent_id="",
        webhook_token="",
        database_url="",
        public_base_url="",
        telegram_bot_token="",
        telegram_chat_id="",
        buyer_numbers={},
    )
    app = create_bolna_app(settings=settings)
    with TestClient(app) as client:
        denied = client.post("/integrations/exotel/start-demo", json=listing("exotel-integration-test"))
        accepted = client.post(
            "/integrations/exotel/start-demo",
            json=listing(
                "exotel-integration-test",
                quantity_quintal="10",
                minimum_price_per_quintal="1800",
                pickup_preferred="true",
            ),
            headers={"Authorization": f"Bearer {TOOL_TOKEN}"},
        )
    assert denied.status_code == 401
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "validated"
    assert "run_id" not in accepted.json()


def test_smoke_test_mode_replaces_provider_clients_and_refuses_real_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMOKE_TEST_MODE", "1")
    monkeypatch.delenv("BOLNA_API_KEY", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    app = create_bolna_app(settings=configured_settings(), store=FakeStore())
    assert app.state.settings.tool_token == "smoke-test-tool-token-not-secret"
    assert app.state.bolna_client is None
    assert app.state.telegram is None
    assert app.state.settings.buyer_numbers == {}

    monkeypatch.setenv("BOLNA_API_KEY", "sk-live-secret-value")
    with pytest.raises(RuntimeError, match="refuses non-dummy provider credentials"):
        create_bolna_app(settings=configured_settings(), store=FakeStore())


@pytest.mark.parametrize("field", ["village", "quality_grade"])
def test_listing_rejects_whitespace_only_required_text(field: str) -> None:
    with pytest.raises(ValueError):
        FarmerListingInput.model_validate(listing(**{field: "   "}))


def test_listing_trims_text_and_keeps_string_number_and_boolean_parsing_lenient() -> None:
    payload = FarmerListingInput.model_validate(listing(
        quantity_quintal="10", minimum_price_per_quintal="1800",
        pickup_preferred="true",
    ))
    assert payload.quantity_quintal == 10
    assert payload.minimum_price_per_quintal == 1800
    assert payload.pickup_preferred is True
    assert payload.village == "Test Village"
    assert payload.quality_grade == "Grade A"


def test_concurrent_duplicate_call_reference_creates_one_durable_run() -> None:
    store = FakeStore()
    bolna = FakeBolnaClient(delay=0.1)
    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=bolna, telegram=FakeTelegram())
    with TestClient(app) as client:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(
                lambda _: client.post(
                    "/integrations/exotel/start-demo", json=listing("same-call-reference"),
                    headers={"Authorization": f"Bearer {TOOL_TOKEN}"},
                ),
                range(2),
            ))
        time.sleep(0.25)
    assert sorted(response.json()["status"] for response in responses) == ["already_started", "started"]
    assert store.create_count == 1
    assert len(next(iter(store.runs.values()))["calls"]) == 1


def test_start_returns_before_slow_dispatch_and_keeps_farmer_floor_out_of_user_data() -> None:
    store = FakeStore()
    bolna = FakeBolnaClient(delay=0.5)
    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=bolna, telegram=FakeTelegram())
    with TestClient(app) as client:
        started_at = time.monotonic()
        response = client.post(
            "/integrations/exotel/start-demo", json=listing(),
            headers={"Authorization": f"Bearer {TOOL_TOKEN}"},
        )
        elapsed = time.monotonic() - started_at
        time.sleep(0.6)
    assert response.status_code == 200
    assert response.json()["status"] == "started"
    assert elapsed < 0.4
    context = bolna.calls[0]["user_data"]
    assert "minimum_price_per_quintal" not in context
    assert "farmer_phone" not in context


def test_dispatch_failure_is_persisted_and_run_not_lost() -> None:
    store = FakeStore()
    bolna = FakeBolnaClient(fail=True)
    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=bolna, telegram=FakeTelegram())
    with TestClient(app) as client:
        response = client.post(
            "/integrations/exotel/start-demo", json=listing(),
            headers={"Authorization": f"Bearer {TOOL_TOKEN}"},
        )
        time.sleep(0.05)
        run_id = response.json()["run_id"]
        status = client.get(f"/bolna/runs/{run_id}", headers={"Authorization": f"Bearer {TOOL_TOKEN}"})
    assert response.status_code == 200
    assert status.status_code == 200
    assert status.json()["dispatch_errors"] == [
        {"middleman_id": "middleman-vilas-patil", "reason": "provider_dispatch_error"}
    ]


def test_recovery_does_not_dispatch_pending_calls_after_run_deadline() -> None:
    store = FakeStore()
    run_id = "expired-pending-run"
    farmer_request = {
        "farmer_id": "farmer-nashik-onion", "farmer_name": "Demo Farmer",
        "location": {"village": "Test Village", "district": "Nashik", "state": "Maharashtra", "country": "India"},
        "preferred_language": "Hindi", "listing_id": "nashik-onion-listing",
        "crop": "onion", "crop_local_name": "कांदा", "variety": "Nashik Red",
        "quantity_quintal": "10", "quality_grade": "Grade A",
        "minimum_price_per_quintal": "1800", "urgency_hours": 24,
        "pickup_preferred": True, "notes": "",
    }
    store.create_bolna_demo_run(run_id, "expired-sid", "nashik-onion-001", farmer_request, ["middleman-vilas-patil"])
    store.runs[run_id]["deadline_at"] = datetime.now(UTC) - timedelta(seconds=1)
    client_stub = FakeBolnaClient()
    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=client_stub, telegram=FakeTelegram())

    asyncio.run(_dispatch_pending(app, run_id))

    assert client_stub.calls == []
    assert store.runs[run_id]["calls"][0]["status"] == "pending"


def test_worker_count_setting_can_be_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOLNA_WORKERS", "3")
    monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
    monkeypatch.delenv("UVICORN_WORKERS", raising=False)
    assert _worker_count_from_environment() == 3


def test_webhook_requires_auth_and_re_fetches_execution_before_finalizing() -> None:
    store = FakeStore()
    bolna = FakeBolnaClient()
    telegram = FakeTelegram()
    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=bolna, telegram=telegram)
    with TestClient(app) as client:
        started = client.post(
            "/integrations/exotel/start-demo", json=listing(),
            headers={"Authorization": f"Bearer {TOOL_TOKEN}"},
        )
        time.sleep(0.05)
        bad = client.post("/webhooks/bolna/executions", json={"id": EXECUTION_ID, "status": "no-answer"})
        event = client.post(
            "/webhooks/bolna/executions",
            json={"id": EXECUTION_ID, "status": "no-answer"},
            headers={"X-Bolna-Webhook-Token": f"Bearer {WEBHOOK_TOKEN}"},
        )
        duplicate = client.post(
            "/webhooks/bolna/executions",
            json={"id": EXECUTION_ID, "status": "no-answer"},
            headers={"X-Bolna-Webhook-Token": f"Bearer {WEBHOOK_TOKEN}"},
        )
        run_id = started.json()["run_id"]
        status = client.get(f"/bolna/runs/{run_id}", headers={"Authorization": f"Bearer {TOOL_TOKEN}"})
    assert bad.status_code == 401
    assert event.status_code == duplicate.status_code == 200
    assert bolna.fetches == [EXECUTION_ID, EXECUTION_ID]
    assert len(telegram.messages) == 1
    assert status.json()["notification_message_id"] == 77


def test_webhook_unknown_execution_is_never_guessed_and_retries_mapping_race() -> None:
    unknown_store = FakeStore()
    unknown_client = FakeBolnaClient()
    unknown_app = create_bolna_app(
        settings=configured_settings(), store=unknown_store,
        bolna_client=unknown_client, telegram=FakeTelegram(),
    )
    with TestClient(unknown_app) as client:
        unknown = client.post(
            "/webhooks/bolna/executions", json={"id": EXECUTION_ID, "status": "no-answer"},
            headers={"X-Bolna-Webhook-Token": f"Bearer {WEBHOOK_TOKEN}"},
        )
    assert unknown.status_code == 503
    assert unknown_client.fetches == []

    store = FakeStore(mapping_after=1)
    run_id = "run-test"
    farmer_request = {
        "farmer_id": "farmer-nashik-onion", "farmer_name": "Demo Farmer",
        "location": {"village": "Test Village", "district": "Nashik", "state": "Maharashtra", "country": "India"},
        "preferred_language": "Hindi", "listing_id": "nashik-onion-listing",
        "crop": "onion", "crop_local_name": "कांदा", "variety": "Nashik Red",
        "quantity_quintal": "10", "quality_grade": "Grade A",
        "minimum_price_per_quintal": "1800", "urgency_hours": 24,
        "pickup_preferred": True, "notes": "",
    }
    store.create_bolna_demo_run(run_id, "test-sid", "nashik-onion-001", farmer_request, ["middleman-vilas-patil"])
    store.set_bolna_call_execution(f"{run_id}:middleman-vilas-patil", EXECUTION_ID, "queued")
    store.mapping_checks = 0
    client_stub = FakeBolnaClient()
    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=client_stub, telegram=FakeTelegram())
    with TestClient(app) as client:
        response = client.post(
            "/webhooks/bolna/executions", json={"id": EXECUTION_ID, "status": "no-answer"},
            headers={"X-Bolna-Webhook-Token": f"Bearer {WEBHOOK_TOKEN}"},
        )
    assert response.status_code == 200
    assert store.mapping_checks >= 2


def test_recovery_fetches_terminal_execution_and_late_webhook_is_idempotent() -> None:
    store = FakeStore()
    run_id = "recovery-completed-run"
    store.create_bolna_demo_run(
        run_id, "recovery-completed-sid", "nashik-onion-001", valid_farmer_request(),
        ["middleman-vilas-patil"],
    )
    store.set_bolna_call_execution(f"{run_id}:middleman-vilas-patil", EXECUTION_ID, "queued")
    bolna = FakeBolnaClient(execution_payload=completed_execution())
    telegram = FakeTelegram()
    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=bolna, telegram=telegram)

    asyncio.run(_recover_run_executions(app, run_id, deadline_reached=False))
    first_result = store.runs[run_id]["result"]
    assert store.runs[run_id]["calls"][0]["status"] == "completed"
    assert len(first_result["offers"]) == 1
    assert len(telegram.messages) == 1

    with TestClient(app) as client:
        late = client.post(
            "/webhooks/bolna/executions", json={"id": EXECUTION_ID, "status": "completed"},
            headers={"X-Bolna-Webhook-Token": f"Bearer {WEBHOOK_TOKEN}"},
        )
    assert late.status_code == 200
    assert store.runs[run_id]["result"]["offers"] == first_result["offers"]
    assert len(telegram.messages) == 1


def test_deadline_fetch_nonterminal_times_out_and_finalizes_partial_result() -> None:
    store = FakeStore()
    run_id = "recovery-still-running-run"
    store.create_bolna_demo_run(
        run_id, "recovery-still-running-sid", "nashik-onion-001", valid_farmer_request(),
        ["middleman-vilas-patil"],
    )
    store.set_bolna_call_execution(f"{run_id}:middleman-vilas-patil", EXECUTION_ID, "queued")
    store.runs[run_id]["deadline_at"] = datetime.now(UTC) - timedelta(seconds=1)
    bolna = FakeBolnaClient(execution_payload={
        "id": EXECUTION_ID, "agent_id": "buyer-agent-test", "status": "in-progress",
    })
    telegram = FakeTelegram()
    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=bolna, telegram=telegram)

    asyncio.run(_recover_run_executions(app, run_id, deadline_reached=True))
    asyncio.run(_finalize_if_done(app, run_id))

    assert store.runs[run_id]["calls"][0]["status"] == "timed_out"
    assert "Partial result" in store.runs[run_id]["result"]["report_text"]
    assert len(telegram.messages) == 1


@pytest.mark.parametrize("failure", ["raise", "malformed"])
def test_deadline_fetch_failure_or_malformed_payload_times_out_without_offer(failure: str) -> None:
    store = FakeStore()
    run_id = f"recovery-invalid-{failure}"
    store.create_bolna_demo_run(
        run_id, f"recovery-invalid-sid-{failure}", "nashik-onion-001", valid_farmer_request(),
        ["middleman-vilas-patil"],
    )
    store.set_bolna_call_execution(f"{run_id}:middleman-vilas-patil", EXECUTION_ID, "queued")
    store.runs[run_id]["deadline_at"] = datetime.now(UTC) - timedelta(seconds=1)
    bolna = FakeBolnaClient(
        fail_fetch=failure == "raise",
        execution_payload={"id": EXECUTION_ID, "agent_id": "buyer-agent-test", "status": "unknown"}
        if failure == "malformed" else None,
    )
    telegram = FakeTelegram()
    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=bolna, telegram=telegram)

    asyncio.run(_recover_run_executions(app, run_id, deadline_reached=True))
    asyncio.run(_finalize_if_done(app, run_id))

    assert store.runs[run_id]["calls"][0]["status"] == "timed_out"
    assert store.runs[run_id]["result"]["offers"] == []
    assert len(telegram.messages) == 1


@pytest.mark.parametrize("payload", [
    {"id": "123e4567-e89b-12d3-a456-426614174001", "agent_id": "buyer-agent-test", "status": "no-answer"},
    {"id": EXECUTION_ID, "agent_id": "different-agent", "status": "no-answer"},
])
def test_webhook_rejects_fetched_execution_id_or_agent_mismatch(payload: dict[str, object]) -> None:
    store = FakeStore()
    run_id = "mismatched-fetched-execution"
    store.create_bolna_demo_run(
        run_id, "mismatched-fetched-sid", "nashik-onion-001", valid_farmer_request(),
        ["middleman-vilas-patil"],
    )
    store.set_bolna_call_execution(f"{run_id}:middleman-vilas-patil", EXECUTION_ID, "queued")
    app = create_bolna_app(
        settings=configured_settings(), store=store,
        bolna_client=FakeBolnaClient(execution_payload=payload), telegram=FakeTelegram(),
    )
    with TestClient(app) as client:
        response = client.post(
            "/webhooks/bolna/executions", json={"id": EXECUTION_ID, "status": "no-answer"},
            headers={"X-Bolna-Webhook-Token": f"Bearer {WEBHOOK_TOKEN}"},
        )
    assert response.status_code == 503
    assert store.runs[run_id]["calls"][0]["status"] == "queued"


def test_mismatched_fetched_execution_is_not_trusted() -> None:
    store = FakeStore()
    run_id = "run-test"
    farmer_request = {
        "farmer_id": "farmer-nashik-onion", "farmer_name": "Demo Farmer",
        "location": {"village": "Test Village", "district": "Nashik", "state": "Maharashtra", "country": "India"},
        "preferred_language": "Hindi", "listing_id": "nashik-onion-listing",
        "crop": "onion", "crop_local_name": "कांदा", "variety": "Nashik Red",
        "quantity_quintal": "10", "quality_grade": "Grade A",
        "minimum_price_per_quintal": "1800", "urgency_hours": 24,
        "pickup_preferred": True, "notes": "",
    }
    store.create_bolna_demo_run(run_id, "test-sid", "nashik-onion-001", farmer_request, ["middleman-vilas-patil"])
    store.set_bolna_call_execution(f"{run_id}:middleman-vilas-patil", EXECUTION_ID, "queued")

    class MismatchedClient(FakeBolnaClient):
        async def get_execution(self, execution_id: str) -> dict[str, object]:
            self.fetches.append(execution_id)
            return {"id": execution_id, "agent_id": "different-agent", "status": "no-answer"}

    app = create_bolna_app(settings=configured_settings(), store=store, bolna_client=MismatchedClient(), telegram=FakeTelegram())
    with TestClient(app) as client:
        response = client.post(
            "/webhooks/bolna/executions", json={"id": EXECUTION_ID, "status": "no-answer"},
            headers={"X-Bolna-Webhook-Token": f"Bearer {WEBHOOK_TOKEN}"},
        )
    assert response.status_code == 503
    assert store.runs[run_id]["calls"][0]["status"] == "queued"


def test_deadline_finalizes_partial_result_and_nested_extractions_are_normalized() -> None:
    store = FakeStore()
    run_id = "deadline-run"
    farmer_request = {
        "farmer_id": "farmer-nashik-onion", "farmer_name": "Demo Farmer",
        "location": {"village": "Test Village", "district": "Nashik", "state": "Maharashtra", "country": "India"},
        "preferred_language": "Hindi", "listing_id": "nashik-onion-listing",
        "crop": "onion", "crop_local_name": "कांदा", "variety": "Nashik Red",
        "quantity_quintal": "10", "quality_grade": "Grade A",
        "minimum_price_per_quintal": "1800", "urgency_hours": 24,
        "pickup_preferred": True, "notes": "",
    }
    store.create_bolna_demo_run(run_id, "deadline-sid", "nashik-onion-001", farmer_request, ["middleman-vilas-patil"])
    store.set_bolna_call_execution(f"{run_id}:middleman-vilas-patil", EXECUTION_ID, "queued")
    app = create_bolna_app(
        settings=configured_settings(), store=store,
        bolna_client=FakeBolnaClient(execution_payload={
            "id": EXECUTION_ID, "agent_id": "buyer-agent-test", "status": "in-progress",
        }),
        telegram=FakeTelegram(),
    )
    run = store.runs[run_id]
    run["deadline_at"] = datetime.now(UTC) - timedelta(seconds=1)
    with TestClient(app) as client:
        from telephony.bolna_routes import _finalize_if_done
        asyncio.run(_finalize_if_done(app, run_id))
    assert run["calls"][0]["status"] == "timed_out"
    assert "Partial result" in run["result"]["report_text"]
    assert run["notification_status"] == "sent"

    nested = {
        "Buyer Quote": {
            "price_per_quintal": {"objective": "2200", "confidence": 0.9, "status": "success"},
            "pickup_available": {"objective": "true", "confidence": 0.9, "status": "success"},
            "farmer_transport_cost_total": {"objective": "0", "confidence": 0.85, "status": "success"},
            "handling_cost_total": {"objective": "0", "confidence": 0.9, "status": "success"},
            "payment_delay_days": {"objective": "0", "confidence": 0.9, "status": "success"},
            "confirms_quantity_and_grade": {"objective": "true", "confidence": 0.9, "status": "success"},
            "accepts_agent_counter": {"objective": "true", "confidence": 0.9, "status": "success"},
            "firm_quote": {"objective": "true", "confidence": 0.9, "status": "success"},
            "intent": {"objective": "offer_terms", "confidence": 0.9, "status": "success"},
            "raw_text": {"subjective": "Firm quote at 2200 per quintal", "confidence": 0.9, "status": "success"},
            "skipped_field": {"objective": "value", "confidence": 1, "status": "skipped"},
        }
    }
    reply = _extract_buyer_reply({"extracted_data": nested})
    assert isinstance(reply, BuyerReply)
    assert reply.price_per_quintal == 2200
    assert reply.confidence == pytest.approx(0.85)


def test_blank_optional_transport_is_missing_and_does_not_lower_quote_confidence() -> None:
    nested = {
        "Buyer Quote": {
            "price_per_quintal": {"subjective": "1000", "confidence": 0.95, "status": "completed"},
            "pickup_available": {"objective": "true", "confidence": 0.95, "status": "completed"},
            "farmer_transport_cost_total": {"subjective": "", "confidence": 0.5, "status": "completed"},
            "handling_cost_total": {"subjective": "0", "confidence": 0.9, "status": "completed"},
            "payment_delay_days": {"subjective": "0", "confidence": 0.85, "status": "completed"},
            "confirms_quantity_and_grade": {"objective": "true", "confidence": 0.9, "status": "completed"},
            "accepts_agent_counter": {"objective": "false", "confidence": 0.95, "status": "completed"},
            "firm_quote": {"objective": "true", "confidence": 0.95, "status": "completed"},
            "intent": {"objective": "offer_terms", "confidence": 0.95, "status": "completed"},
        }
    }

    reply = _extract_buyer_reply({"extracted_data": nested})

    assert isinstance(reply, BuyerReply)
    assert reply.farmer_transport_cost_total is None
    assert reply.confidence == pytest.approx(0.85)


def test_bolna_tables_have_unique_database_keys_and_notification_state_columns() -> None:
    assert BolnaDemoRunRow.__table__.c.inbound_call_sid.unique is True
    assert BolnaBuyerCallRow.__table__.c.execution_id.unique is True
    assert "deadline_at" in BolnaDemoRunRow.__table__.c
    assert "dispatch_errors" in BolnaDemoRunRow.__table__.c
    assert "notification_message_id" in BolnaDemoRunRow.__table__.c
