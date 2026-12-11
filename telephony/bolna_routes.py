"""Bolna inbound-tool, outbound-call, and terminal-webhook integration."""

from __future__ import annotations

import asyncio
import hmac
import ipaddress
import json
import logging
import os
import re
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError, field_validator

from agents.live_market import BuyerReply, _offer_from_reply, _validated_terms
from agents.models import FarmerRequest, OfferStatus, SimulationResult, WorkflowEvent
from agents.negotiation import assess_markets, rank_offers
from data.scenarios import find_scenario, load_scenarios
from db.database import PostgresStore
from notifications.telegram import TelegramSender

from .bolna_settings import BolnaSettings

_TERMINAL = {"completed", "no-answer", "busy", "failed", "canceled", "stopped", "error", "balance-low", "timed_out"}
_PROVIDER_TERMINAL = _TERMINAL - {"timed_out"}
_ACTIVE = {"launching", "queued", "scheduled", "rescheduled", "initiated", "ringing", "in-progress", "call-disconnected"}
_PROVIDER_STATUSES = _PROVIDER_TERMINAL | _ACTIVE
_CALL_REFERENCE = re.compile(r"^[A-Za-z0-9_-]{1,150}$")
_EXECUTION_ID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_MAX_WEBHOOK_BYTES = 1_000_000
_LOGGER = logging.getLogger(__name__)


class FarmerListingInput(BaseModel):
    """Confirmed farmer listing sent by an inbound voice agent."""

    call_sid: str = Field(min_length=1, max_length=150)
    crop: str = Field(min_length=1, max_length=100)
    quantity_quintal: Decimal = Field(gt=0, le=100_000)
    minimum_price_per_quintal: Decimal = Field(gt=0, le=10_000_000)
    village: str = Field(min_length=2, max_length=100)
    quality_grade: str = Field(min_length=2, max_length=100)
    harvest_date: date
    pickup_preferred: bool
    pickup_arrangement: str | None = Field(default=None, max_length=300)

    @field_validator("village", "quality_grade", mode="before")
    @classmethod
    def strip_required_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class BolnaClient:
    def __init__(self, api_key: str, *, timeout_seconds: float = 20.0) -> None:
        self._api_key = api_key
        self._timeout = httpx.Timeout(timeout_seconds)

    async def place_call(
        self,
        agent_id: str,
        recipient: str,
        user_data: dict[str, str],
        from_phone_number: str | None = None,
    ) -> str:
        payload = {
            "agent_id": agent_id,
            "recipient_phone_number": recipient,
            "user_data": user_data,
        }
        if from_phone_number:
            payload["from_phone_number"] = from_phone_number
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                "https://api.bolna.ai/call",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        execution_id = data.get("execution_id")
        if (
            data.get("status") != "queued"
            or not isinstance(execution_id, str)
            or not _EXECUTION_ID.fullmatch(execution_id)
        ):
            raise RuntimeError("Bolna did not queue the buyer call.")
        return execution_id

    async def get_execution(self, execution_id: str) -> dict[str, object]:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(
                f"https://api.bolna.ai/executions/{execution_id}",
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict) or data.get("id") != execution_id:
            raise RuntimeError("Bolna execution verification did not match the requested ID.")
        return data


