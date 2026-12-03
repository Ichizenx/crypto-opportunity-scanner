
"""Adapter between market scanner output and the evidence-based signal engine.

This module only transforms existing analysis data.
It does not fetch market data, invent values, or execute trades.

MTF, Ichimoku, market-structure and ICT conflict detection is
performed by the signal engine, not by this adapter.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from technical_analysis.signal_engine import (
    DEFAULT_TIMEFRAMES,
    analyze_evidence,
)


def _mapping(value: Any) -> Mapping[str, Any]:
    """Return a mapping or an empty mapping."""
    if isinstance(value, Mapping):
        return value
    return {}


def _copy_mapping(value: Any) -> dict[str, Any]:
    """Return a shallow dictionary copy of mapping data."""
    return dict(_mapping(value))


def _validate_timeframes(
    timeframes: tuple[str, ...],
) -> tuple[str, ...]:
    """Validate and normalize the requested timeframe sequence."""

    if not isinstance(timeframes, (tuple, list)):
        raise TypeError("timeframes must be a tuple or list")

    normalized = tuple(timeframes)

    if not normalized:
        raise ValueError("timeframes must not be empty")

    if any(
        not isinstance(timeframe, str) or not timeframe.strip()
        for timeframe in normalized
    ):
        raise ValueError(
            "every timeframe must be a non-empty string"
        )

    if len(set(normalized)) != len(normalized):
        raise ValueError("timeframes must not contain duplicates")

    return normalized


def build_signal_evidence(
    analysis: Mapping[str, Any],
    *,
    timeframes: tuple[str, ...] = DEFAULT_TIMEFRAMES,
) -> dict[str, Any]:
    """Convert one scanner candidate into signal-engine evidence.

    Expected scanner fields:
      - technical_analysis.timeframes
      - market_structure_analysis
      - ict_analysis

    Missing or malformed evidence is passed as empty data.
    Existing evidence is copied without calculating or fabricating
    market values.
    """

    if not isinstance(analysis, Mapping):
        raise TypeError("analysis must be a mapping")

    timeframes = _validate_timeframes(timeframes)

    technical = _mapping(analysis.get("technical_analysis"))
    raw_timeframes = _mapping(technical.get("timeframes"))

    raw_structure = _mapping(
        analysis.get("market_structure_analysis")
    )

    raw_ict = _mapping(analysis.get("ict_analysis"))

    mtf_evidence: dict[str, Any] = {}
    ichimoku_evidence: dict[str, Any] = {}
    structure_evidence: dict[str, Any] = {}
    ict_evidence: dict[str, Any] = {}

    for timeframe in timeframes:
        mtf_result = _copy_mapping(
            raw_timeframes.get(timeframe)
        )

        mtf_evidence[timeframe] = mtf_result

        indicators = _mapping(
            mtf_result.get("indicators")
        )

        ichimoku = _copy_mapping(
            indicators.get("ichimoku")
        )

        ichimoku_evidence[timeframe] = ichimoku

        structure_result = _copy_mapping(
            raw_structure.get(timeframe)
        )

        structure_evidence[timeframe] = structure_result

        ict_result = _mapping(
            raw_ict.get(timeframe)
        )

        fvg_result = _copy_mapping(
            ict_result.get("fvg")
        )

        order_block_result = _copy_mapping(
            ict_result.get("order_blocks")
        )

        ict_evidence[timeframe] = {
            "fvg": fvg_result,
            "order_blocks": order_block_result,
        }

    return {
        "timeframes": mtf_evidence,
        "ichimoku": ichimoku_evidence,
        "market_structure": structure_evidence,
        "ict": ict_evidence,
    }


def analyze_candidate_signal(
    analysis: Mapping[str, Any],
    *,
    timeframes: tuple[str, ...] = DEFAULT_TIMEFRAMES,
    **kwargs: Any,
) -> dict[str, Any]:
    """Build evidence and evaluate one scanner candidate.

    Conflict fields are produced by analyze_evidence, including:
      - conflict_severity
      - mtf_conflicts
      - ict_conflicting_timeframes
      - conflict_penalty
      - adjusted_evidence_score

    This adapter does not independently calculate these values.
    """

    timeframes = _validate_timeframes(timeframes)

    evidence = build_signal_evidence(
        analysis,
        timeframes=timeframes,
    )

    return analyze_evidence(
        evidence,
        timeframes=timeframes,
        **kwargs,
    )
