
"""Spot market scanner for Crypto Opportunity Scanner."""

import math
import time

from config import (
    CANDIDATE_EXCHANGES,
    MAX_ACTIVE_EXCHANGES,
    MIN_SUCCESSFUL_EXCHANGES,
    VOLUME_LOOKBACK_PERIODS,
    RELATIVE_VOLUME_MIN,
    MAX_SPREAD_PERCENT,
    REQUEST_TIMEOUT_SECONDS,
)

from data_sources.exchanges.market_data import MarketDataClient
from discovery.exchange_selector import select_top_exchanges
from discovery.candidate_filter import (
    filter_and_rank_candidates,
    rank_candidates,
)
from discovery.asset_groups import (
    group_assets,
    summarize_asset_groups,
)
from filters.dynamic_volume import evaluate_volume
from scoring.opportunity_scorer import (
    score_opportunity,
    rank_opportunities,
)
from technical_analysis.multi_timeframe import (
    analyze_multiple_timeframes,
    DEFAULT_TIMEFRAMES,
)
from technical_analysis.market_structure import (
    analyze_market_structure,
)
from technical_analysis.ict import (
    analyze_fvg,
    analyze_order_blocks,
)
from technical_analysis.signal_adapter import (
    analyze_candidate_signal,
)


DEFAULT_BATCH_SIZE = 50
DEFAULT_FALLBACK_PER_BATCH = 5
ORDER_BOOK_LIMIT = 20
LIQUIDITY_ANALYSIS_LIMIT = 10
TECHNICAL_CANDLE_LIMIT = 100

ICT_MIN_GAP_PERCENT = 0.0
ICT_OB_LOOKBACK = 10
ICT_MIN_DISPLACEMENT_PERCENT = 0.5

VALID_SIGNALS = ("LONG", "SHORT", "NO_TRADE")

VALID_CONFLICT_SEVERITIES = (
    "NONE",
    "LOW",
    "MEDIUM",
    "HIGH",
    "CRITICAL",
)


def _chunks(items, size):
    """Yield fixed-size batches."""

    if size <= 0:
        raise ValueError("size must be greater than zero")

    for index in range(0, len(items), size):
        yield items[index:index + size]


def _safe_float(value):
    """Return a finite positive float, otherwise None."""

    try:
        number = float(value)

        if math.isfinite(number) and number > 0:
            return number

    except (TypeError, ValueError, OverflowError):
        pass

    return None


def _safe_nonnegative_float(value):
    """Return a finite nonnegative float, otherwise None."""

    try:
        number = float(value)

        if math.isfinite(number) and number >= 0:
            return number

    except (TypeError, ValueError, OverflowError):
        pass

    return None


def _safe_string_list(value):
    """Return a clean list of non-empty strings."""

    if not isinstance(value, (list, tuple)):
        return []

    return [
        item.strip()
        for item in value
        if isinstance(item, str) and item.strip()
    ]


def _get_market_metadata(markets):
    """Return dictionary-shaped market metadata."""

    if not isinstance(markets, dict):
        return {}

    return {
        symbol: dict(metadata)
        for symbol, metadata in markets.items()
        if isinstance(metadata, dict)
    }