def create_bolna_app(
    *,
    settings: BolnaSettings | None = None,
    store: PostgresStore | None = None,
    bolna_client: BolnaClient | None = None,
    telegram: TelegramSender | None = None,
) -> FastAPI:
    settings = settings or BolnaSettings.from_environment()
    smoke_test_mode = os.getenv("SMOKE_TEST_MODE") == "1"
    if smoke_test_mode:
        if _looks_like_real_secret(os.getenv("BOLNA_API_KEY", "")) or _looks_like_real_secret(
            os.getenv("TELEGRAM_BOT_TOKEN", "")
        ):
            raise RuntimeError("SMOKE_TEST_MODE refuses non-dummy provider credentials.")
        settings = replace(
            settings,
            api_key="",
            farmer_agent_id="",
            buyer_agent_id="",
            outbound_from_number="",
            tool_token="smoke-test-tool-token-not-secret",
            webhook_token="",
            telegram_bot_token="",
            telegram_chat_id="",
            buyer_numbers={},
            scenario_id="nashik-onion-001",
        )
    db_store = store
    if db_store is None and settings.database_url:
        db_store = PostgresStore(settings.database_url)
        db_store.create_schema()

    client = None if smoke_test_mode else (bolna_client or (BolnaClient(settings.api_key) if settings.api_key else None))
    telegram_sender = None if smoke_test_mode else (
        telegram or (TelegramSender(settings.telegram_bot_token) if settings.telegram_bot_token else None)
    )
    scenarios = load_scenarios(_scenario_catalog_path())
    scenario = find_scenario(scenarios, settings.scenario_id)
    if db_store is not None:
        db_store.seed_scenarios(scenarios)

    app = FastAPI(title="Krishi Awaaz Bolna Demo", version="0.1.0")
    app.state.settings = settings
    app.state.store = db_store
    app.state.scenario = scenario
    app.state.bolna_client = client
    app.state.telegram = telegram_sender
    app.state.dispatch_lock = asyncio.Lock()
    app.state.run_locks: dict[str, asyncio.Lock] = {}
    app.state.dispatch_tasks: set[asyncio.Task[None]] = set()

    @app.get("/healthz")
    async def healthz() -> dict[str, object]:
        missing = settings.missing_settings
        configuration_error = None
        try:
            settings.validate()
        except ValueError as exc:
            configuration_error = str(exc)
        return {
            "status": "ok" if not missing and configuration_error is None else "configuration_required",
            "provider": "bolna",
            "missing_settings": missing,
            "configuration_error": configuration_error,
            "configured_buyer_count": len(settings.buyer_numbers),
            "max_concurrent_calls": settings.max_concurrent_calls,
        }

    async def recovery_loop() -> None:
        # Provider callbacks can be delayed or missed; re-fetch placed
        # executions and resume durable pending calls after a process restart.
        while True:
            await asyncio.sleep(20)
            try:
                if db_store is None:
                    continue
                affected = set(db_store.retry_stale_bolna_notifications(timeout_seconds=120))
                affected.update(db_store.list_retryable_bolna_notification_run_ids())
                for recovery_run_id in db_store.list_unfinalized_bolna_run_ids():
                    run = db_store.get_bolna_demo_run(recovery_run_id)
                    if run is None:
                        continue
                    deadline_at = run.get("deadline_at")
                    deadline_reached = isinstance(deadline_at, datetime) and deadline_at <= datetime.now(ZoneInfo("UTC"))
                    await _recover_run_executions(app, recovery_run_id, deadline_reached=deadline_reached)
                    await _dispatch_pending(app, recovery_run_id)
                    await _finalize_if_done(app, recovery_run_id)
                for affected_run_id in affected:
                    await _finalize_if_done(app, affected_run_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                # Keep the service alive; the next pass retries durable work.
                _LOGGER.warning("Bolna recovery pass failed error_type=%s", type(exc).__name__)
                continue

    @app.on_event("startup")
    async def warn_multiple_workers() -> None:
        worker_count = _worker_count_from_environment()
        if worker_count > 1:
            _LOGGER.warning(
                "Bolna demo configured for %s workers; dispatch concurrency locks are process-local. "
                "Use one worker or externalize the limiter.",
                worker_count,
            )

    @app.on_event("startup")
    async def start_recovery_loop() -> None:
        app.state.recovery_task = asyncio.create_task(recovery_loop())

    @app.on_event("shutdown")
    async def stop_recovery_loop() -> None:
        task = getattr(app.state, "recovery_task", None)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @app.post("/integrations/exotel/start-demo")
    @app.post("/integrations/bolna/start-demo")
    @app.post("/integrations/edesy/start-demo")
    async def start_demo(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, str]:
        if not _matches_bearer(authorization, settings.tool_token):
            raise HTTPException(status_code=401, detail="Unauthorized")
        # Exotel's custom API integration tester can JSON-encode its body
        # parameter object as a string. Accept either an object or one layer
        # of JSON-string wrapping, then validate the same strict contract.
        raw_body = await request.body()
        try:
            payload_data = json.loads(raw_body)
            if isinstance(payload_data, str):
                payload_data = json.loads(payload_data)
            if not isinstance(payload_data, dict):
                raise ValueError("Request body must be a JSON object")
            is_edesy_handoff = request.url.path == "/integrations/edesy/start-demo"
            if is_edesy_handoff and payload_data.pop("farmer_confirmed", None) is not True:
                raise ValueError("Edesy handoff requires explicit farmer confirmation")
            payload = FarmerListingInput.model_validate(payload_data)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError, ValidationError) as exc:
            detail = exc.errors() if isinstance(exc, ValidationError) else str(exc)
            raise HTTPException(status_code=422, detail=detail) from exc

        # Exotel requires a successful API test before it lets a tool be saved.
        # This fixed sentinel validates the exact request contract without
        # requiring database/provider configuration or creating side effects.
        if (
            request.url.path == "/integrations/exotel/start-demo"
            and payload.call_sid == "exotel-integration-test"
        ):
            if not _CALL_REFERENCE.fullmatch(payload.call_sid):
                raise HTTPException(status_code=400, detail="Invalid inbound call identifier")
            _build_farmer_request(payload, scenario)
            return {
                "status": "validated",
                "dispatch": "not_started",
                "message": "Integration test passed; no buyer calls were started.",
            }
        _require_ready(app)
        if db_store is None:
            raise HTTPException(status_code=503, detail="Database is not configured")
        if not _CALL_REFERENCE.fullmatch(payload.call_sid):
            raise HTTPException(status_code=400, detail="Invalid inbound call identifier")

        existing_run_id = db_store.get_bolna_run_by_inbound_call(payload.call_sid)
        if existing_run_id:
            return {"status": "already_started", "run_id": existing_run_id}

        farmer_request = _build_farmer_request(payload, scenario)
        eligible_ids = [buyer_id for buyer_id in settings.buyer_numbers if any(
            buyer.id == buyer_id for buyer in scenario.middlemen
        )]
        if not eligible_ids:
            raise HTTPException(status_code=503, detail="No configured demo buyers match this scenario")
        run_id = str(uuid4())
        try:
            db_store.create_bolna_demo_run(
                run_id,
                payload.call_sid,
                scenario.id,
                farmer_request.model_dump(mode="json"),
                eligible_ids,
                settings.run_deadline_seconds,
            )
        except Exception as exc:  # duplicate call_sid can race across webhook retries
            existing_run_id = db_store.get_bolna_run_by_inbound_call(payload.call_sid)
            if existing_run_id:
                return {"status": "already_started", "run_id": existing_run_id}
            raise HTTPException(status_code=503, detail="Could not save this demo run") from exc

        _LOGGER.info(
            "Voice listing accepted provider=%s call_sid=%s run_id=%s fields=%s",
            (
                "edesy" if request.url.path == "/integrations/edesy/start-demo"
                else "exotel" if request.url.path == "/integrations/exotel/start-demo"
                else "bolna"
            ),
            payload.call_sid,
            run_id,
            ",".join(sorted(payload.model_fields_set)),
        )
        _schedule_dispatch(app, run_id)
        return {
            "status": "started",
            "run_id": run_id,
            "message": "Buyer calls are being arranged. The result will be sent by Telegram.",
        }

    @app.post("/webhooks/bolna/executions")
    async def execution_webhook(
        request: Request,
        x_bolna_webhook_token: str | None = Header(default=None),
    ) -> dict[str, str]:
        if not _matches_webhook_auth(request, x_bolna_webhook_token, settings):
            raise HTTPException(status_code=401, detail="Unauthorized")
        if db_store is None:
            raise HTTPException(status_code=503, detail="Database is not configured")
        content_length = request.headers.get("content-length")
        try:
            if content_length and int(content_length) > _MAX_WEBHOOK_BYTES:
                raise HTTPException(status_code=413, detail="Webhook payload is too large")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid content length") from exc
        raw_body = await request.body()
        if len(raw_body) > _MAX_WEBHOOK_BYTES:
            raise HTTPException(status_code=413, detail="Webhook payload is too large")
        try:
            import json

            payload = json.loads(raw_body)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Webhook body must be JSON") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Webhook body must be a JSON object")
        execution_id = payload.get("id")
        status = payload.get("status")
        if not isinstance(execution_id, str) or not isinstance(status, str):
            raise HTTPException(status_code=400, detail="Missing Bolna execution id or status")
        if not _EXECUTION_ID.fullmatch(execution_id):
            raise HTTPException(status_code=400, detail="Invalid Bolna execution id")
        if status not in _TERMINAL:
            return {"status": "accepted_nonterminal"}

        mapping = await _find_call_mapping_with_retry(db_store, execution_id)
        if mapping is None:
            # A callback can beat persistence of the call API response. Never
            # guess a run: give persistence a short window, then ask Bolna to retry.
            raise HTTPException(status_code=503, detail="Execution is not registered yet; retry later")
        try:
            verified_payload = await _fetch_verified_execution(app, execution_id)
        except Exception as exc:
            _LOGGER.warning("Could not verify Bolna execution id=%s error_type=%s", execution_id, type(exc).__name__)
            raise HTTPException(status_code=503, detail="Execution verification failed; retry later") from exc
        if verified_payload["status"] not in _PROVIDER_TERMINAL:
            raise HTTPException(status_code=503, detail="Execution is not terminal yet; retry later")
        await _process_verified_execution(app, execution_id, verified_payload, mapping)
        return {"status": "accepted"}

    @app.get("/bolna/runs/{run_id}")
    async def run_status(
        run_id: str,
        authorization: str | None = Header(default=None),
    ) -> dict[str, object]:
        if not _matches_bearer(authorization, settings.tool_token):
            raise HTTPException(status_code=401, detail="Unauthorized")
        run = db_store.get_bolna_demo_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Run not found")
        return {
            "run_id": run["id"],
            "status": run["status"],
            "notification_status": run["notification_status"],
            "notification_message_id": run["notification_message_id"],
            "dispatch_errors": run["dispatch_errors"],
            "buyers": [
                {"buyer_id": call["middleman_id"], "status": call["status"]}
                for call in run["calls"]
            ],
            "result": run["result"],
        }

    return app


