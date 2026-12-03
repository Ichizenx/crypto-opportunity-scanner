
import requests

import telegram_bot


def test_default_mode_is_dry_run(monkeypatch):
    def forbidden_request(*args, **kwargs):
        raise AssertionError("Network request must not happen.")

    monkeypatch.setattr(
        telegram_bot.requests,
        "post",
        forbidden_request,
    )

    result = telegram_bot.send_telegram_message("Test message")

    assert result["ok"] is True
    assert result["status"] == "DRY_RUN"
    assert result["sent"] is False


def test_empty_message_is_rejected():
    result = telegram_bot.send_telegram_message(
        "   ",
        dry_run=True,
    )

    assert result["ok"] is False
    assert result["status"] == "INVALID_MESSAGE"


def test_message_over_telegram_limit_is_rejected():
    message = "X" * 4097

    result = telegram_bot.send_telegram_message(
        message,
        dry_run=True,
    )

    assert result["ok"] is False
    assert result["status"] == "MESSAGE_TOO_LONG"


def test_disabled_alerts_prevent_network_request(monkeypatch):
    monkeypatch.setattr(
        telegram_bot.config,
        "ENABLE_TELEGRAM_ALERTS",
        False,
    )

    def forbidden_request(*args, **kwargs):
        raise AssertionError("Network request must not happen.")

    monkeypatch.setattr(
        telegram_bot.requests,
        "post",
        forbidden_request,
    )

    result = telegram_bot.send_telegram_message(
        "Test message",
        dry_run=False,
    )

    assert result["ok"] is False
    assert result["status"] == "DISABLED"
    assert result["sent"] is False


def test_missing_credentials_prevent_network_request(monkeypatch):
    monkeypatch.setattr(
        telegram_bot.config,
        "ENABLE_TELEGRAM_ALERTS",
        True,
    )
    monkeypatch.setattr(
        telegram_bot.config,
        "TELEGRAM_BOT_TOKEN",
        "",
    )
    monkeypatch.setattr(
        telegram_bot.config,
        "TELEGRAM_CHAT_ID",
        "",
    )

    def forbidden_request(*args, **kwargs):
        raise AssertionError("Network request must not happen.")

    monkeypatch.setattr(
        telegram_bot.requests,
        "post",
        forbidden_request,
    )

    result = telegram_bot.send_telegram_message(
        "Test message",
        dry_run=False,
    )

    assert result["ok"] is False
    assert result["status"] == "MISSING_CREDENTIALS"


def test_successful_send_uses_mocked_response(monkeypatch):
    monkeypatch.setattr(
        telegram_bot.config,
        "ENABLE_TELEGRAM_ALERTS",
        True,
    )
    monkeypatch.setattr(
        telegram_bot.config,
        "TELEGRAM_BOT_TOKEN",
        "TEST_TOKEN",
    )
    monkeypatch.setattr(
        telegram_bot.config,
        "TELEGRAM_CHAT_ID",
        "TEST_CHAT",
    )

    calls = []

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "ok": True,
                "result": {
                    "message_id": 123,
                },
            }

    def fake_post(url, json, timeout):
        calls.append({
            "url": url,
            "json": json,
            "timeout": timeout,
        })
        return FakeResponse()

    monkeypatch.setattr(
        telegram_bot.requests,
        "post",
        fake_post,
    )

    result = telegram_bot.send_telegram_message(
        "Mocked test",
        dry_run=False,
    )

    assert result["ok"] is True
    assert result["status"] == "SENT"
    assert result["sent"] is True
    assert result["message_id"] == 123

    assert len(calls) == 1
    assert calls[0]["json"]["text"] == "Mocked test"


def test_network_timeout_is_handled(monkeypatch):
    monkeypatch.setattr(
        telegram_bot.config,
        "ENABLE_TELEGRAM_ALERTS",
        True,
    )
    monkeypatch.setattr(
        telegram_bot.config,
        "TELEGRAM_BOT_TOKEN",
        "TEST_TOKEN",
    )
    monkeypatch.setattr(
        telegram_bot.config,
        "TELEGRAM_CHAT_ID",
        "TEST_CHAT",
    )

    def fake_post(*args, **kwargs):
        raise requests.Timeout("Simulated timeout")

    monkeypatch.setattr(
        telegram_bot.requests,
        "post",
        fake_post,
    )

    result = telegram_bot.send_telegram_message(
        "Mocked test",
        dry_run=False,
    )

    assert result["ok"] is False
    assert result["status"] == "TIMEOUT"
    assert result["sent"] is False


def test_telegram_api_rejection_is_handled(monkeypatch):
    monkeypatch.setattr(
        telegram_bot.config,
        "ENABLE_TELEGRAM_ALERTS",
        True,
    )
    monkeypatch.setattr(
        telegram_bot.config,
        "TELEGRAM_BOT_TOKEN",
        "TEST_TOKEN",
    )
    monkeypatch.setattr(
        telegram_bot.config,
        "TELEGRAM_CHAT_ID",
        "TEST_CHAT",
    )

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"ok": False}

    monkeypatch.setattr(
        telegram_bot.requests,
        "post",
        lambda *args, **kwargs: FakeResponse(),
    )

    result = telegram_bot.send_telegram_message(
        "Mocked test",
        dry_run=False,
    )

    assert result["ok"] is False
    assert result["status"] == "API_ERROR"
    assert result["sent"] is False


def test_report_dry_run_processes_all_messages():
    messages = [
        "First test message",
        "Second test message",
    ]

    result = telegram_bot.send_telegram_report(messages)

    assert result["ok"] is True
    assert result["status"] == "DRY_RUN"
    assert result["total"] == 2
    assert result["processed"] == 2
    assert result["sent_count"] == 0


def test_report_stops_after_first_failed_message(monkeypatch):
    monkeypatch.setattr(
        telegram_bot.config,
        "ENABLE_TELEGRAM_ALERTS",
        False,
    )

    def forbidden_request(*args, **kwargs):
        raise AssertionError("Network request must not happen.")

    monkeypatch.setattr(
        telegram_bot.requests,
        "post",
        forbidden_request,
    )

    result = telegram_bot.send_telegram_report(
        ["First message", "Second message"],
        dry_run=False,
    )

    assert result["ok"] is False
    assert result["status"] == "FAILED"
    assert result["total"] == 2
    assert result["processed"] == 1
    assert result["sent_count"] == 0
