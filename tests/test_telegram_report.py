
import pytest

from reporting.telegram_report import (
    build_signal_summary_text,
    build_telegram_report,
    format_candidate,
)


def make_candidate():
    return {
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
        "signal_reasons": ["MTF_ALIGNMENT", "ICT_SUPPORT"],
        "signal_errors": [],
        "automatic_trading": False,
    }


def make_scan_result():
    candidate = make_candidate()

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


def test_format_candidate_contains_signal_and_conflicts():
    report = format_candidate(make_candidate(), rank=1)

    assert "BTC/USDT" in report
    assert "LONG" in report
    assert "LOW" in report
    assert "15m" in report
    assert "4h" in report
    assert "MTF_ALIGNMENT" in report


def test_format_candidate_marks_automatic_trading_disabled():
    report = format_candidate(make_candidate())

    assert "Automatic trading: DISABLED" in report


def test_missing_values_are_not_fabricated():
    candidate = {
        "symbol": "ETH/USDT",
        "exchange": "okx",
        "signal": "NO_TRADE",
    }

    report = format_candidate(candidate)

    assert "Evidence score: N/A" in report
    assert "Adjusted evidence score: N/A" in report
    assert "Conflict severity: N/A" in report
    assert "Reasons: N/A" in report


def test_invalid_signal_defaults_to_no_trade():
    candidate = make_candidate()
    candidate["signal"] = "BUY_NOW"

    report = format_candidate(candidate)

    assert "Signal: NO_TRADE" in report


def test_signal_summary_formats_counts():
    summary = make_scan_result()["signal_summary"]

    report = build_signal_summary_text(summary)

    assert "LONG: 1" in report
    assert "SHORT: 0" in report
    assert "NO_TRADE: 0" in report
    assert "LOW: 1" in report
    assert "Candidates with ICT conflicts: 1" in report


def test_build_telegram_report_returns_messages():
    messages = build_telegram_report(make_scan_result())

    assert isinstance(messages, list)
    assert len(messages) >= 1
    assert "CRYPTO OPPORTUNITY SCANNER" in messages[0]
    assert "SIGNAL SUMMARY" in messages[0]
    assert "BTC/USDT" in messages[0]


def test_long_report_is_split_into_multiple_messages():
    scan = make_scan_result()
    scan["ranked_opportunities"] = [
        {
            **make_candidate(),
            "symbol": f"COIN{index}/USDT",
            "signal_reasons": [
                "REASON_" + ("X" * 80)
                for _ in range(10)
            ],
        }
        for index in range(15)
    ]

    messages = build_telegram_report(
        scan,
        max_message_length=1000,
    )

    assert len(messages) > 1
    assert all(len(message) <= 1000 for message in messages)


def test_invalid_scan_result_raises_type_error():
    with pytest.raises(TypeError):
        build_telegram_report([])


def test_invalid_message_length_raises_value_error():
    with pytest.raises(ValueError):
        build_telegram_report(
            make_scan_result(),
            max_message_length=50,
        )


def test_report_does_not_claim_telegram_was_sent():
    report = "\n".join(
        build_telegram_report(make_scan_result())
    )

    assert "Automatic trading: DISABLED" in report
    assert "This report contains analysis only." in report
