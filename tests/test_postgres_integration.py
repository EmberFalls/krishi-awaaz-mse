"""Opt-in real PostgreSQL persistence test used by scripts/run_tests.ps1."""

from __future__ import annotations

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from data.scenarios import load_scenarios
from db.database import (
    BolnaBuyerCallRow,
    PostgresStore,
    SimulationRunRow,
    VoiceAudioRow,
    VoiceCallRow,
)
from orchestration.workflow import execute_scenario
from telephony.contracts import CallSession, CallStatus, SynthesizedSpeech

pytestmark = pytest.mark.integration
CATALOG = Path(__file__).parents[1] / "data" / "scenarios.json"
@pytest.fixture
def postgres_store():
    if os.getenv("RUN_POSTGRES_TESTS") != "1":
        pytest.skip("RUN_POSTGRES_TESTS is not 1; PostgreSQL integration tests are opt-in.")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is unset; provide a throwaway PostgreSQL database URL.")
    admin_engine = create_engine(database_url)
    schema = f"test_bolna_{uuid4().hex[:16]}"
    with admin_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    isolated_url = make_url(database_url).update_query_dict(
        {"options": f"-csearch_path={schema}"}
    )
    store = PostgresStore(isolated_url.render_as_string(hide_password=False))
    try:
        yield store, schema, admin_engine
    finally:
        store.close()
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin_engine.dispose()


def test_postgres_saves_a_full_simulation_run(postgres_store) -> None:
    store, _schema, _admin = postgres_store
    scenario = load_scenarios(CATALOG)[0]
    result = asyncio.run(execute_scenario(scenario))
    store.create_schema()
    store.save_result(scenario, result)
    with Session(store.engine) as session:
        saved = session.scalar(
            select(SimulationRunRow).where(SimulationRunRow.id == result.run_id)
        )
    assert saved is not None
    assert saved.scenario_id == scenario.id


def test_postgres_call_retention_and_deletion_remove_call_audio(postgres_store) -> None:
    store, _schema, _admin = postgres_store
    call_id = f"retention-{uuid4().hex}"
    scenario = load_scenarios(CATALOG)[0]
    result = asyncio.run(execute_scenario(scenario))
    deletion_result = result.model_copy(update={"run_id": str(uuid4())})
    session = CallSession(
        call_id=call_id,
        scenario_id=scenario.id,
        caller_reference="kookoo:test",
        preferred_language=scenario.farmer.preferred_language,
        status=CallStatus.COMPLETED,
    )
    clip = SynthesizedSpeech(
        clip_id=f"clip-{uuid4().hex}",
        text="test prompt",
        language=scenario.farmer.preferred_language,
        audio_reference="memory://test",
        content=b"test-audio",
    )
    store.create_schema()
    store.save_result(scenario, result)
    store.save_voice_call(session, result)
    store.save_voice_audio(call_id, clip)
    with Session(store.engine) as db_session, db_session.begin():
        db_session.query(VoiceCallRow).filter_by(call_id=call_id).update(
            {VoiceCallRow.updated_at: datetime.now(UTC) - timedelta(days=31)}
        )
    assert store.delete_expired_voice_calls(30) == 1
    with Session(store.engine) as db_session:
        assert db_session.get(VoiceCallRow, call_id) is None
        assert db_session.get(VoiceAudioRow, clip.clip_id) is None
        assert db_session.get(SimulationRunRow, result.run_id) is None

    call_id = f"delete-{uuid4().hex}"
    session = session.model_copy(update={"call_id": call_id})
    clip = clip.model_copy(update={"clip_id": f"clip-{uuid4().hex}"})
    store.save_result(scenario, deletion_result)
    store.save_voice_call(session, deletion_result)
    store.save_voice_audio(call_id, clip)
    assert store.delete_voice_call(call_id) is True
    assert store.delete_voice_call(call_id) is False
    with Session(store.engine) as db_session:
        assert db_session.get(VoiceCallRow, call_id) is None
        assert db_session.get(VoiceAudioRow, clip.clip_id) is None
        assert db_session.get(SimulationRunRow, deletion_result.run_id) is None


def test_bolna_schema_and_new_columns_exist_after_create_schema(postgres_store) -> None:
    store, _schema, _admin = postgres_store
    store.create_schema()
    inspector = inspect(store.engine)
    assert {"bolna_demo_runs", "bolna_demo_buyer_calls"}.issubset(set(inspector.get_table_names()))
    run_columns = {column["name"] for column in inspector.get_columns("bolna_demo_runs")}
    assert {"notification_message_id", "dispatch_errors", "deadline_at"}.issubset(run_columns)


