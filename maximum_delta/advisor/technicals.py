"""Institutional Technical & Trend Analysis Engine (Pure NumPy, ₹0, <1ms/stock).

Computes Weinstein/Minervini Stage classification, RSI(14) with Wilder's smoothing,
MACD(12,26,9), SMA 20/50/150/200 alignment, Up/Down Volume Accumulation ratio,
Bollinger Band VCP squeeze, Support/Resistance levels, 2xATR volatility trailing stop,
and actionable Entry Timing — safely handling short histories with zero NaN/Inf output.
"""

from __future__ import annotations

import math
from typing import Any
import numpy as np


def _safe(val: float | None, digits: int = 2) -> float | None:
    if val is None or not isinstance(val, (int, float, np.floating, np.integer)):
        return None
    f = float(val)
    if not math.isfinite(f):
        return None
    return round(f, digits)


def _ema_series(values: np.ndarray, period: int) -> np.ndarray:
    alpha = 2.0 / (period + 1.0)
    out = np.empty_like(values, dtype=float)
    out[0] = values[0]
    for i in range(1, len(values)):
        out[i] = alpha * values[i] + (1.0 - alpha) * out[i - 1]
    return out


def _rsi_wilder(closes: np.ndarray, period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + float(gains[i])) / period
        avg_loss = (avg_loss * (period - 1) + float(losses[i])) / period
    if avg_loss <= 1e-12:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return float(100.0 - (100.0 / (1.0 + rs)))


