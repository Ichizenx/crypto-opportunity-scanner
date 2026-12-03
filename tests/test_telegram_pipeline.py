
import pytest
import telegram_bot

from reporting.telegram_pipeline import run_telegram_pipeline


def make_scan_result():
    candidate = {
        "symbol": "BTC/USDT",
        "exchange": "binance",
        "signal": "LONG",
        "signal_status": "CALCULATED",
        "conflict_severity": "LOW",
        "evidence_score": 85,
        "adjusted_evidence_score": 80,
        "evidence_coverage": 0.9,
        "evidence_quality": 0.85,
        "conflict_penalty": 5,
        "mtf_conflicts": ["15m"],
        "conflicting_timeframes": ["15m", "1h"],
        "ict_conflicting_timeframes": ["4h"],
        "signal_reasons": ["MTF_ALIGNMENT"],
        "signal_errors": [],
        "automatic_trading": False,
    }

    return {
        "market_type": "spot",
        "status": "OK",
        "successful_exchanges": 2,
        "total_candidates": 1,
        "candidates": [candidate],
        "ranked_opportunities": [candidate],
        "duration_seconds": 2.5,
        "automatic_trading": False,
        "signal_summary": {
            "total": 1,
            "analyzed": 1,
            "errors": 0,
            "signals": {
                "LONG": 1,
                "SHORT": 0,
                "NO_TRADE": 0,
            },
            "conflict_severity": {
                "NONE": 0,
                "LOW": 1,
                "MEDIUM": 0,
                "HIGH": 0,
                "CRITICAL": 0,
            },
            "mtf_conflict_candidates": 1,
            "ict_conflict_candidates": 1,
        },
    }


def test_pipeline_builds_report_without_network_request(monkeypatch):
    def forbidden_request(*args, **kwargs):
        raise AssertionError("Network request must not happen.")

    monkeypatch.setattr(
        telegram_bot.requests,
        "post",
        forbidden_request,
    )

    result = run_telegram_pipeline(make_scan_result())

    assert result["ok"] is True
    assert result["status"] == "DRY_RUN"
    assert result["dry_run"] is True
    assert result["message_count"] >= 1
    assert result["delivery"]["sent_count"] == 0


def test_pipeline_report_contains_signal_and_conflicts(monkeypatch):
    monkeypatch.setattr(
        telegram_bot.requests,
        "post",
        lambda *args, **kwargs: pytest.fail(
            "Unexpected network request."
        ),
    )

    result = run_telegram_pipeline(make_scan_result())

    report = "\n".join(result["messages"])

    assert "BTC/USDT" in report
    assert "LONG" in report
    assert "LOW" in report
    assert "15m" in report
    assert "4h" in report
    assert "Automatic trading: DISABLED" in report


def test_pipeline_passes_messages_to_sender(monkeypatch):
    captured = {}

    def fake_sender(messages, *, dry_run=True):
        captured["messages"] = messages
        captured["dry_run"] = dry_run

        return {
            "ok": True,
            "status": "DRY_RUN",
            "total": len(messages),
            "processed": len(messages),
            "sent_count": 0,
            "results": [],
        }

    monkeypatch.setattr(
        "reporting.telegram_pipeline.send_telegram_report",
        fake_sender,
    )

    result = run_telegram_pipeline(
        make_scan_result(),
        dry_run=True,
    )

    assert result["ok"] is True
    assert captured["dry_run"] is True
    assert captured["messages"] == result["messages"]


def test_explicit_send_mode_is_forwarded_to_sender(monkeypatch):
    captured = {}

    def fake_sender(messages, *, dry_run=True):
        captured["dry_run"] = dry_run

        return {
            "ok": True,
            "status": "SENT",
            "total": len(messages),
            "processed": len(messages),
            "sent_count": len(messages),
            "results": [],
        }

    monkeypatch.setattr(
        "reporting.telegram_pipeline.send_telegram_report",
        fake_sender,
    )

    result = run_telegram_pipeline(
        make_scan_result(),
        dry_run=False,
    )

    assert captured["dry_run"] is False
    assert result["status"] == "SENT"


def test_invalid_scan_result_raises_type_error():
    with pytest.raises(TypeError):
        run_telegram_pipeline([])


def test_invalid_dry_run_value_raises_type_error():
    with pytest.raises(TypeError):
        run_telegram_pipeline(
            make_scan_result(),
            dry_run="yes",
        )


def test_invalid_message_length_raises_value_error():
    with pytest.raises(ValueError):
        run_telegram_pipeline(
            make_scan_result(),
            max_message_length=50,
        )


def test_invalid_sender_result_raises_type_error(monkeypatch):
    monkeypatch.setattr(
        "reporting.telegram_pipeline.send_telegram_report",
        lambda *args, **kwargs: None,
    )

    with pytest.raises(TypeError):
        run_telegram_pipeline(make_scan_result())