def _require_ready(app: FastAPI) -> None:
    settings: BolnaSettings = app.state.settings
    missing = settings.missing_settings
    try:
        settings.validate()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if missing or app.state.store is None or app.state.bolna_client is None or app.state.telegram is None:
        raise HTTPException(
            status_code=503,
            detail="Bolna demo is not configured: " + ", ".join(missing or ["provider clients"]),
        )


def _schedule_dispatch(app: FastAPI, run_id: str) -> None:
    task = asyncio.create_task(_dispatch_then_finalize(app, run_id))
    app.state.dispatch_tasks.add(task)
    task.add_done_callback(app.state.dispatch_tasks.discard)


async def _dispatch_then_finalize(app: FastAPI, run_id: str) -> None:
    try:
        await _dispatch_pending(app, run_id)
        await _finalize_if_done(app, run_id)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        _LOGGER.exception(
            "Background Bolna dispatch failed run_id=%s error_type=%s",
            run_id,
            type(exc).__name__,
        )


async def _find_call_mapping_with_retry(store: PostgresStore, execution_id: str) -> dict[str, object] | None:
    for attempt in range(6):
        mapping = store.find_bolna_call_by_execution(execution_id)
        if mapping is not None:
            return mapping
        if attempt < 5:
            await asyncio.sleep(0.1)
    return None