def _extract_arrays(
    bars_or_closes: Any,
    highs: Any = None,
    lows: Any = None,
    volumes: Any = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    if bars_or_closes is None or len(bars_or_closes) == 0:
        empty = np.array([], dtype=float)
        return empty, empty, empty, empty

    first = bars_or_closes[0]
    if isinstance(first, dict):
        # Support either DB records ({"data": {"close": ...}}) or raw bar dicts ({"close": ...})
        rows = [b.get("data", b) if isinstance(b, dict) else {} for b in bars_or_closes]
        c = np.array([float(r.get("close") or 0.0) for r in rows], dtype=float)
        h = np.array([float(r.get("high") or r.get("close") or 0.0) for r in rows], dtype=float)
        l = np.array([float(r.get("low") or r.get("close") or 0.0) for r in rows], dtype=float)
        v = np.array([max(0.0, float(r.get("volume") or 0.0)) for r in rows], dtype=float)
        return c, h, l, v

    c = np.array([float(x) for x in bars_or_closes], dtype=float)
    h = np.array([float(x) for x in highs], dtype=float) if highs is not None and len(highs) == len(c) else c.copy()
    l = np.array([float(x) for x in lows], dtype=float) if lows is not None and len(lows) == len(c) else c.copy()
    v = np.array([max(0.0, float(x)) for x in volumes], dtype=float) if volumes is not None and len(volumes) == len(c) else np.zeros_like(c)
    return c, h, l, v


def compute_technical_profile(
    bars_or_closes: Any,
    highs: Any = None,
    lows: Any = None,
    volumes: Any = None,
) -> dict:
    """Compute comprehensive technical & trend indicators safely for any history length."""
    c, h, l, v = _extract_arrays(bars_or_closes, highs, lows, volumes)
    n = len(c)
    if n < 2 or c[-1] <= 0:
        return {
            "observations": n,
            "stage": "unknown",
            "stage_label": "Insufficient History",
            "entry_timing": "Insufficient Data",
            "technical_score": 50.0,
            "sma20": None,
            "sma50": None,
            "sma150": None,
            "sma200": None,
            "ema12": None,
            "ema26": None,
            "above_ma20": None,
            "above_ma50": None,
            "above_ma200": None,
            "ma200_rising": None,
            "dist_from_ma50_pct": None,
            "distance_high_52w": None,
            "rsi14": None,
            "rsi_zone": "Neutral",
            "macd_line": None,
            "macd_signal": None,
            "macd_hist": None,
            "macd_state": "Neutral",
            "up_down_vol_ratio_20d": None,
            "volume_signal": "Unavailable",
            "bb_width_pct": None,
            "volatility_squeeze": False,
            "atr14": None,
            "support_level": None,
            "resistance_level": None,
            "trailing_stop_atr": None,
        }

    price = float(c[-1])
    sma20 = float(np.mean(c[-20:])) if n >= 20 else None
    sma50 = float(np.mean(c[-50:])) if n >= 50 else None
    sma150 = float(np.mean(c[-150:])) if n >= 150 else None
    sma200 = float(np.mean(c[-200:])) if n >= 200 else None

    ma200_rising: bool | None = None
    if n >= 220 and sma200 is not None:
        prev_sma200 = float(np.mean(c[-220:-20]))
        ma200_rising = bool(sma200 > prev_sma200)
    elif n >= 140 and sma150 is not None:
        ref = float(np.mean(c[-140:-20])) if n >= 140 else float(np.mean(c[:-20]))
        ma200_rising = bool(sma150 >= ref) if ref > 0 else None

    ema12_arr = _ema_series(c, 12)
    ema26_arr = _ema_series(c, 26)
    ema12 = float(ema12_arr[-1])
    ema26 = float(ema26_arr[-1])

    above_ma20 = bool(price > sma20) if sma20 is not None else None
    above_ma50 = bool(price > sma50) if sma50 is not None else None
    above_ma200 = bool(price > sma200) if sma200 is not None else None
    dist_ma50 = float(price / sma50 - 1.0) if sma50 and sma50 > 0 else None

    res_window = min(n, 252)
    high_52w = float(np.max(h[-res_window:])) if res_window > 0 else price
    dist_high = float(price / high_52w - 1.0) if high_52w > 0 else 0.0

    # RSI (14-day Wilder)
    rsi14 = _rsi_wilder(c, 14)
    if rsi14 is None:
        rsi_zone = "Neutral"
    elif rsi14 >= 75:
        rsi_zone = "Overbought"
    elif rsi14 >= 55:
        rsi_zone = "Strong Momentum"
    elif rsi14 >= 40:
        rsi_zone = "Neutral"
    else:
        rsi_zone = "Oversold"

    # MACD (12, 26, 9)
    macd_line: float | None = None
    macd_sig: float | None = None
    macd_hist: float | None = None
    macd_state = "Neutral"
    if n >= 30:
        macd_series = ema12_arr - ema26_arr
        sig_series = _ema_series(macd_series, 9)
        hist_series = macd_series - sig_series
        macd_line = float(macd_series[-1])
        macd_sig = float(sig_series[-1])
        macd_hist = float(hist_series[-1])
        prev_hist = float(hist_series[-2]) if len(hist_series) >= 2 else macd_hist
        if macd_hist >= 0 and prev_hist < 0:
            macd_state = "Bullish Crossover"
        elif macd_hist < 0 and prev_hist >= 0:
            macd_state = "Bearish Crossover"
        elif macd_hist >= 0:
            macd_state = "Bullish"
        else:
            macd_state = "Bearish"

    # ATR (14)
    tr = np.maximum(
        h[1:] - l[1:],
        np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])),
    )
    atr_win = min(14, len(tr))
    atr14 = float(np.mean(tr[-atr_win:])) if atr_win > 0 else 0.0
    if atr14 <= 0 and n >= 10:
        # Close-only fallback (e.g. Screener chart where high == low == close)
        atr14 = float(np.mean(np.abs(np.diff(c[-min(15, n):]))))

    # Up/Down Volume Ratio (last 20 sessions)
    ud_ratio: float | None = None
    vol_signal = "Unavailable"
    if n >= 10 and np.sum(v[-min(20, n):]) > 0:
        win = min(20, n - 1)
        chg = np.diff(c[-win - 1:])
        vols = v[-win:]
        up_vol = float(np.sum(vols[chg > 0]))
        dn_vol = float(np.sum(vols[chg < 0]))
        if dn_vol <= 1e-9:
            ud_ratio = 5.0 if up_vol > 0 else 1.0
        else:
            ud_ratio = min(5.0, up_vol / dn_vol)
        if ud_ratio > 1.3:
            vol_signal = "Institutional Accumulation"
        elif ud_ratio < 0.75:
            vol_signal = "Distribution"
        else:
            vol_signal = "Balanced"

    # Bollinger Band Width (20, 2) for VCP squeeze detection
    bb_width: float | None = None
    vol_squeeze = False
    if n >= 20 and sma20 and sma20 > 0:
        sd20 = float(np.std(c[-20:], ddof=0))
        bb_width = float((4.0 * sd20) / sma20)
        vol_squeeze = bool(bb_width < 0.12)

    # Support / Resistance / Trailing Stop
    low20 = float(np.min(l[-min(20, n):]))
    if above_ma50 and sma50 is not None:
        support = max(sma50, low20) if low20 <= price else sma50
    elif sma200 is not None and price > sma200:
        support = sma200
    else:
        support = low20
    support = min(support, price)
    trailing_stop = max(0.01, price - 2.0 * atr14) if atr14 > 0 else max(0.01, price * 0.90)

    # Weinstein / Minervini Stage classification
    long_ma = sma200 if sma200 is not None else (sma150 if sma150 is not None else sma50)
    if sma50 is not None and long_ma is not None:
        is_aligned_full = (
            price > sma50
            and sma50 > (sma150 if sma150 is not None else long_ma)
            and (sma150 is None or sma150 > long_ma)
            and (ma200_rising is not False)
        )
        if sma200 is not None and is_aligned_full:
            stage, stage_label = "stage_2", "Stage 2 Uptrend"
        elif sma200 is None and price > sma50 and (sma50 >= long_ma):
            stage, stage_label = "stage_2", "Stage 2 Uptrend"
        elif price < sma50 and price < long_ma:
            stage, stage_label = "stage_4", "Stage 4 Downtrend"
        elif abs(price / long_ma - 1.0) <= 0.08 and (vol_squeeze or (dist_ma50 is not None and abs(dist_ma50) <= 0.05)):
            stage, stage_label = "stage_1", "Stage 1 Basing / Accumulation"
        elif (price < sma50 and price >= long_ma) or (
            macd_state in ("Bearish", "Bearish Crossover") and vol_signal == "Distribution"
        ):
            stage, stage_label = "stage_3", "Stage 3 Topping / Distribution"
        elif price > long_ma:
            stage, stage_label = "stage_1", "Stage 1 Basing / Accumulation"
        else:
            stage, stage_label = "stage_4", "Stage 4 Downtrend"
    elif above_ma20:
        stage, stage_label = "stage_1", "Stage 1 Basing / Accumulation"
    else:
        stage, stage_label = "stage_4", "Stage 4 Downtrend"

    # Actionable Entry Timing
    if stage == "stage_4":
        entry_timing = "Avoid — Downtrend"
    elif (rsi14 is not None and rsi14 >= 78.0) or (dist_ma50 is not None and dist_ma50 >= 0.22):
        entry_timing = "Extended — Wait for Pullback"
    elif dist_high >= -0.06 and (dist_ma50 is None or dist_ma50 <= 0.14) and bool(above_ma50):
        entry_timing = "Near Pivot / Breakout"
    elif bool(above_ma200 if above_ma200 is not None else above_ma50) and dist_ma50 is not None and -0.04 <= dist_ma50 <= 0.05:
        entry_timing = "Healthy Pullback to Support"
    else:
        entry_timing = "Base Building"

    # Composite 0-100 Technical Score
    # 1. Stage alignment (0-35)
    stage_pts = {"stage_2": 35.0, "stage_1": 21.0, "stage_3": 12.0, "stage_4": 3.0}.get(stage, 15.0)

    # 2. RSI momentum sweet spot (0-20; penalize extreme overbought chase >80)
    if rsi14 is None:
        rsi_pts = 10.0
    elif 55 <= rsi14 <= 72:
        rsi_pts = 20.0
    elif 72 < rsi14 <= 80:
        rsi_pts = 14.0
    elif rsi14 > 80:
        rsi_pts = 7.0
    elif 45 <= rsi14 < 55:
        rsi_pts = 13.0
    elif 35 <= rsi14 < 45:
        rsi_pts = 8.0
    else:
        rsi_pts = 5.0

    # 3. MACD state (0-15)
    macd_pts = {
        "Bullish Crossover": 15.0,
        "Bullish": 12.5,
        "Neutral": 7.5,
        "Bearish Crossover": 4.0,
        "Bearish": 2.5,
    }.get(macd_state, 7.5)

    # 4. Up/Down Volume Accumulation (0-15)
    if ud_ratio is None:
        vol_pts = 8.0
    elif ud_ratio >= 1.5:
        vol_pts = 15.0
    elif ud_ratio >= 1.3:
        vol_pts = 13.0
    elif ud_ratio >= 1.0:
        vol_pts = 9.5
    elif ud_ratio >= 0.75:
        vol_pts = 6.0
    else:
        vol_pts = 2.0

    # 5. Proximity to 52W High / VCP tightness (0-15)
    if dist_high >= -0.05:
        prox_pts = 15.0
    elif dist_high >= -0.15:
        prox_pts = 12.0
    elif dist_high >= -0.25:
        prox_pts = 8.0
    elif dist_high >= -0.35:
        prox_pts = 4.5
    else:
        prox_pts = 1.5
    if vol_squeeze and stage in ("stage_1", "stage_2"):
        prox_pts = min(15.0, prox_pts + 2.5)

    tech_score = round(max(5.0, min(100.0, stage_pts + rsi_pts + macd_pts + vol_pts + prox_pts)), 1)

    return {
        "observations": n,
        "stage": stage,
        "stage_label": stage_label,
        "entry_timing": entry_timing,
        "technical_score": tech_score,
        "sma20": _safe(sma20, 2),
        "sma50": _safe(sma50, 2),
        "sma150": _safe(sma150, 2),
        "sma200": _safe(sma200, 2),
        "ema12": _safe(ema12, 2),
        "ema26": _safe(ema26, 2),
        "above_ma20": above_ma20,
        "above_ma50": above_ma50,
        "above_ma200": above_ma200,
        "ma200_rising": ma200_rising,
        "dist_from_ma50_pct": _safe(dist_ma50, 4),
        "distance_high_52w": _safe(dist_high, 4),
        "rsi14": _safe(rsi14, 1),
        "rsi_zone": rsi_zone,
        "macd_line": _safe(macd_line, 3),
        "macd_signal": _safe(macd_sig, 3),
        "macd_hist": _safe(macd_hist, 3),
        "macd_state": macd_state,
        "up_down_vol_ratio_20d": _safe(ud_ratio, 2),
        "volume_signal": vol_signal,
        "bb_width_pct": _safe(bb_width, 4),
        "volatility_squeeze": vol_squeeze,
        "atr14": _safe(atr14, 2),
        "support_level": _safe(support, 2),
        "resistance_level": _safe(high_52w, 2),
        "trailing_stop_atr": _safe(trailing_stop, 2),
    }
