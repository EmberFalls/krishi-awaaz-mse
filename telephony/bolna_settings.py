"""Configuration for the Bolna-managed phone demo."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

_E164 = re.compile(r"^\+[1-9]\d{7,14}$")
_BUYER_ID = re.compile(r"^[A-Za-z0-9_-]{1,120}$")


@dataclass(frozen=True)
class BolnaSettings:
    api_key: str
    farmer_agent_id: str
    buyer_agent_id: str
    outbound_from_number: str
    tool_token: str
    webhook_token: str
    database_url: str
    public_base_url: str
    scenario_id: str
    telegram_bot_token: str
    telegram_chat_id: str
    buyer_numbers: dict[str, str]
    max_concurrent_calls: int = 2
    webhook_allowed_ips: tuple[str, ...] = ()
    run_deadline_seconds: int = 300

    @classmethod
    def from_environment(cls) -> BolnaSettings:
        mapping: dict[str, str] = {}
        for item in os.getenv("BOLNA_DEMO_BUYERS", "").split(","):
            if not item.strip():
                continue
            buyer_id, separator, phone = item.strip().partition("=")
            if not separator or not buyer_id.strip() or not phone.strip():
                raise ValueError("BOLNA_DEMO_BUYERS entries must use buyer_id=+E164 format.")
            if not _BUYER_ID.fullmatch(buyer_id.strip()):
                raise ValueError("Buyer IDs may contain only letters, numbers, underscores, and hyphens.")
            if not _E164.fullmatch(phone.strip()):
                raise ValueError(f"Buyer {buyer_id.strip()} phone must be in E.164 format.")
            if buyer_id.strip() in mapping:
                raise ValueError(f"Duplicate buyer ID in BOLNA_DEMO_BUYERS: {buyer_id.strip()}")
            mapping[buyer_id.strip()] = phone.strip()
        if len(mapping) > 3:
            raise ValueError("Configure at most three consenting demo buyers.")

        concurrency = _positive_int("BOLNA_MAX_CONCURRENT_CALLS", 2)
        if concurrency > 2:
            raise ValueError("BOLNA_MAX_CONCURRENT_CALLS must be 1 or 2 for the demo trial.")
        return cls(
            api_key=os.getenv("BOLNA_API_KEY", "").strip(),
            farmer_agent_id=os.getenv("BOLNA_FARMER_AGENT_ID", "").strip(),
            buyer_agent_id=os.getenv("BOLNA_BUYER_AGENT_ID", "").strip(),
            outbound_from_number=os.getenv("BOLNA_OUTBOUND_FROM_NUMBER", "").strip(),
            tool_token=os.getenv("BOLNA_TOOL_TOKEN", "").strip(),
            webhook_token=os.getenv("BOLNA_WEBHOOK_TOKEN", "").strip(),
            database_url=os.getenv("DATABASE_URL", "").strip(),
            public_base_url=os.getenv("VOICE_PUBLIC_BASE_URL", "").rstrip("/"),
            scenario_id=os.getenv("VOICE_SCENARIO_ID", "nashik-onion-001").strip(),
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
            buyer_numbers=mapping,
            max_concurrent_calls=concurrency,
            webhook_allowed_ips=tuple(
                ip.strip() for ip in os.getenv("BOLNA_WEBHOOK_ALLOWED_IPS", "").split(",") if ip.strip()
            ),
            run_deadline_seconds=_positive_int("RUN_DEADLINE_SECONDS", 300),
        )

    @property
    def missing_settings(self) -> list[str]:
        values = {
            "BOLNA_API_KEY": self.api_key,
            "BOLNA_BUYER_AGENT_ID": self.buyer_agent_id,
            "BOLNA_TOOL_TOKEN": self.tool_token,
            "BOLNA_WEBHOOK_TOKEN": self.webhook_token,
            "DATABASE_URL": self.database_url,
            "VOICE_PUBLIC_BASE_URL": self.public_base_url,
            "TELEGRAM_BOT_TOKEN": self.telegram_bot_token,
            "TELEGRAM_CHAT_ID": self.telegram_chat_id,
            "BOLNA_DEMO_BUYERS": self.buyer_numbers,
        }
        return [name for name, value in values.items() if not value]

    def validate(self) -> None:
        if self.missing_settings:
            raise ValueError("Missing Bolna demo settings: " + ", ".join(self.missing_settings))
        if len(self.tool_token) < 24 or len(self.webhook_token) < 24:
            raise ValueError("Bolna tool and webhook tokens must each be at least 24 characters.")
        if self.outbound_from_number and not _E164.fullmatch(self.outbound_from_number):
            raise ValueError("BOLNA_OUTBOUND_FROM_NUMBER must be in E.164 format.")
        if len(self.buyer_numbers) > 3:
            raise ValueError("Configure at most three consenting demo buyers.")


def _positive_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    try:
        value = int(raw) if raw is not None else default
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if value < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return value
