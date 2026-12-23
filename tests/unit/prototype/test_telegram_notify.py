from __future__ import annotations

import httpx
import pytest

from fpl.prototype.telegram import (
    TelegramConfig,
    TelegramConfigError,
    TelegramSendError,
    send_telegram_message,
)


def test_config_from_env_requires_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    with pytest.raises(TelegramConfigError):
        TelegramConfig.from_env()


def test_config_from_env_reads_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:ABC")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "999")
    cfg = TelegramConfig.from_env()
    assert cfg.token == "123:ABC"
    assert cfg.chat_id == "999"


def test_send_telegram_message_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:ABC")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "999")

    def handler(request: httpx.Request) -> httpx.Response:
        assert "sendMessage" in str(request.url)
        return httpx.Response(200, json={"ok": True, "result": {}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = send_telegram_message("hello", client=client)
    assert result["ok"] is True


def test_send_message_raises_on_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:ABC")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "999")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"ok": False, "description": "bad request"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(TelegramSendError):
        send_telegram_message("hello", client=client)