def _apply_signal_fields(candidate, signal_analysis):
    """Expose signal-engine output in the candidate report."""

    if not isinstance(signal_analysis, dict):
        signal_analysis = {
            "status": "ERROR",
            "signal": "NO_TRADE",
            "reasons": ["INVALID_SIGNAL_ENGINE_OUTPUT"],
            "errors": ["Signal engine returned an invalid result."],
            "automatic_trading": False,
        }

    signal = signal_analysis.get("signal")

    if signal not in VALID_SIGNALS:
        signal = "NO_TRADE"

    severity = signal_analysis.get("conflict_severity")

    if severity not in VALID_CONFLICT_SEVERITIES:
        severity = None

    candidate["signal_analysis"] = signal_analysis

    # Main decision fields.
    candidate["signal"] = signal
    candidate["signal_status"] = signal_analysis.get(
        "status",
        "UNKNOWN",
    )

    # Multi-timeframe and ICT conflicts.
    candidate["conflict_severity"] = severity

    candidate["mtf_conflicts"] = _safe_string_list(
        signal_analysis.get("mtf_conflicts")
    )

    candidate["conflicting_timeframes"] = _safe_string_list(
        signal_analysis.get("conflicting_timeframes")
    )

    candidate["ict_conflicting_timeframes"] = _safe_string_list(
        signal_analysis.get("ict_conflicting_timeframes")
    )

    # Evidence and conflict scoring.
    candidate["evidence_score"] = signal_analysis.get(
        "evidence_score"
    )

    candidate["adjusted_evidence_score"] = signal_analysis.get(
        "adjusted_evidence_score"
    )

    candidate["evidence_coverage"] = signal_analysis.get(
        "evidence_coverage"
    )

    candidate["evidence_quality"] = signal_analysis.get(
        "evidence_quality"
    )

    candidate["conflict_penalty"] = signal_analysis.get(
        "conflict_penalty"
    )

    # Decision explanations.
    candidate["signal_reasons"] = _safe_string_list(
        signal_analysis.get("reasons")
    )

    candidate["signal_errors"] = _safe_string_list(
        signal_analysis.get("errors")
    )

    # This scanner is analysis-only.
    candidate["automatic_trading"] = False

    return candidate


def scan_exchange(exchange_id, market_type="spot"):
    """Scan all eligible Spot symbols on one exchange."""

    if market_type != "spot":
        raise ValueError("This scanner currently supports Spot only.")

    result = {
        "exchange": exchange_id,
        "market_type": "spot",
        "status": "ERROR",
        "markets_found": 0,
        "tickers_received": 0,
        "candidates": [],
        "errors": [],
    }

    try:
        with MarketDataClient(
            exchange_id,
            timeout=REQUEST_TIMEOUT_SECONDS * 1000,
        ) as client:

            markets = client.load_spot_markets()
            result["markets_found"] = len(markets)

            if not markets:
                result["status"] = "NO_MARKETS"
                result["market_metadata"] = {}
                result["tickers"] = {}
                return result

            symbols = list(markets.keys())

            result["market_metadata"] = _get_market_metadata(markets)

            tickers = {}

            for batch in _chunks(symbols, DEFAULT_BATCH_SIZE):
                batch_tickers = client.get_tickers(
                    batch,
                    fallback_limit=DEFAULT_FALLBACK_PER_BATCH,
                )

                if isinstance(batch_tickers, dict):
                    tickers.update(batch_tickers)

                ticker_errors = getattr(
                    client,
                    "last_ticker_errors",
                    None,
                )

                if ticker_errors:
                    result["errors"].extend(ticker_errors)

            result["tickers_received"] = len(tickers)
            result["tickers"] = tickers

            result["status"] = (
                "OK"
                if tickers
                else "NO_TICKERS"
            )

    except Exception as error:
        result["errors"].append({
            "operation": "scan_exchange",
            "error": str(error),
        })

    return result


def scan_selected_exchanges(exchange_ids=None):
    """Scan selected exchanges without executing trades."""

    if exchange_ids is None:
        selected = select_top_exchanges()

        exchange_ids = [
            item["exchange"]
            for item in selected
            if isinstance(item, dict) and item.get("exchange")
        ]

    exchange_ids = list(dict.fromkeys(exchange_ids))

    if not exchange_ids:
        exchange_ids = list(
            CANDIDATE_EXCHANGES[:MAX_ACTIVE_EXCHANGES]
        )

    selected_ids = exchange_ids[:MAX_ACTIVE_EXCHANGES]

    results = []

    for exchange_id in selected_ids:
        print(f"Scanning {exchange_id} Spot markets...")

        result = scan_exchange(exchange_id)
        results.append(result)

        print(
            f"{exchange_id}: {result['status']} | "
            f"markets={result['markets_found']} | "
            f"tickers={result['tickers_received']}"
        )

    successful = [
        item
        for item in results
        if item["status"] == "OK"
    ]

    return {
        "market_type": "spot",
        "selected_exchanges": selected_ids,
        "successful_exchanges": len(successful),
        "exchange_results": results,
        "status": (
            "OK"
            if len(successful) >= MIN_SUCCESSFUL_EXCHANGES
            else "INSUFFICIENT_EXCHANGES"
        ),
    }


