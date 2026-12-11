from __future__ import annotations

from datetime import date

from sqlalchemy import create_engine, text

from scripts import smoke_local


class FakeResponse:
    def __init__(self, status_code: int, body: dict[str, object]) -> None:
        self.status_code = status_code
        self._body = body
        self.text = ""

    def json(self) -> dict[str, object]:
        return self._body


class FakeHttpClient:
    def __init__(self, *, base_url: str, timeout: float) -> None:
        self.base_url = base_url

    def __enter__(self) -> FakeHttpClient:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def get(self, path: str) -> FakeResponse:
        assert path == "/healthz"
        return FakeResponse(200, {"status": "configuration_required"})

    def post(self, path: str, *, json: dict[str, object], headers: dict[str, str] | None = None) -> FakeResponse:
        assert path == "/integrations/exotel/start-demo"
        if headers is None or headers.get("Authorization") != "Bearer smoke-test-tool-token-not-secret":
            return FakeResponse(401, {"detail": "Unauthorized"})
        if json["call_sid"] == "exotel-integration-test" and json["crop"] == "wheat":
            return FakeResponse(422, {"detail": "unsupported crop"})
        if json["call_sid"] == "exotel-integration-test" and json["village"] == "   ":
            return FakeResponse(422, {"detail": "whitespace village"})
        if json["call_sid"] == "exotel-integration-test" and json["harvest_date"] > date.today().isoformat():
            return FakeResponse(422, {"detail": "future date"})
        return FakeResponse(200, {"status": "validated", "dispatch": "not_started"})


def test_local_smoke_script_runs_all_checks_against_fakes(monkeypatch, tmp_path, capsys) -> None:
    database = create_engine(f"sqlite:///{tmp_path / 'smoke.db'}")
    with database.begin() as connection:
        connection.execute(text("CREATE TABLE bolna_demo_runs (inbound_call_sid TEXT NOT NULL)"))
    monkeypatch.setenv("SMOKE_TEST_MODE", "1")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///mocked-smoke.db")
    monkeypatch.setenv("SMOKE_BASE_URL", "http://127.0.0.1:8000")
    monkeypatch.delenv("BOLNA_API_KEY", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setattr(smoke_local.httpx, "Client", FakeHttpClient)
    monkeypatch.setattr(smoke_local, "create_engine", lambda _url: database)

    assert smoke_local.main() == 0
    output = capsys.readouterr().out
    assert output.count("PASS:") == 7
    assert "0 failed" in output
    database.dispose()


def test_local_smoke_script_refuses_real_looking_provider_secret(monkeypatch, capsys) -> None:
    monkeypatch.setenv("SMOKE_TEST_MODE", "1")
    monkeypatch.setenv("BOLNA_API_KEY", "sk_live_placeholder_value")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert smoke_local.main() == 2
    assert "remove real-looking" in capsys.readouterr().out
