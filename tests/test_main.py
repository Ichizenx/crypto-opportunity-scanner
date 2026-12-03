
import main


def test_default_mode_runs_exchange_check(monkeypatch):
    monkeypatch.setattr(main, "show_project_status", lambda: None)
    monkeypatch.setattr(main, "MIN_SUCCESSFUL_EXCHANGES", 1)

    monkeypatch.setattr(
        main,
        "select_top_exchanges",
        lambda: [{"exchange": "binance"}],
    )
    monkeypatch.setattr(
        main,
        "show_exchange_results",
        lambda results: None,
    )

    result = main.run_scanner([])

    assert result == 0


def test_exchange_check_fails_when_not_enough_exchanges(monkeypatch):
    monkeypatch.setattr(main, "show_project_status", lambda: None)
    monkeypatch.setattr(main, "MIN_SUCCESSFUL_EXCHANGES", 2)

    monkeypatch.setattr(
        main,
        "select_top_exchanges",
        lambda: [{"exchange": "binance"}],
    )
    monkeypatch.setattr(
        main,
        "show_exchange_results",
        lambda results: None,
    )

    result = main.run_scanner([])

    assert result == 1


def test_scan_and_report_uses_dry_run(monkeypatch):
    monkeypatch.setattr(main, "show_project_status", lambda: None)

    scan_result = {
        "status": "OK",
        "total_candidates": 1,
        "successful_exchanges": 2,
    }

    monkeypatch.setattr(
        main,
        "run_market_scan",
        lambda: scan_result,
    )

    captured = {}

    def fake_pipeline(result, *, dry_run=True):
        captured["scan_result"] = result
        captured["dry_run"] = dry_run

        return {
            "ok": True,
            "status": "DRY_RUN",
            "dry_run": True,
            "messages": ["Test Telegram report"],
            "delivery": {
                "sent_count": 0,
            },
        }

    monkeypatch.setattr(
        main,
        "run_telegram_pipeline",
        fake_pipeline,
    )

    result = main.run_scanner(["--scan-and-report"])

    assert result == 0
    assert captured["scan_result"] is scan_result
    assert captured["dry_run"] is True


def test_scan_and_report_returns_failure_when_pipeline_fails(monkeypatch):
    monkeypatch.setattr(main, "show_project_status", lambda: None)

    monkeypatch.setattr(
        main,
        "run_market_scan",
        lambda: {"status": "OK"},
    )

    monkeypatch.setattr(
        main,
        "run_telegram_pipeline",
        lambda result, *, dry_run=True: {
            "ok": False,
            "status": "FAILED",
            "dry_run": True,
            "messages": [],
            "delivery": {
                "sent_count": 0,
            },
        },
    )

    result = main.run_scanner(["--scan-and-report"])

    assert result == 1


def test_invalid_runtime_environment_prevents_execution(monkeypatch):
    monkeypatch.setattr(main, "show_project_status", lambda: None)
    monkeypatch.setattr(main, "RUNTIME_ENVIRONMENT", "invalid")

    def unexpected_call():
        raise AssertionError("Scanner must not run.")

    monkeypatch.setattr(
        main,
        "select_top_exchanges",
        unexpected_call,
    )

    monkeypatch.setattr(
        main,
        "run_market_scan",
        unexpected_call,
    )

    result = main.run_scanner(["--scan-and-report"])

    assert result == 1


def test_scan_error_is_handled_without_sending(monkeypatch):
    monkeypatch.setattr(main, "show_project_status", lambda: None)

    def fake_scan():
        raise RuntimeError("Simulated scanner failure")

    monkeypatch.setattr(
        main,
        "run_market_scan",
        fake_scan,
    )

    def unexpected_pipeline(*args, **kwargs):
        raise AssertionError("Pipeline must not run.")

    monkeypatch.setattr(
        main,
        "run_telegram_pipeline",
        unexpected_pipeline,
    )

    result = main.run_scanner(["--scan-and-report"])

    assert result == 1