def _analyze_one_candidate(candidate, client):
    """Analyze liquidity, technical data, structure and ICT."""

    symbol = candidate["symbol"]

    result = {
        "exchange": candidate["exchange"],
        "symbol": symbol,
        "status": "INSUFFICIENT_DATA",
        "relative_volume": None,
        "spread_ok": None,
        "depth_ok": None,
        "liquidity_score": None,
        "scoring_status": "INSUFFICIENT_DATA",
        "technical_analysis": None,
        "technical_errors": {},
        "market_structure_analysis": {},
        "market_structure_errors": {},
        "ict_analysis": {},
        "ict_errors": {},
        "errors": [],
    }

    # ---------------------------------------------------------
    # 1. Fetch candles for all technical timeframes
    # ---------------------------------------------------------

    market_data = {}

    for timeframe in DEFAULT_TIMEFRAMES:
        try:
            candles = client.get_ohlcv(
                symbol,
                timeframe=timeframe,
                limit=TECHNICAL_CANDLE_LIMIT,
            )

            if isinstance(candles, (list, tuple)) and len(candles) > 1:
                # Exclude the currently forming candle.
                completed_candles = list(candles[:-1])
                market_data[timeframe] = completed_candles

            else:
                completed_candles = []
                market_data[timeframe] = []

                result["technical_errors"][timeframe] = (
                    "Insufficient candles."
                )

            # -------------------------------------------------
            # 2. Market Structure analysis
            # -------------------------------------------------

            try:
                result["market_structure_analysis"][timeframe] = (
                    analyze_market_structure(completed_candles)
                )

            except Exception as error:
                result["market_structure_analysis"][timeframe] = None
                result["market_structure_errors"][timeframe] = str(error)

            # -------------------------------------------------
            # 3. ICT analysis: FVG and Order Blocks
            # -------------------------------------------------

            ict_result = {
                "status": "INSUFFICIENT_DATA",
                "fvg": None,
                "order_blocks": None,
            }

            try:
                ict_result["fvg"] = analyze_fvg(
                    completed_candles,
                    include_forming_candle=True,
                    min_gap_percent=ICT_MIN_GAP_PERCENT,
                )

            except Exception as error:
                result["ict_errors"].setdefault(
                    timeframe,
                    {},
                )["fvg"] = str(error)

            try:
                ict_result["order_blocks"] = analyze_order_blocks(
                    completed_candles,
                    include_forming_candle=True,
                    lookback=ICT_OB_LOOKBACK,
                    min_displacement_percent=(
                        ICT_MIN_DISPLACEMENT_PERCENT
                    ),
                )

            except Exception as error:
                result["ict_errors"].setdefault(
                    timeframe,
                    {},
                )["order_blocks"] = str(error)

            fvg_result = ict_result["fvg"]
            ob_result = ict_result["order_blocks"]

            fvg_ok = (
                isinstance(fvg_result, dict)
                and fvg_result.get("status") == "CALCULATED"
            )

            ob_ok = (
                isinstance(ob_result, dict)
                and ob_result.get("status") == "CALCULATED"
            )

            if fvg_ok or ob_ok:
                ict_result["status"] = "CALCULATED"

            result["ict_analysis"][timeframe] = ict_result

        except Exception as error:
            market_data[timeframe] = []
            result["technical_errors"][timeframe] = str(error)

            result["market_structure_analysis"][timeframe] = None
            result["market_structure_errors"][timeframe] = str(error)

            result["ict_analysis"][timeframe] = {
                "status": "ERROR",
                "fvg": None,
                "order_blocks": None,
            }

            result["ict_errors"][timeframe] = {
                "candles": str(error),
            }

    # ---------------------------------------------------------
    # 4. Multi-timeframe technical analysis
    # ---------------------------------------------------------

    try:
        result["technical_analysis"] = analyze_multiple_timeframes(
            market_data
        )

    except Exception as error:
        result["technical_errors"]["analysis"] = str(error)

    # ---------------------------------------------------------
    # 5. Existing liquidity analysis
    # ---------------------------------------------------------

    try:
        candles = client.get_ohlcv(
            symbol,
            timeframe="1h",
            limit=VOLUME_LOOKBACK_PERIODS + 2,
        )

        if (
            not isinstance(candles, (list, tuple))
            or len(candles) < 3
        ):
            result["errors"].append(
                "Insufficient OHLCV candles for liquidity analysis."
            )
            return result

        # Exclude the currently forming candle.
        completed = candles[:-1]

        current_volume = _safe_float(
            completed[-1].get("volume")
        )

        historical_volumes = [
            candle.get("volume")
            for candle in completed[:-1]
            if isinstance(candle, dict)
        ]

        ticker = client.get_ticker(symbol) or {}

        order_book = client.get_order_book(
            symbol,
            limit=ORDER_BOOK_LIMIT,
        )

        evaluation = evaluate_volume(
            current_volume,
            historical_volumes,
            ticker.get("bid"),
            ticker.get("ask"),
            order_book,
            relative_volume_min=RELATIVE_VOLUME_MIN,
            max_spread_percent=MAX_SPREAD_PERCENT,
        )

        if isinstance(evaluation, dict):
            result.update(evaluation)

    except Exception as error:
        result["errors"].append(str(error))

    return result