async def _fetch_verified_execution(app: FastAPI, execution_id: str) -> dict[str, object]:
    client: BolnaClient | None = app.state.bolna_client
    if client is None:
        raise RuntimeError("Execution verification is unavailable")
    payload = await client.get_execution(execution_id)
    settings: BolnaSettings = app.state.settings
    return _validate_execution_payload(payload, execution_id, settings.buyer_agent_id)


def _validate_execution_payload(
    payload: object, expected_execution_id: str, expected_agent_id: str
) -> dict[str, object]:
    if not isinstance(payload, dict):
        raise ValueError("Bolna execution response must be an object")
    if payload.get("id") != expected_execution_id:
        raise ValueError("Bolna execution ID did not match")
    if payload.get("agent_id") != expected_agent_id:
        raise ValueError("Bolna execution agent did not match")
    if payload.get("status") not in _PROVIDER_STATUSES:
        raise ValueError("Bolna execution status was missing or unrecognized")
    return payload


async def _process_verified_execution(
    app: FastAPI,
    execution_id: str,
    payload: dict[str, object],
    mapping: dict[str, object] | None = None,
    *,
    finalize: bool = True,
) -> bool:
    """Store one verified terminal execution and run the shared follow-up path."""
    store: PostgresStore = app.state.store
    if payload.get("status") not in _PROVIDER_TERMINAL:
        return False
    if mapping is None:
        mapping = await _find_call_mapping_with_retry(store, execution_id)
    if mapping is None:
        return False
    status = str(payload["status"])
    duration = _safe_nonnegative_int(payload.get("conversation_duration"))
    reply = _extract_buyer_reply(payload) if status == "completed" and duration > 0 else None
    finished = store.finish_bolna_buyer_call(
        execution_id,
        status,
        reply.model_dump(mode="json") if reply else None,
        _safe_text(payload.get("termination_reason"), 120),
        duration,
    )
    if finalize and finished and not finished["already_terminal"]:
        await _dispatch_pending(app, str(finished["run_id"]))
    if finalize:
        await _finalize_if_done(app, str(mapping["run_id"]))
    return bool(finished and not finished["already_terminal"])


