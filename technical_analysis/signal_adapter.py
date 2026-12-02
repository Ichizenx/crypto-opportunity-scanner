
"""Adapter between market scanner output and the evidence-based signal engine.

This module only transforms existing analysis data.
It does not fetch market data, invent values, or execute trades.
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
    return value if isinstance(value, Mapping) else {}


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
    No market values are calculated or fabricated here.
    """

    if not isinstance(analysis, Mapping):
        raise TypeError("analysis must be a mapping")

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
        mtf_result = _mapping(raw_timeframes.get(timeframe))

        mtf_evidence[timeframe] = dict(mtf_result)

        indicators = _mapping(mtf_result.get("indicators"))
        ichimoku = _mapping(indicators.get("ichimoku"))

        ichimoku_evidence[timeframe] = dict(ichimoku)

        structure_result = _mapping(
            raw_structure.get(timeframe)
        )
        structure_evidence[timeframe] = dict(structure_result)

        ict_result = _mapping(raw_ict.get(timeframe))

        fvg_result = _mapping(ict_result.get("fvg"))
        order_block_result = _mapping(
            ict_result.get("order_blocks")
        )

        ict_evidence[timeframe] = {
            "fvg": dict(fvg_result),
            "order_blocks": dict(order_block_result),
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
    """Build evidence and evaluate one scanner candidate."""

    evidence = build_signal_evidence(
        analysis,
        timeframes=timeframes,
    )

    return analyze_evidence(
        evidence,
        timeframes=timeframes,
        **kwargs,
    )

