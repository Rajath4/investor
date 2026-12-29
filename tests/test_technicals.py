"""Unit tests for Technical & Trend Analysis Engine and 4-Pillar Advisory Scorecard."""

import math
import numpy as np

from maximum_delta.advisor.quant_brain import build_four_pillar_scorecard, evaluate_reverse_dcf, scan_forensics
from maximum_delta.advisor.technicals import compute_technical_profile


def _make_bars(closes, volume_fn=None):
    bars = []
    for i, c in enumerate(closes):
        v = volume_fn(i, c) if volume_fn else 500_000.0
        bars.append(
            {
                "open": c * 0.995,
                "high": c * 1.01,
                "low": c * 0.99,
                "close": c,
                "volume": v,
            }
        )
    return bars


def test_technical_profile_stage2_uptrend():
    # Steady 260-day uptrend with stronger volume on up days
    rng = np.random.default_rng(42)
    closes = [100.0]
    for i in range(1, 260):
        step = 0.0045 + float(rng.normal(0, 0.004))
        closes.append(closes[-1] * (1.0 + step))
    bars = _make_bars(
        closes,
        volume_fn=lambda i, c: 900_000.0 if i > 0 and closes[i] > closes[i - 1] else 400_000.0,
    )
    tp = compute_technical_profile(bars)
    assert tp["stage"] == "stage_2"
    assert tp["stage_label"] == "Stage 2 Uptrend"
    assert tp["above_ma20"] is True
    assert tp["above_ma50"] is True
    assert tp["above_ma200"] is True
    assert tp["rsi14"] is not None and tp["rsi14"] > 50
    assert tp["macd_state"] in ("Bullish", "Bullish Crossover")
    assert tp["up_down_vol_ratio_20d"] is not None and tp["up_down_vol_ratio_20d"] > 1.2
    assert tp["support_level"] is not None and tp["support_level"] <= closes[-1]
    assert tp["trailing_stop_atr"] is not None and 0 < tp["trailing_stop_atr"] < closes[-1]
    assert tp["technical_score"] >= 70
    assert all(
        math.isfinite(v)
        for v in tp.values()
        if isinstance(v, float)
    )


def test_technical_profile_stage4_downtrend():
    closes = [200.0 * (0.996 ** i) for i in range(260)]
    bars = _make_bars(closes)
    tp = compute_technical_profile(bars)
    assert tp["stage"] == "stage_4"
    assert tp["stage_label"] == "Stage 4 Downtrend"
    assert tp["entry_timing"] == "Avoid — Downtrend"
    assert tp["above_ma50"] is False
    assert tp["above_ma200"] is False
    assert tp["technical_score"] <= 35


def test_technical_profile_extended_overbought_spike():
    closes = [100.0] * 210 + [100.0 * (1.03 ** i) for i in range(1, 25)]
    bars = _make_bars(closes)
    tp = compute_technical_profile(bars)
    assert tp["entry_timing"] == "Extended — Wait for Pullback"
    assert tp["rsi_zone"] == "Overbought"
    assert tp["rsi14"] is not None and tp["rsi14"] >= 75


def test_technical_profile_short_history_safe():
    bars = _make_bars([100.0 + i * 0.5 for i in range(12)])
    tp = compute_technical_profile(bars)
    assert tp["observations"] == 12
    assert tp["sma200"] is None
    assert tp["sma50"] is None
    assert tp["rsi14"] is None
    assert 0 <= tp["technical_score"] <= 100

    empty_tp = compute_technical_profile([])
    assert empty_tp["stage"] == "unknown"


def test_four_pillar_scorecard():
    vals = {
        "roce": 0.28,
        "roe": 0.25,
        "eps_growth": 0.32,
        "revenue_growth": 0.26,
        "margin": 0.22,
        "margin_delta_yoy": 0.035,
        "cash_conversion": 0.95,
        "debt_equity": 0.15,
        "pe": 24.0,
        "peg": 0.75,
        "pb": 4.2,
        "institutional_ownership": 0.32,
        "inst_delta_qoq": 0.015,
        "promoter_ownership": 0.62,
        "promoter_delta_qoq": 0.002,
    }
    rdcf = evaluate_reverse_dcf(pe=24.0, observed_growth=0.30)
    forensic = scan_forensics(vals, "Healthcare")
    tech = compute_technical_profile(_make_bars([100.0 * (1.003 ** i) for i in range(250)]))
    pillars = build_four_pillar_scorecard(vals, rdcf, forensic, tech)
    assert set(pillars.keys()) == {"technical", "fundamental", "valuation", "smart_money"}
    for p in pillars.values():
        assert 0 <= p["score"] <= 100
        assert p["label"] in ("Strong", "Solid", "Mixed", "Weak")
    assert pillars["fundamental"]["score"] >= 80
    assert pillars["smart_money"]["score"] >= 80


def test_four_pillar_valuation_capped_for_negative_economics():
    vals = {
        "roce": -0.076,
        "roe": -0.10,
        "eps_growth": 0.45,  # distorted low-base growth
        "revenue_growth": 0.30,
        "margin": -0.04,
        "pe": 38.7,
        "peg": 0.85,
        "pb": 2.1,
    }
    rdcf = evaluate_reverse_dcf(pe=38.7, observed_growth=0.45)
    assert rdcf["label"] == "Mispriced Compounder"  # raw RDCF looks cheap
    forensic = scan_forensics(vals, "Defence")
    tech = compute_technical_profile(_make_bars([100.0 * (0.998 ** i) for i in range(250)]))
    pillars = build_four_pillar_scorecard(vals, rdcf, forensic, tech)
    assert pillars["valuation"]["score"] <= 28.0
    assert pillars["valuation"]["label"] == "Weak"
    assert pillars["valuation"]["rdcf_label"] == "Negative Economics — P/E Unreliable"