async def _recover_run_executions(
    app: FastAPI, run_id: str, *, deadline_reached: bool
) -> None:
    """Fetch unresolved executions; only time them out after deadline evidence/retries."""
    store: PostgresStore = app.state.store
    for call in store.list_unresolved_bolna_calls(run_id):
        execution_id = call["execution_id"]
        if not isinstance(execution_id, str):
            continue
        for attempt in range(3):
            try:
                payload = await _fetch_verified_execution(app, execution_id)
            except Exception as exc:
                if attempt < 2:
                    await asyncio.sleep(0.2 * (attempt + 1))
                    continue
                _LOGGER.warning(
                    "Bolna recovery fetch exhausted run_id=%s execution_id=%s error_type=%s",
                    run_id,
                    execution_id,
                    type(exc).__name__,
                )
                if deadline_reached:
                    store.timeout_bolna_buyer_call(execution_id, "recovery_fetch_failed_at_deadline")
                break
            if payload["status"] in _PROVIDER_TERMINAL:
                await _process_verified_execution(
                    app, execution_id, payload, call, finalize=not deadline_reached
                )
            elif deadline_reached:
                store.timeout_bolna_buyer_call(execution_id, "still_nonterminal_at_deadline")
            break


def _looks_like_real_secret(value: str) -> bool:
    if not value.strip():
        return False
    return not bool(re.search(r"(?i)(dummy|test|example|replace|your|changeme|smoke)", value))


def _matches_webhook_auth(
    request: Request, header: str | None, settings: BolnaSettings
) -> bool:
    if _matches_bearer(header, settings.webhook_token):
        return True
    client = request.client
    if client is None or not settings.webhook_allowed_ips:
        return False
    try:
        source = ipaddress.ip_address(client.host)
        allowed = {ipaddress.ip_address(value) for value in settings.webhook_allowed_ips}
    except ValueError:
        return False
    return source in allowed


def _worker_count_from_environment() -> int:
    value = os.getenv("BOLNA_WORKERS", os.getenv("WEB_CONCURRENCY", os.getenv("UVICORN_WORKERS", "1")))
    try:
        return int(value)
    except ValueError:
        _LOGGER.warning("Invalid worker-count environment setting; assuming one worker")
        return 1