def analyze_candidate_liquidity(candidate):
    """Analyze one candidate's liquidity and technical data."""

    if not isinstance(candidate, dict):
        return {
            "status": "INVALID_CANDIDATE",
            "errors": ["Candidate must be a dictionary."],
        }

    exchange_id = candidate.get("exchange")
    symbol = candidate.get("symbol")

    if not exchange_id or not symbol:
        return {
            "status": "INVALID_CANDIDATE",
            "errors": ["Exchange or symbol is missing."],
        }

    try:
        with MarketDataClient(
            exchange_id,
            timeout=REQUEST_TIMEOUT_SECONDS * 1000,
        ) as client:

            return _analyze_one_candidate(
                candidate,
                client,
            )

    except Exception as error:
        return {
            "exchange": exchange_id,
            "symbol": symbol,
            "status": "ERROR",
            "scoring_status": "INSUFFICIENT_DATA",
            "liquidity_score": None,
            "technical_analysis": None,
            "market_structure_analysis": {},
            "market_structure_errors": {
                "analysis": str(error),
            },
            "ict_analysis": {},
            "ict_errors": {
                "analysis": str(error),
            },
            "errors": [str(error)],
        }


def analyze_top_candidate_liquidity(
    candidates,
    limit=LIQUIDITY_ANALYSIS_LIMIT,
):
    """Analyze liquidity, technical data, structure and ICT."""

    if not isinstance(candidates, (list, tuple)):
        return []

    try:
        limit = max(0, int(limit))

    except (TypeError, ValueError, OverflowError):
        return []

    selected = rank_candidates(candidates)[:limit]

    results = []

    for candidate in selected:
        analysis = analyze_candidate_liquidity(candidate)

        results.append({
            **candidate,
            "liquidity_analysis": analysis,
            "technical_analysis": (
                analysis.get("technical_analysis")
                if isinstance(analysis, dict)
                else None
            ),
            "market_structure_analysis": (
                analysis.get("market_structure_analysis", {})
                if isinstance(analysis, dict)
                else {}
            ),
            "market_structure_errors": (
                analysis.get("market_structure_errors", {})
                if isinstance(analysis, dict)
                else {}
            ),
            "ict_analysis": (
                analysis.get("ict_analysis", {})
                if isinstance(analysis, dict)
                else {}
            ),
            "ict_errors": (
                analysis.get("ict_errors", {})
                if isinstance(analysis, dict)
                else {}
            ),
        })

    return results


def rank_scan_candidates(scan_results):
    """Normalize, filter, and rank all received Spot tickers."""

    candidates = filter_and_rank_candidates(scan_results)

    return rank_candidates(candidates)


