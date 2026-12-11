"""Small Telegram Bot API adapter for the supervised voice demo."""

from __future__ import annotations

import httpx


class TelegramSender:
    def __init__(self, bot_token: str, *, timeout_seconds: float = 12.0) -> None:
        if not bot_token.strip():
            raise ValueError("A Telegram bot token is required.")
        self._url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self._timeout = httpx.Timeout(timeout_seconds)

    async def send_message(self, chat_id: str, text: str) -> int | None:
        if not chat_id.strip():
            raise ValueError("A Telegram chat ID is required.")
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                self._url,
                json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
            )
            response.raise_for_status()
            body = response.json()
            if body.get("ok") is not True:
                raise RuntimeError("Telegram did not accept the result message.")
            result = body.get("result")
            message_id = result.get("message_id") if isinstance(result, dict) else None
            return message_id if isinstance(message_id, int) else None