def _build_farmer_request(payload: FarmerListingInput, scenario) -> FarmerRequest:
    listing = scenario.listing
    crop_value = payload.crop.strip().casefold()
    if crop_value not in {listing.crop.casefold(), listing.crop_local_name.casefold()}:
        raise HTTPException(
            status_code=422,
            detail="This supervised demo currently accepts only the crop configured in its scenario.",
        )
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    harvest_age_days = (today - payload.harvest_date).days
    if harvest_age_days < 0 or harvest_age_days > 3_650:
        raise HTTPException(status_code=422, detail="Harvest date must be today or within the past 10 years")
    location = scenario.farmer.location.model_copy(update={"village": payload.village.strip()})
    return FarmerRequest(
        farmer_id=scenario.farmer.id,
        farmer_name=scenario.farmer.name,
        location=location,
        preferred_language=scenario.farmer.preferred_language,
        listing_id=listing.id,
        crop=listing.crop,
        crop_local_name=listing.crop_local_name,
        variety=listing.variety,
        quantity_quintal=payload.quantity_quintal,
        quality_grade=payload.quality_grade.strip(),
        minimum_price_per_quintal=payload.minimum_price_per_quintal,
        urgency_hours=listing.urgency_hours,
        pickup_preferred=payload.pickup_preferred,
        pickup_arrangement=payload.pickup_arrangement,
        harvest_date=payload.harvest_date,
        notes=(
            f"Farmer-stated harvest date: {payload.harvest_date.isoformat()} "
            f"({harvest_age_days} day(s) ago)."
            + (f" Farmer-stated pickup arrangement: {payload.pickup_arrangement.strip()}."
               if payload.pickup_arrangement and payload.pickup_arrangement.strip() else "")
        ),
    )


async def _dispatch_pending(app: FastAPI, run_id: str) -> None:
    settings: BolnaSettings = app.state.settings
    store: PostgresStore = app.state.store
    client: BolnaClient | None = app.state.bolna_client
    if client is None:
        return
    async with app.state.dispatch_lock:
        while True:
            run = store.get_bolna_demo_run(run_id)
            if run is None:
                return
            deadline_at = run.get("deadline_at")
            if isinstance(deadline_at, datetime) and deadline_at <= datetime.now(ZoneInfo("UTC")):
                # On restart, do not launch calls that were still pending after
                # their durable demo deadline; finalization marks them timed out.
                return
            # The provider account limit applies across concurrent farmer runs,
            # not independently to each run. The process-wide lock serializes
            # claim/launch decisions for the single-worker demo deployment.
            active = store.count_active_bolna_buyer_calls(sorted(_ACTIVE))
            if active >= settings.max_concurrent_calls:
                return
            pending = store.claim_next_bolna_buyer_call(run_id)
            if pending is None:
                return
            buyer = next(
                (candidate for candidate in app.state.scenario.middlemen
                 if candidate.id == pending["middleman_id"]),
                None,
            )
            phone = settings.buyer_numbers.get(pending["middleman_id"])
            if buyer is None or phone is None:
                store.set_bolna_call_execution(
                    pending["id"], None, "failed", "buyer_configuration_missing"
                )
                continue
            farmer_request = FarmerRequest.model_validate(run["farmer_request"])
            user_data = {
                "run_id": run_id,
                "middleman_id": buyer.id,
                "middleman_name": buyer.name,
                "business_name": buyer.business_name,
                "farmer_location": farmer_request.location.label,
                "crop": farmer_request.crop,
                "crop_local_name": farmer_request.crop_local_name,
                "variety": farmer_request.variety,
                "quantity_quintal": str(farmer_request.quantity_quintal),
                "quality_grade": farmer_request.quality_grade,
                "harvest_date": farmer_request.harvest_date.isoformat() if farmer_request.harvest_date else "",
                "pickup_preferred": str(farmer_request.pickup_preferred).lower(),
                "pickup_arrangement": farmer_request.pickup_arrangement or "",
                "preferred_language": buyer.preferred_language,
            }
            try:
                execution_id = await client.place_call(
                    settings.buyer_agent_id,
                    phone,
                    user_data,
                    settings.outbound_from_number or None,
                )
            except Exception as exc:
                # Bolna may return 429 while a newly purchased caller ID activates; don't spin calls.
                store.set_bolna_call_execution(
                    pending["id"], None, "failed", "provider_dispatch_error"
                )
                _LOGGER.warning(
                    "Bolna dispatch failed run_id=%s buyer_call_id=%s error_type=%s",
                    run_id,
                    pending["id"],
                    type(exc).__name__,
                )
            else:
                store.set_bolna_call_execution(pending["id"], execution_id, "queued")


