
"""Main entry point for Crypto Opportunity Scanner."""

import argparse
import sys

from config import (
    PROJECT_NAME,
    VERSION,
    MARKET_TYPE,
    RUNTIME_ENVIRONMENT,
    SUPPORTED_ENVIRONMENTS,
    EXCHANGE_SELECTION_MODE,
    CANDIDATE_EXCHANGES,
    VOLUME_FILTER_MODE,
    MAX_FINAL_CANDIDATES,
    ENABLE_AUTOMATIC_TRADING,
    MIN_SUCCESSFUL_EXCHANGES,
)

from discovery.exchange_selector import select_top_exchanges
from discovery.market_scanner import run_market_scan
from reporting.telegram_pipeline import run_telegram_pipeline


def show_project_status():
    """Display the current project configuration."""

    print("=" * 55)
    print(PROJECT_NAME)
    print("Version:", VERSION)
    print("=" * 55)

    print("Runtime environment:", RUNTIME_ENVIRONMENT)
    print("Supported environments:", ", ".join(SUPPORTED_ENVIRONMENTS))
    print("Market:", MARKET_TYPE)
    print("Exchange mode:", EXCHANGE_SELECTION_MODE)
    print("Candidate exchanges:", ", ".join(CANDIDATE_EXCHANGES))
    print("Volume filter:", VOLUME_FILTER_MODE)
    print("Maximum candidates:", MAX_FINAL_CANDIDATES)
    print("Minimum successful exchanges:", MIN_SUCCESSFUL_EXCHANGES)
    print("Automatic trading:", ENABLE_AUTOMATIC_TRADING)
    print("=" * 55)


def show_exchange_results(results):
    """Display exchange quality results."""

    print("\n" + "=" * 55)
    print("SPOT EXCHANGE QUALITY REPORT")
    print("=" * 55)

    if not results:
        print("No exchange returned usable market data.")
        return

    for rank, item in enumerate(results, start=1):
        print(f"\nRank: {rank}")
        print("Exchange:", item["exchange"])
        print("Final score:", item["score"])
        print("Active Spot markets:", item["spot_markets"])
        print("Liquidity score:", item["liquidity_score"])
        print("Data quality:", item["data_quality_score"])
        print("Market coverage:", item["market_coverage_score"])
        print("Spread score:", item["spread_score"])
        print("Tested symbols:", item["tested_symbols"])
        print("Received tickers:", item["received_tickers"])
        print("Status:", item["status"])
        print("-" * 55)


def run_exchange_check():
    """Run the existing exchange quality check."""

    print("\nChecking Spot exchanges using public market data...")

    try:
        selected = select_top_exchanges()
        show_exchange_results(selected)

        if len(selected) < MIN_SUCCESSFUL_EXCHANGES:
            print("\nERROR: Not enough successful exchanges.")
            print(
                "Required:",
                MIN_SUCCESSFUL_EXCHANGES,
                "| Available:",
                len(selected),
            )
            return 1

        print("\nExchange selection completed.")
        print("Successful exchanges:", len(selected))
        print("No automatic trades were placed.")

        return 0

    except Exception as error:
        print("\nScanner error:", error)
        return 1


def run_scan_and_report():
    """Run the full Spot scanner and create a Telegram preview.

    This function requests public market data.
    Telegram delivery remains in dry-run mode.
    No trades are executed.
    """

    print("\nStarting full Spot market scan...")
    print("Telegram delivery mode: DRY RUN")
    print("Automatic trading: DISABLED")

    try:
        scan_result = run_market_scan()

        if not isinstance(scan_result, dict):
            raise TypeError(
                "Market scanner returned an invalid result."
            )

        print("\nMarket scan completed.")
        print("Scan status:", scan_result.get("status", "UNKNOWN"))
        print(
            "Total candidates:",
            scan_result.get("total_candidates", 0),
        )
        print(
            "Successful exchanges:",
            scan_result.get("successful_exchanges", 0),
        )

        # Always keep Telegram in dry-run mode here.
        pipeline_result = run_telegram_pipeline(
            scan_result,
            dry_run=True,
        )

        if not isinstance(pipeline_result, dict):
            raise TypeError(
                "Telegram pipeline returned an invalid result."
            )

        messages = pipeline_result.get("messages", [])

        print("\n" + "=" * 55)
        print("TELEGRAM REPORT PREVIEW")
        print("=" * 55)

        if not messages:
            print("No report messages were generated.")

        for index, message in enumerate(messages, start=1):
            print(
                f"\n--- Message {index}/{len(messages)} ---"
            )
            print(message)

        delivery = pipeline_result.get("delivery", {})

        if not isinstance(delivery, dict):
            delivery = {}

        print("\n" + "=" * 55)
        print("TELEGRAM PIPELINE RESULT")
        print("=" * 55)
        print("Pipeline status:", pipeline_result.get("status"))
        print("Messages prepared:", len(messages))
        print("Messages actually sent:", delivery.get("sent_count", 0))
        print("Dry run:", pipeline_result.get("dry_run"))
        print("Automatic trading: DISABLED")
        print("=" * 55)

        return 0 if pipeline_result.get("ok") is True else 1

    except Exception as error:
        print("\nFull scan/report error:", error)
        print("No Telegram message was intentionally sent.")
        print("Automatic trading: DISABLED")
        return 1


def run_scanner(argv=None):
    """Choose the scanner operation from command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Crypto Opportunity Scanner"
    )

    parser.add_argument(
        "--scan-and-report",
        action="store_true",
        help=(
            "Run the full Spot market scan and prepare "
            "a Telegram report preview without sending it."
        ),
    )

    args = parser.parse_args(argv)

    show_project_status()

    if RUNTIME_ENVIRONMENT not in SUPPORTED_ENVIRONMENTS:
        print("\nERROR: Unsupported runtime environment.")
        print("Detected:", RUNTIME_ENVIRONMENT)
        return 1

    if args.scan_and_report:
        return run_scan_and_report()

    return run_exchange_check()


if __name__ == "__main__":
    sys.exit(run_scanner())