def attach_opportunity_scores(
    candidates,
    liquidity_results=None,
):
    """
    Attach technical and liquidity evidence and evaluate signals.

    Market Structure and ICT are attached separately because
    their opportunity-scoring methods are not yet calibrated.

    The independent signal engine evaluates the available MTF,
    Ichimoku, Market Structure and ICT evidence.

    Its complete result is retained in signal_analysis, while
    important decision and conflict fields are exposed directly
    on each candidate for reporting and downstream consumers.
    """

    if not isinstance(candidates, (list, tuple)):
        return []

    analysis_map = {}

    if isinstance(liquidity_results, (list, tuple)):
        for result in liquidity_results:

            if not isinstance(result, dict):
                continue

            analysis = result.get(
                "liquidity_analysis",
                {},
            )

            if not isinstance(analysis, dict):
                continue

            key = (
                result.get("exchange"),
                result.get("symbol"),
            )

            analysis_map[key] = analysis

    scored_candidates = []

    for candidate in candidates:

        if not isinstance(candidate, dict):
            continue

        item = dict(candidate)

        key = (
            item.get("exchange"),
            item.get("symbol"),
        )

        analysis = analysis_map.get(key)

        evidence = {}

        if isinstance(analysis, dict):

            item["liquidity_analysis"] = analysis

            # -------------------------------------------------
            # Liquidity evidence
            # -------------------------------------------------

            liquidity_score = _safe_nonnegative_float(
                analysis.get("liquidity_score")
            )

            liquidity_confidence = _safe_nonnegative_float(
                analysis.get("confidence")
            )

            if (
                analysis.get("scoring_status") == "CALCULATED"
                and liquidity_score is not None
                and liquidity_score <= 100
                and liquidity_confidence is not None
                and liquidity_confidence <= 1
            ):
                evidence["liquidity"] = {
                    "score": liquidity_score,
                    "confidence": liquidity_confidence,
                }

            # -------------------------------------------------
            # Multi-timeframe technical evidence
            # -------------------------------------------------

            technical = analysis.get("technical_analysis")

            if isinstance(technical, dict):

                item["technical_analysis"] = technical

                overall = technical.get("overall", {})

                if isinstance(overall, dict):

                    technical_score = _safe_nonnegative_float(
                        overall.get("score")
                    )

                    technical_confidence = _safe_nonnegative_float(
                        overall.get("confidence")
                    )

                    if (
                        overall.get("status") == "CALCULATED"
                        and technical_score is not None
                        and technical_score <= 100
                        and technical_confidence is not None
                        and technical_confidence <= 1
                    ):
                        evidence["technical"] = {
                            "score": technical_score,
                            "confidence": technical_confidence,
                        }

            # -------------------------------------------------
            # Market Structure analysis
            # -------------------------------------------------

            structure = analysis.get(
                "market_structure_analysis"
            )

            if isinstance(structure, dict):
                item["market_structure_analysis"] = structure
            else:
                item["market_structure_analysis"] = {}

            structure_errors = analysis.get(
                "market_structure_errors"
            )

            if isinstance(structure_errors, dict):
                item["market_structure_errors"] = structure_errors
            else:
                item["market_structure_errors"] = {}

            # -------------------------------------------------
            # ICT analysis
            # -------------------------------------------------

            ict = analysis.get("ict_analysis")

            if isinstance(ict, dict):
                item["ict_analysis"] = ict
            else:
                item["ict_analysis"] = {}

            ict_errors = analysis.get("ict_errors")

            if isinstance(ict_errors, dict):
                item["ict_errors"] = ict_errors
            else:
                item["ict_errors"] = {}

        else:
            item["market_structure_analysis"] = {}
            item["market_structure_errors"] = {}
            item["ict_analysis"] = {}
            item["ict_errors"] = {}

        # -----------------------------------------------------
        # 6. Opportunity scoring
        # -----------------------------------------------------

        item["scoring_evidence"] = evidence

        item["scoring"] = score_opportunity(
            evidence
        )

        # -----------------------------------------------------
        # 7. Evidence-based signal analysis
        # -----------------------------------------------------

        signal_input = {
            "technical_analysis": item.get(
                "technical_analysis"
            ),
            "market_structure_analysis": item.get(
                "market_structure_analysis",
                {},
            ),
            "ict_analysis": item.get(
                "ict_analysis",
                {},
            ),
        }

        try:
            signal_analysis = analyze_candidate_signal(
                signal_input
            )

            if not isinstance(signal_analysis, dict):
                raise TypeError(
                    "Signal engine returned a non-dictionary result."
                )

        except Exception as error:
            signal_analysis = {
                "status": "ERROR",
                "signal": "NO_TRADE",
                "reasons": ["SIGNAL_ANALYSIS_ERROR"],
                "errors": [str(error)],
                "automatic_trading": False,
            }

        _apply_signal_fields(
            item,
            signal_analysis,
        )

        scored_candidates.append(item)

    return scored_candidates