async def _finalize_if_done(app: FastAPI, run_id: str) -> None:
    store: PostgresStore | None = app.state.store
    if store is None:
        return
    initial_run = store.get_bolna_demo_run(run_id)
    deadline_at = initial_run.get("deadline_at") if initial_run else None
    if (
        initial_run is not None
        and initial_run["result"] is None
        and isinstance(deadline_at, datetime)
        and deadline_at <= datetime.now(ZoneInfo("UTC"))
    ):
        await _recover_run_executions(app, run_id, deadline_reached=True)
    async with app.state.run_locks.setdefault(run_id, asyncio.Lock()):
        run = store.get_bolna_demo_run(run_id)
        if run is None or not run["calls"]:
            return
        if run["result"] is None:
            if not store.claim_bolna_run_finalization(run_id, datetime.now(ZoneInfo("UTC"))):
                return
            run = store.get_bolna_demo_run(run_id)
            if run is None:
                return
            result = _build_result(app.state.scenario, run)
            timed_out = any(call["status"] == "timed_out" for call in run["calls"])
            all_completed = all(call["status"] == "completed" for call in run["calls"])
            run_status = "completed" if all_completed else ("partial" if result.offers or timed_out else "no_offers")
            if timed_out:
                result = result.model_copy(update={
                    "report_text": result.report_text + " Partial result: one or more buyer calls did not finish before the demo deadline."
                })
            store.update_bolna_run_result(
                run_id,
                run_status,
                result.model_dump(mode="json"),
                "pending",
            )
            run = store.get_bolna_demo_run(run_id)
        if not store.claim_bolna_notification(run_id):
            return
        telegram: TelegramSender | None = app.state.telegram
        if telegram is None:
            store.set_bolna_notification_status(run_id, "failed")
            return
        try:
            message_id = await telegram.send_message(
                app.state.settings.telegram_chat_id,
                _telegram_result(run["result"]),
            )
        except Exception as exc:
            _LOGGER.warning("Telegram send failed run_id=%s error_type=%s", run_id, type(exc).__name__)
            store.set_bolna_notification_status(run_id, "failed")
        else:
            store.set_bolna_notification_status(run_id, "sent", message_id)


def _build_result(scenario, run: dict[str, object]) -> SimulationResult:
    request = FarmerRequest.model_validate(run["farmer_request"])
    assessments = assess_markets(request, scenario.markets)
    buyers = {buyer.id: buyer for buyer in scenario.middlemen}
    offers = []
    completed_count = 0
    for call in run["calls"]:
        if call["status"] != "completed":
            continue
        completed_count += 1
        reply_data = call.get("reply")
        buyer = buyers.get(call["middleman_id"])
        if not isinstance(reply_data, dict) or buyer is None:
            continue
        try:
            reply = BuyerReply.model_validate(reply_data)
            offer = _offer_from_reply(request, buyer, reply, [], rounds=0)
        except (ValueError, TypeError, InvalidOperation):
            offer = None
        if offer is not None:
            offers.append(offer)
    ranked = rank_offers(offers)
    recommended = next(
        (offer.middleman_id for offer in ranked if offer.status is OfferStatus.QUALIFIED), None
    )
    if recommended is None:
        report = (
            f"No complete provisional offer met the farmer's minimum price of "
            f"₹{request.minimum_price_per_quintal} per quintal. No sale has been agreed."
        )
    else:
        best = next(offer for offer in ranked if offer.middleman_id == recommended)
        pickup = "buyer pickup" if best.pickup_available else "farmer-arranged transport"
        report = (
            f"Best provisional offer: {best.business_name} at ₹{best.final_price_per_quintal} "
            f"per quintal, {pickup}, payment in {best.payment_delay_days} day(s). "
            f"Estimated net total: ₹{best.estimated_net_total}. No sale or booking has been made."
        )
    return SimulationResult(
        run_id=str(run["id"]),
        scenario_id=scenario.id,
        scenario_title=scenario.title,
        farmer_request=request,
        intake_dialogue=[],
        market_assessments=assessments,
        offers=ranked,
        recommended_middleman_id=recommended,
        report_text=report,
        events=[
            WorkflowEvent(
                node="bolna_live_calls",
                message="Collected final structured call extractions and rejected calls without complete firm quotes.",
                data={"completed_calls": completed_count, "offer_count": len(ranked)},
            ),
            WorkflowEvent(
                node="offer_ranker",
                message="Ranked valid provisional quotes by risk-adjusted net return.",
                data={"recommended_middleman_id": recommended},
            ),
        ],
    )


