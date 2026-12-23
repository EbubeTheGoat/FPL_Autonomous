"""Send messages via Telegram Bot API (advice/notification use only)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

TELEGRAM_API_BASE = "https://api.telegram.org"


class TelegramConfigError(Exception):
    """Raised when Telegram configuration is missing or invalid."""


class TelegramSendError(Exception):
    """Raised when Telegram API returns a non-success response."""


@dataclass(frozen=True)
class TelegramConfig:
    token: str
    chat_id: str

    @classmethod
    def from_env(cls) -> TelegramConfig:
        token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
        chat_id = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
        if not token or not chat_id:
            raise TelegramConfigError(
                "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set."
            )
        return cls(token=token, chat_id=chat_id)


def send_telegram_message(
    text: str,
    *,
    client: httpx.Client | None = None,
    config: TelegramConfig | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Send a text message via Telegram Bot API and return the JSON response."""
    cfg = config or TelegramConfig.from_env()
    url = f"{TELEGRAM_API_BASE}/bot{cfg.token}/sendMessage"
    payload = {"chat_id": cfg.chat_id, "text": text}

    owns_client = client is None
    active_client = client if client is not None else httpx.Client(timeout=timeout)
    try:
        response = active_client.post(url, json=payload)
    except httpx.HTTPError as exc:
        if owns_client:
            active_client.close()
        raise TelegramSendError(f"Failed to send Telegram message: {exc}") from exc
    finally:
        if owns_client:
            active_client.close()

    try:
        data = response.json()
    except ValueError as exc:
        raise TelegramSendError("Telegram response was not valid JSON") from exc

    if response.status_code >= 400 or not bool(data.get("ok")):
        desc = data.get("description") if isinstance(data, dict) else None
        msg = f"Telegram API error (HTTP {response.status_code})"
        if desc:
            msg = f"{msg}: {desc}"
        raise TelegramSendError(msg)
    if not isinstance(data, dict):
        raise TelegramSendError("Telegram response was not a JSON object")
    return data