def test_create_schema_migrates_tables_from_old_bolna_schema(postgres_store) -> None:
    store, _schema, _admin = postgres_store
    with store.engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE bolna_demo_runs (
                id VARCHAR(36) PRIMARY KEY,
                inbound_call_sid VARCHAR(150) NOT NULL UNIQUE,
                scenario_id VARCHAR(120) NOT NULL,
                farmer_request JSONB NOT NULL,
                buyer_ids JSONB NOT NULL,
                status VARCHAR(30) NOT NULL,
                result JSONB NULL,
                notification_status VARCHAR(30) NOT NULL,
                created_at TIMESTAMPTZ NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL
            )
        """))
        connection.execute(text("""
            CREATE TABLE bolna_demo_buyer_calls (
                id VARCHAR(160) PRIMARY KEY,
                run_id VARCHAR(36) NOT NULL REFERENCES bolna_demo_runs(id) ON DELETE CASCADE,
                middleman_id VARCHAR(120) NOT NULL,
                execution_id VARCHAR(100) NULL UNIQUE,
                status VARCHAR(30) NOT NULL,
                reply JSONB NULL,
                termination_reason VARCHAR(120) NULL,
                conversation_duration INTEGER NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL
            )
        """))

    store.create_schema()
    run_columns = {column["name"] for column in inspect(store.engine).get_columns("bolna_demo_runs")}
    assert {"notification_message_id", "dispatch_errors", "deadline_at"}.issubset(run_columns)


def test_inbound_call_reference_unique_under_concurrent_inserts(postgres_store) -> None:
    store, _schema, _admin = postgres_store
    store.create_schema()
    call_sid = f"concurrent-{uuid4().hex}"

    def insert_run(index: int) -> bool:
        try:
            store.create_bolna_demo_run(
                f"{uuid4()}", call_sid, "scenario", {"test": True}, [f"buyer-{index}"]
            )
            return True
        except IntegrityError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        inserted = list(pool.map(insert_run, range(2)))
    assert sum(inserted) == 1


def test_claim_next_uses_skip_locked_and_claims_distinct_rows(postgres_store) -> None:
    store, _schema, _admin = postgres_store
    store.create_schema()
    run_id = str(uuid4())
    store.create_bolna_demo_run(run_id, f"skip-locked-{run_id}", "scenario", {}, ["buyer-a", "buyer-b"])
    first_id = f"{run_id}:buyer-a"
    with store.engine.connect() as connection:
        transaction = connection.begin()
        connection.execute(
            select(BolnaBuyerCallRow).where(BolnaBuyerCallRow.id == first_id).with_for_update()
        )
        claimed_while_locked = store.claim_next_bolna_buyer_call(run_id)
        transaction.rollback()
    assert claimed_while_locked is not None
    assert claimed_while_locked["id"] == f"{run_id}:buyer-b"
    claimed_after_unlock = store.claim_next_bolna_buyer_call(run_id)
    assert claimed_after_unlock is not None
    assert claimed_after_unlock["id"] == first_id


def test_run_finalization_and_notification_claims_have_one_winner(postgres_store) -> None:
    store, _schema, _admin = postgres_store
    store.create_schema()
    run_id = str(uuid4())
    store.create_bolna_demo_run(run_id, f"claim-{run_id}", "scenario", {}, ["buyer-a"])
    store.set_bolna_call_execution(f"{run_id}:buyer-a", "execution-a", "completed")
    barrier = Barrier(2)

    def claim_finalization() -> bool:
        barrier.wait()
        return store.claim_bolna_run_finalization(run_id, datetime.now(UTC))

    with ThreadPoolExecutor(max_workers=2) as pool:
        finalization_results = list(pool.map(lambda _: claim_finalization(), range(2)))
    assert sum(finalization_results) == 1
    store.update_bolna_run_result(run_id, "completed", {"offers": []}, "pending")

    notify_barrier = Barrier(2)

    def claim_notification() -> bool:
        notify_barrier.wait()
        return store.claim_bolna_notification(run_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        notification_results = list(pool.map(lambda _: claim_notification(), range(2)))
    assert sum(notification_results) == 1
    store.set_bolna_notification_status(run_id, "sent", 987)
    saved = store.get_bolna_demo_run(run_id)
    assert saved is not None
    assert saved["notification_message_id"] == 987