def _extract_buyer_reply(payload: dict[str, object]) -> BuyerReply | None:
    extracted = payload.get("extracted_data")
    if not isinstance(extracted, dict):
        return None
    try:
        reply = BuyerReply.model_validate(_normalize_extracted_data(extracted))
        valid, _reason = _validated_terms(reply)
        if reply.intent != "offer_terms" or reply.confidence is None or reply.confidence < 0.65 or not valid:
            return None
        return reply
    except Exception:
        return None


def _normalize_extracted_data(extracted: dict[str, object]) -> dict[str, object]:
    """Accept legacy flat fields and current category/extraction webhook values."""
    expected = set(BuyerReply.model_fields)
    if expected.intersection(extracted):
        return extracted
    values: dict[str, object] = {}
    confidences: list[float] = []
    for category in extracted.values():
        if not isinstance(category, dict):
            continue
        for name, result in category.items():
            if name not in expected or not isinstance(result, dict):
                continue
            if result.get("status") == "skipped":
                continue
            if name == "confidence":
                # Confidence belongs to each extraction result's metadata. The
                # configured confidence extraction can itself be a field, but
                # must not override the conservative minimum across fields.
                continue
            value = result.get("objective")
            if value is None:
                value = result.get("subjective")
            if isinstance(value, str) and not value.strip():
                # Bolna may represent an unanswered nullable extraction as an
                # empty string. Preserve its meaning as missing data instead
                # of passing it to Pydantic numeric parsing.
                value = None
            if value is not None:
                values[name] = value
            confidence = result.get("confidence")
            try:
                # An unanswered optional field has no usable value and must
                # not lower the aggregate confidence for otherwise clear terms.
                if confidence is not None and value is not None:
                    confidences.append(float(confidence))
            except (TypeError, ValueError):
                continue
    if confidences:
        values["confidence"] = min(confidences)
    return values


def _telegram_result(serialized_result: object) -> str:
    if not isinstance(serialized_result, dict):
        return "Krishi Awaaz demo finished, but the result could not be loaded. Please check the run status."
    report = str(serialized_result.get("report_text", "No result was produced."))
    offers = serialized_result.get("offers")
    lines = ["Krishi Awaaz AI demo — friends are role-playing buyers.", report]
    if isinstance(offers, list):
        for offer in offers:
            if not isinstance(offer, dict):
                continue
            lines.append(
                f"{offer.get('rank') or '—'}. {offer.get('business_name', 'Buyer')}: "
                f"₹{offer.get('final_price_per_quintal', '—')}/quintal; "
                f"estimated net ₹{offer.get('estimated_net_total', '—')}; "
                f"payment in {offer.get('payment_delay_days', '—')} day(s)."
            )
    lines.append("Market figures are demo fixtures. Quotes are provisional; no sale or booking was made.")
    return "\n".join(lines)[:4096]


def _matches_bearer(header: str | None, secret: str) -> bool:
    return bool(header and secret and hmac.compare_digest(header, f"Bearer {secret}"))


def _safe_nonnegative_int(value: object) -> int:
    try:
        return max(0, int(value))
    except (ValueError, TypeError):
        return 0


def _safe_text(value: object, max_length: int) -> str | None:
    return value[:max_length] if isinstance(value, str) and value else None


def _scenario_catalog_path():
    from pathlib import Path

    return Path(__file__).resolve().parents[1] / "data" / "scenarios.json"