def build_scoring_summary(candidates):
    """Summarize opportunity scoring."""

    summary = {
        "total": 0,
        "calculated": 0,
        "not_calculated": 0,
        "insufficient_data": 0,
    }

    if not isinstance(candidates, (list, tuple)):
        return summary

    for candidate in candidates:

        if not isinstance(candidate, dict):
            continue

        scoring = candidate.get("scoring", {})

        if not isinstance(scoring, dict):
            scoring = {}

        summary["total"] += 1

        status = scoring.get("status")

        if status == "CALCULATED":
            summary["calculated"] += 1

        elif status == "NOT_CALCULATED":
            summary["not_calculated"] += 1

        elif status == "INSUFFICIENT_DATA":
            summary["insufficient_data"] += 1

    return summary


def build_signal_summary(candidates):
    """Summarize signal decisions and conflict severity."""

    summary = {
        "total": 0,
        "analyzed": 0,
        "errors": 0,
        "signals": {
            "LONG": 0,
            "SHORT": 0,
            "NO_TRADE": 0,
        },
        "conflict_severity": {
            severity: 0
            for severity in VALID_CONFLICT_SEVERITIES
        },
        "mtf_conflict_candidates": 0,
        "ict_conflict_candidates": 0,
    }

    if not isinstance(candidates, (list, tuple)):
        return summary

    for candidate in candidates:

        if not isinstance(candidate, dict):
            continue

        summary["total"] += 1

        signal = candidate.get("signal", "NO_TRADE")

        if signal not in VALID_SIGNALS:
            signal = "NO_TRADE"

        summary["signals"][signal] += 1

        signal_status = candidate.get(
            "signal_status",
            "UNKNOWN",
        )

        if signal_status == "ERROR":
            summary["errors"] += 1
        else:
            summary["analyzed"] += 1

        severity = candidate.get("conflict_severity")

        if severity in VALID_CONFLICT_SEVERITIES:
            summary["conflict_severity"][severity] += 1

        mtf_conflicts = _safe_string_list(
            candidate.get("mtf_conflicts")
        )

        ict_conflicts = _safe_string_list(
            candidate.get("ict_conflicting_timeframes")
        )

        if mtf_conflicts:
            summary["mtf_conflict_candidates"] += 1

        if ict_conflicts:
            summary["ict_conflict_candidates"] += 1

    return summary


def run_market_scan(
    exchange_ids=None,
    analyze_liquidity=True,
):
    """
    Build a Spot scan report using public market data only.

    This function does not execute trades or send Telegram messages.

    Calling it with its default arguments performs live public
    data requests.
    """

    started_at = time.time()

    scan = scan_selected_exchanges(exchange_ids)

    candidates = rank_scan_candidates(
        scan["exchange_results"]
    )

    groups = group_assets(candidates)

    group_summary = summarize_asset_groups(groups)

    liquidity_results = []

    if analyze_liquidity:
        liquidity_results = analyze_top_candidate_liquidity(
            candidates,
            limit=LIQUIDITY_ANALYSIS_LIMIT,
        )

    scored_candidates = attach_opportunity_scores(
        candidates,
        liquidity_results=liquidity_results,
    )

    ranked = rank_opportunities(
        scored_candidates
    )

    scoring_summary = build_scoring_summary(
        scored_candidates
    )

    signal_summary = build_signal_summary(
        scored_candidates
    )

    return {
        "market_type": "spot",
        "status": scan["status"],
        "selected_exchanges": scan["selected_exchanges"],
        "successful_exchanges": scan["successful_exchanges"],
        "total_candidates": len(scored_candidates),
        "candidates": scored_candidates,
        "ranked_opportunities": ranked,
        "scoring_summary": scoring_summary,
        "signal_summary": signal_summary,
        "asset_groups": groups,
        "asset_group_summary": group_summary,
        "liquidity_results": liquidity_results,
        "duration_seconds": round(
            time.time() - started_at,
            2,
        ),
        "automatic_trading": False,
        "telegram_sent": False,
    }
