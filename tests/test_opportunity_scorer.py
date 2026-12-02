
import pytest

from scoring.opportunity_scorer import (
    DEFAULT_WEIGHTS,
    rank_opportunities,
    score_opportunity,
)


def valid_evidence():
    return {
        "technical": {"score": 80, "confidence": 0.9},
        "liquidity": {"score": 75, "confidence": 0.8},
        "onchain": {"score": 70, "confidence": 0.85},
        "fundamental": {"score": 65, "confidence": 0.8},
        "market_quality": {"score": 90, "confidence": 0.95},
    }


def test_default_weights_total_100():
    assert sum(DEFAULT_WEIGHTS.values()) == 100


def test_complete_evidence_calculates_score():
    result = score_opportunity(valid_evidence())

    assert result["status"] == "CALCULATED"
    assert result["final_score"] is not None
    assert 0 <= result["final_score"] <= 100
    assert result["coverage"] == 1.0


def test_missing_evidence_is_not_treated_as_zero():
    evidence = valid_evidence()
    evidence["onchain"] = None

    result = score_opportunity(evidence)

    assert result["categories"]["onchain"]["status"] == "MISSING"
    assert result["coverage"] == 0.8
    assert result["status"] == "CALCULATED"


def test_insufficient_coverage_does_not_calculate():
    evidence = {
        "technical": {"score": 80, "confidence": 0.9},
    }

    result = score_opportunity(evidence)

    assert result["status"] == "NOT_CALCULATED"
    assert result["final_score"] is None


def test_no_evidence_returns_insufficient_data():
    result = score_opportunity({})

    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["final_score"] is None


def test_invalid_score_is_rejected():
    evidence = valid_evidence()
    evidence["technical"]["score"] = 150

    result = score_opportunity(evidence)

    assert result["categories"]["technical"]["status"] == "INVALID"


def test_nan_score_is_rejected():
    evidence = valid_evidence()
    evidence["technical"]["score"] = float("nan")

    result = score_opportunity(evidence)

    assert result["categories"]["technical"]["status"] == "INVALID"


def test_invalid_confidence_is_rejected():
    evidence = valid_evidence()
    evidence["technical"]["confidence"] = 1.5

    result = score_opportunity(evidence)

    assert result["categories"]["technical"]["status"] == "INVALID"


def test_low_confidence_does_not_calculate():
    evidence = valid_evidence()

    for item in evidence.values():
        item["confidence"] = 0.2

    result = score_opportunity(evidence)

    assert result["status"] == "NOT_CALCULATED"
    assert result["final_score"] is None


def test_invalid_weights_raise_error():
    with pytest.raises(ValueError):
        score_opportunity(
            valid_evidence(),
            weights={"technical": -10},
        )


def test_invalid_evidence_type_raises_error():
    with pytest.raises(TypeError):
        score_opportunity([])


def test_rank_opportunities_descending():
    opportunities = [
        {
            "symbol": "BTC/USDT",
            "scoring": {
                "status": "CALCULATED",
                "final_score": 80,
            },
        },
        {
            "symbol": "ETH/USDT",
            "scoring": {
                "status": "CALCULATED",
                "final_score": 90,
            },
        },
        {
            "symbol": "ADA/USDT",
            "scoring": {
                "status": "NOT_CALCULATED",
                "final_score": None,
            },
        },
    ]

    result = rank_opportunities(opportunities)

    assert [item["symbol"] for item in result] == [
        "ETH/USDT",
        "BTC/USDT",
    ]


def test_rank_opportunities_rejects_invalid_input():
    assert rank_opportunities(None) == []

