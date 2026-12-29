"""Deterministic Real-Investor Analytics: 5 Lenses, Reverse-DCF & Forensic Scanner.

Scans all tracked NSE/BSE equities and ETFs locally at ₹0 cost with zero LLM hallucination.
"""

from datetime import datetime, timedelta
import math
import numpy as np

from ..corporate_actions import adjusted_history
from ..db import latest, records, stamp
from ..market import features as price_features, fundamentals as fund_features
from .outlook import build_outlook, compute_vol_stats
from .technicals import compute_technical_profile


def implied_growth_reverse_dcf(
    pe: float | None,
    discount_rate: float = 0.12,
    terminal_multiple: float = 18.0,
    years: int = 5,
) -> float | None:
    """Solve for the 5-year annual earnings growth rate implied by today's P/E multiple.

    Model: P/E = sum_{t=1..years} [payout * (1+g)^t / (1+r)^t] + terminal_multiple * (1+g)^years / (1+r)^years
    Assuming a standard 25% reinvestment-adjusted cash payout during high-growth years.
    """
    if pe is None or not math.isfinite(pe) or pe <= 0:
        return None

    payout = 0.25

    def fair_pe(g: float) -> float:
        pv_interim = sum(
            payout * ((1.0 + g) ** t) / ((1.0 + discount_rate) ** t)
            for t in range(1, years + 1)
        )
        pv_term = terminal_multiple * ((1.0 + g) ** years) / ((1.0 + discount_rate) ** years)
        return pv_interim + pv_term

    lo, hi = -0.25, 0.65
    if pe <= fair_pe(lo):
        return lo
    if pe >= fair_pe(hi):
        return hi
    for _ in range(32):
        mid = 0.5 * (lo + hi)
        if fair_pe(mid) < pe:
            lo = mid
        else:
            hi = mid
    return round(0.5 * (lo + hi), 4)


def evaluate_reverse_dcf(pe: float | None, observed_growth: float | None, is_etf: bool = False) -> dict:
    if is_etf:
        return {
            "status": "etf",
            "pe": None,
            "implied_growth_5y": None,
            "observed_growth": None,
            "growth_edge": None,
            "label": "Index / Commodity ETF",
            "summary": "Valued on underlying asset / index trend rather than single-company DCF.",
        }
    implied = implied_growth_reverse_dcf(pe)
    if implied is None:
        return {
            "status": "unavailable",
            "pe": pe,
            "implied_growth_5y": None,
            "observed_growth": observed_growth,
            "growth_edge": None,
            "label": "Valuation Data Pending",
            "summary": "Trailing P/E unavailable (loss-making or unindexed); evaluate on revenue & turnaround trajectory.",
        }
    obs = observed_growth if observed_growth is not None else 0.14
    edge = round(obs - implied, 4)
    if pe and pe > 85 and obs < 0.28:
        label = "Priced for Perfection"
    elif edge >= 0.05:
        label = "Mispriced Compounder"
    elif edge >= -0.05:
        label = "Fairly Priced Growth"
    elif edge >= -0.12:
        label = "Premium — Needs Execution"
    else:
        label = "Priced for Perfection"

    summary = (
        f"At {pe:.1f}x P/E, market prices in {implied*100:.1f}%/yr 5Y growth vs "
        f"{obs*100:.1f}%/yr observed growth ({'+' if edge >= 0 else ''}{edge*100:.1f}% edge)."
    )
    return {
        "status": "available",
        "pe": round(pe, 2),
        "implied_growth_5y": implied,
        "observed_growth": round(obs, 4),
        "growth_edge": edge,
        "label": label,
        "summary": summary,
    }


def scan_forensics(
    vals: dict,
    sector: str,
    is_etf: bool = False,
) -> dict:
    """Deterministic hygiene & permanent-capital-loss risk scanner."""
    if is_etf:
        return {
            "score": 95,
            "badge": "Clean",
            "ruin_risk": "low",
            "flags": [],
        }
    score = 100
    flags = []
    is_financial = any(w in (sector or "").lower() for w in ("bank", "nbfc", "lending", "finance"))

    roce = vals.get("roce")
    roe = vals.get("roe")
    margin = vals.get("margin")
    if (roce is not None and roce < 0) or (roe is not None and roe < -0.05):
        score -= 22
        flags.append(
            f"Negative return on capital (ROCE {(roce or 0)*100:.1f}%, ROE {(roe or 0)*100:.1f}%)"
        )
    if margin is not None and margin < 0 and not is_financial:
        score -= 18
        flags.append(f"Operating margin is negative ({margin*100:.1f}%)")

    cc = vals.get("cash_conversion")
    if cc is not None and not is_financial:
        if cc < 0.40:
            score -= 30
            flags.append(f"Poor cash conversion (CFO/PAT {cc:.2f}x) — profit not turning into cash")
        elif cc < 0.65:
            score -= 12
            flags.append(f"Modest cash conversion (CFO/PAT {cc:.2f}x) — monitor working capital")

    de = vals.get("debt_equity")
    if de is not None and not is_financial:
        if de > 1.8:
            score -= 25
            flags.append(f"High leverage (Debt/Equity {de:.2f}x)")
        elif de > 1.0:
            score -= 10
            flags.append(f"Moderate debt load (Debt/Equity {de:.2f}x)")

    p_delta = vals.get("promoter_delta_qoq")
    if p_delta is not None and p_delta < -0.025:
        score -= 15
        flags.append(f"Promoter holding declined {p_delta*100:.1f}% QoQ")

    pledge = vals.get("pledging")
    if pledge is not None and pledge > 0.15:
        score -= 25
        flags.append(f"Elevated promoter pledge ({pledge*100:.1f}%)")

    dist_high = vals.get("distance_high")
    eps_g = vals.get("eps_growth")
    if dist_high is not None and dist_high < -0.35:
        if eps_g is not None and eps_g < 0:
            score -= 28
            flags.append(
                f"Falling-knife warning: price down {abs(dist_high)*100:.0f}% from 52W high with contracting earnings ({eps_g*100:.0f}%)"
            )
        else:
            score -= 10
            flags.append(f"Deep pullback ({abs(dist_high)*100:.0f}% off 52W high) — verify thesis intact")

    pe = vals.get("pe")
    if pe is not None and pe > 90 and (eps_g is None or eps_g < 0.22):
        score -= 18
        flags.append(f"Extreme valuation multiple ({pe:.0f}x P/E) leaves high de-rating risk")

    adv = vals.get("average_traded_value")
    if adv is not None and 0 < adv < 2_500_000:
        score -= 15
        flags.append("Thin daily trading liquidity (< ₹25L/day)")

    score = max(10, min(100, score))
    if score >= 80:
        badge, ruin = "Clean", "low"
    elif score >= 58:
        badge, ruin = "Watch", "medium"
    else:
        badge, ruin = "Red Flag", "high"
    return {
        "score": score,
        "badge": badge,
        "ruin_risk": ruin,
        "flags": flags,
    }


def classify_lenses_and_baseline_cagr(
    canon: str,
    inst: dict,
    vals: dict,
    rdcf: dict,
    forensic: dict,
    rel_60d: float,
) -> dict:
    """Assign intuitive investor lenses, pre-score (0-100), and realistic baseline 3Y CAGR scenarios."""
    is_etf = inst.get("instrument_type") == "etf"
    sym = canon.split(":")[-1]
    lenses: list[str] = []
    reasons: list[str] = []

    if sym == "LIQUIDBEES" or "cash equivalent" in (inst.get("sector") or "").lower():
        return {
            "lenses": ["Cash Yield ETF"],
            "primary_lens": "Cash Yield ETF",
            "reasons": ["Low-volatility liquid yield vehicle (~6.5%/yr) for tactical dry powder"],
            "quant_score": 52.0,
            "bear_3y_cagr": 0.055,
            "base_3y_cagr": 0.066,
            "bull_3y_cagr": 0.072,
        }

    ret_60 = vals.get("return_60d") or 0.0
    ret_252 = vals.get("return_252d")
    above_60 = bool(vals.get("above_ma60"))
    roce = vals.get("roce")
    roe = vals.get("roe")
    rev_g = vals.get("revenue_growth")
    eps_g = vals.get("eps_growth")
    sales_3y = vals.get("sales_cagr_3y")
    prof_3y = vals.get("profit_cagr_3y")
    eps_acc = vals.get("eps_acceleration") or 0.0
    rev_acc = vals.get("revenue_acceleration") or 0.0

    if is_etf:
        lenses.append("Strategic ETF")
        if ret_60 > 0.05 and above_60:
            lenses.append("Momentum Leader")
            reasons.append(f"Up {ret_60*100:.1f}% over 60 sessions above trend")
        else:
            reasons.append(f"Diversified {inst.get('sector', 'ETF')} allocation vehicle")
        # Baseline 3Y CAGR for ETFs anchored on multi-month trend + historical asset-class drift
        drift = 0.135 if any(x in sym for x in ("MON100", "MID150", "JUNIOR", "NIFTY")) else 0.115
        mom_boost = max(-0.03, min(0.055, ret_60 * 0.22 + (ret_252 or 0.10) * 0.08))
        base = round(max(0.06, min(0.24, drift + mom_boost)), 4)
        score = round(min(92.0, max(35.0, 58.0 + ret_60 * 85.0 + (8.0 if above_60 else -5.0))), 1)
        return {
            "lenses": lenses,
            "primary_lens": lenses[0],
            "reasons": reasons,
            "quant_score": score,
            "bear_3y_cagr": round(base - 0.09, 4),
            "base_3y_cagr": base,
            "bull_3y_cagr": round(base + 0.10, 4),
        }

    # 1. Earnings Accelerator
    if (eps_g is not None and eps_g >= 0.20) or (rev_g is not None and rev_g >= 0.18) or eps_acc > 0.05:
        lenses.append("Earnings Accelerator")
        g_txt = f"PAT +{eps_g*100:.0f}% YoY" if eps_g is not None else f"Sales +{rev_g*100:.0f}% YoY"
        reasons.append(f"Strong earnings momentum ({g_txt})")

    # 2. Quality Compounder
    cap_eff = max(roce or 0.0, roe or 0.0)
    if cap_eff >= 0.18 and (vals.get("cash_conversion") is None or vals.get("cash_conversion", 1.0) >= 0.70):
        lenses.append("Quality Compounder")
        reasons.append(f"High capital efficiency ({cap_eff*100:.1f}% ROCE/ROE)")

    # 3. Momentum Leader
    if ret_60 >= 0.08 and above_60 and rel_60d >= 0.03:
        lenses.append("Momentum Leader")
        reasons.append(f"Outperforming market (+{ret_60*100:.1f}% in 60d, above 60-DMA)")

    # 4. Turnaround / Special Situation
    if vals.get("pat_turned_positive") or (rev_acc >= 0.08 and (vals.get("debt_change") or 0) <= 0):
        lenses.append("Turnaround & Catalyst")
        reasons.append("Profitability / operating-leverage inflection")

    # 5. Mispriced Growth (GARP)
    if rdcf.get("growth_edge") is not None and rdcf["growth_edge"] >= 0.04 and cap_eff >= 0.14:
        lenses.append("Mispriced Growth")
        reasons.append(f"Observed growth beats market-implied growth by +{rdcf['growth_edge']*100:.1f}%/yr")

    # 6. Operating Leverage & Institutional Accumulation Signals
    margin_delta = vals.get("margin_delta_yoy")
    if isinstance(margin_delta, (int, float)) and margin_delta >= 0.02:
        reasons.append(f"Operating leverage (+{margin_delta*10000:.0f} bps OPM YoY)")
    inst_delta = vals.get("inst_delta_qoq")
    ud_vol = vals.get("up_down_vol_ratio_20d")
    if (isinstance(inst_delta, (int, float)) and inst_delta >= 0.005) or (
        isinstance(ud_vol, (int, float)) and ud_vol >= 1.35
    ):
        reasons.append("Institutional accumulation signal")

    if not lenses:
        lenses.append("Core Watch")
        if ret_252 is not None:
            reasons.append(f"1Y price return {ret_252*100:.1f}%")
        else:
            reasons.append("Tracked equity")

    # Estimate realistic 3-Year Base CAGR grounded in growth, ROCE, valuation edge & forensic health
    # Guard against low-base insolvency/turnaround growth distortion when ROCE/margins are negative
    has_negative_economics = (roce is not None and roce < 0) or (
        vals.get("margin") is not None and vals.get("margin") < 0
    )
    growth_candidates = [
        g for g in (eps_g, rev_g, prof_3y, sales_3y) if isinstance(g, (int, float)) and math.isfinite(g)
    ]
    if has_negative_economics:
        core_growth = 0.08
    elif growth_candidates:
        # Shrink extreme single-quarter spikes toward sustainable 3Y compounding rates
        trimmed = [max(-0.15, min(0.42, g)) for g in growth_candidates]
        core_growth = float(np.median(trimmed)) * 0.65 + 0.12 * 0.35
    else:
        # Price-history fallback when fundamentals haven't synced yet
        ann_hist = (
            vals["cagr_3y_price"]
            if vals.get("cagr_3y_price") is not None
            else (ret_252 if ret_252 is not None else ret_60 * 2.2)
        )
        core_growth = max(-0.08, min(0.28, 0.13 + (ann_hist or 0.0) * 0.35))

    val_adj = max(-0.06, min(0.05, (rdcf.get("growth_edge") or 0.0) * 0.35))
    qual_adj = 0.025 if cap_eff >= 0.20 else (-0.02 if (0 < cap_eff < 0.10) else 0.0)
    mom_adj = max(-0.03, min(0.035, rel_60d * 0.18))
    forensic_pen = -0.08 if forensic["ruin_risk"] == "high" else (-0.025 if forensic["ruin_risk"] == "medium" else 0.0)

    base_cagr = round(max(-0.15, min(0.36, core_growth + val_adj + qual_adj + mom_adj + forensic_pen)), 4)
    vol = vals.get("volatility") or 0.28
    spread = max(0.09, min(0.20, vol * 0.42))

    # Composite 0-100 Quant Conviction Score (incorporates Technical Stage bonus/penalty)
    stage_bonus = 4.0 if vals.get("_stage") == "stage_2" else (-8.0 if vals.get("_stage") == "stage_4" else 0.0)
    raw_score = (
        45.0
        + base_cagr * 135.0
        + (forensic["score"] - 75) * 0.35
        + (6.0 if above_60 else -4.0)
        + stage_bonus
        + min(10.0, len([x for x in lenses if x != "Core Watch"]) * 3.5)
    )
    score = round(max(12.0, min(98.0, raw_score)), 1)

    return {
        "lenses": lenses,
        "primary_lens": lenses[0],
        "reasons": reasons[:3],
        "quant_score": score,
        "bear_3y_cagr": round(base_cagr - spread, 4),
        "base_3y_cagr": base_cagr,
        "bull_3y_cagr": round(base_cagr + spread * 0.95, 4),
    }


def _pillar_label(score: float) -> str:
    if score >= 78:
        return "Strong"
    if score >= 60:
        return "Solid"
    if score >= 45:
        return "Mixed"
    return "Weak"


def build_four_pillar_scorecard(vals: dict, rdcf: dict, forensic: dict, tech: dict) -> dict:
    """Build deterministic 4-Pillar Advisory Scorecard (0-100 each)."""
    # 1. Technical & Trend
    t_score = round(float(tech.get("technical_score") or 50.0), 1)

    # 2. Fundamentals & Growth
    f_pts = 50.0
    roce = vals.get("roce")
    roe = vals.get("roe")
    cap_eff = max(roce or 0.0, roe or 0.0)
    if cap_eff >= 0.22:
        f_pts += 18.0
    elif cap_eff >= 0.14:
        f_pts += 10.0
    elif roce is not None and roce < 0:
        f_pts -= 22.0
    eg = vals.get("eps_growth")
    rg = vals.get("revenue_growth")
    g_use = eg if isinstance(eg, (int, float)) else rg
    if isinstance(g_use, (int, float)):
        if g_use >= 0.25:
            f_pts += 16.0
        elif g_use >= 0.12:
            f_pts += 9.0
        elif g_use < 0:
            f_pts -= 16.0
    md = vals.get("margin_delta_yoy")
    if isinstance(md, (int, float)):
        if md >= 0.02:
            f_pts += 8.0
        elif md <= -0.02:
            f_pts -= 8.0
    cc = vals.get("cash_conversion")
    if isinstance(cc, (int, float)):
        if cc >= 0.85:
            f_pts += 6.0
        elif cc < 0.45:
            f_pts -= 12.0
    de = vals.get("debt_equity")
    if isinstance(de, (int, float)):
        if de <= 0.35:
            f_pts += 4.0
        elif de > 1.5:
            f_pts -= 10.0
    f_score = round(max(5.0, min(100.0, f_pts)), 1)

    # 3. Valuation
    roce = vals.get("roce")
    margin = vals.get("margin")
    has_negative_economics = (roce is not None and roce < 0) or (margin is not None and margin < 0)
    lbl = rdcf.get("label") or ""
    if lbl == "Index / Commodity ETF":
        v_score = 70.0
    elif lbl == "Mispriced Compounder":
        v_score = 88.0
    elif lbl == "Fairly Priced Growth":
        v_score = 70.0
    elif lbl == "Premium — Needs Execution":
        v_score = 48.0
    elif lbl == "Priced for Perfection":
        v_score = 26.0
    else:
        v_score = 52.0
    peg = vals.get("peg")
    if isinstance(peg, (int, float)) and peg > 0:
        if peg <= 1.2:
            v_score = min(100.0, v_score + 8.0)
        elif peg >= 3.5:
            v_score = max(10.0, v_score - 10.0)
    rdcf_display_label = rdcf.get("label")
    if has_negative_economics and lbl != "Index / Commodity ETF":
        v_score = min(v_score, 28.0)
        rdcf_display_label = "Negative Economics — P/E Unreliable"
    v_score = round(v_score, 1)

    # 4. Smart Money & Hygiene
    sm_pts = float(forensic.get("score") or 65.0) * 0.72
    inst_d = vals.get("inst_delta_qoq")
    if isinstance(inst_d, (int, float)):
        if inst_d >= 0.01:
            sm_pts += 14.0
        elif inst_d >= 0.002:
            sm_pts += 8.0
        elif inst_d <= -0.01:
            sm_pts -= 10.0
    ud = tech.get("up_down_vol_ratio_20d")
    if isinstance(ud, (int, float)):
        if ud >= 1.3:
            sm_pts += 12.0
        elif ud >= 1.0:
            sm_pts += 6.0
        elif ud < 0.75:
            sm_pts -= 8.0
    p_d = vals.get("promoter_delta_qoq")
    if isinstance(p_d, (int, float)):
        if p_d > 0.001:
            sm_pts += 5.0
        elif p_d < -0.02:
            sm_pts -= 10.0
    sm_score = round(max(5.0, min(100.0, sm_pts)), 1)

    return {
        "technical": {
            "score": t_score,
            "label": _pillar_label(t_score),
            "stage": tech.get("stage_label"),
            "rsi14": tech.get("rsi14"),
            "macd_state": tech.get("macd_state"),
            "entry_timing": tech.get("entry_timing"),
            "up_down_vol_ratio": tech.get("up_down_vol_ratio_20d"),
            "support": tech.get("support_level"),
            "trailing_stop_atr": tech.get("trailing_stop_atr"),
        },
        "fundamental": {
            "score": f_score,
            "label": _pillar_label(f_score),
            "roce": vals.get("roce"),
            "eps_growth": vals.get("eps_growth"),
            "revenue_growth": vals.get("revenue_growth"),
            "margin": vals.get("margin"),
            "margin_delta_yoy": vals.get("margin_delta_yoy"),
            "cash_conversion": vals.get("cash_conversion"),
            "debt_equity": vals.get("debt_equity"),
        },
        "valuation": {
            "score": v_score,
            "label": _pillar_label(v_score),
            "pe": rdcf.get("pe"),
            "peg": vals.get("peg"),
            "pb": vals.get("pb"),
            "rdcf_label": rdcf_display_label,
            "growth_edge": rdcf.get("growth_edge"),
        },
        "smart_money": {
            "score": sm_score,
            "label": _pillar_label(sm_score),
            "forensic_badge": forensic.get("badge"),
            "forensic_score": forensic.get("score"),
            "inst_ownership": vals.get("institutional_ownership"),
            "inst_delta_qoq": vals.get("inst_delta_qoq"),
            "promoter_ownership": vals.get("promoter_ownership"),
            "promoter_delta_qoq": vals.get("promoter_delta_qoq"),
        },
    }


def build_profile(canon: str, inst: dict, vals: dict, rel_60: float, bars=None) -> dict:
    """Valuation, forensic, technical, 4-pillar and lens profile from prices + fundamentals."""
    is_etf = inst.get("instrument_type") == "etf"
    tech = compute_technical_profile(bars) if bars is not None else {
        "stage": "unknown",
        "stage_label": "Pending History",
        "entry_timing": "Pending History",
        "technical_score": float(vals.get("technical_score") or 50.0),
        "sma20": vals.get("sma20"),
        "sma50": vals.get("sma50"),
        "sma200": vals.get("sma200"),
        "above_ma50": vals.get("above_ma50"),
        "above_ma200": vals.get("above_ma200"),
        "dist_from_ma50_pct": vals.get("dist_from_ma50_pct"),
        "rsi14": vals.get("rsi14"),
        "rsi_zone": "Neutral",
        "macd_hist": vals.get("macd_hist"),
        "macd_state": "Neutral",
        "up_down_vol_ratio_20d": vals.get("up_down_vol_ratio_20d"),
        "volume_signal": "Unavailable",
        "bb_width_pct": vals.get("bb_width_pct"),
        "volatility_squeeze": False,
        "support_level": None,
        "resistance_level": None,
        "trailing_stop_atr": None,
    }
    vals_aug = {**vals, "_stage": tech.get("stage")}
    obs_parts = [
        vals[k]
        for k in ("eps_growth", "profit_cagr_3y", "revenue_growth", "sales_cagr_3y")
        if isinstance(vals.get(k), (int, float))
    ]
    obs_g = float(np.median(obs_parts)) if obs_parts else None
    rdcf = evaluate_reverse_dcf(vals.get("pe"), obs_g, is_etf=is_etf)
    forensic = scan_forensics(vals, inst.get("sector", ""), is_etf=is_etf)
    profile = classify_lenses_and_baseline_cagr(canon, inst, vals_aug, rdcf, forensic, rel_60)
    pillars = build_four_pillar_scorecard(vals, rdcf, forensic, tech)
    return {"reverse_dcf": rdcf, "forensic": forensic, "technicals": tech, "pillars": pillars, **profile}


def scan_universe(session, cutoff: str | None = None) -> list[dict]:
    """Scan all active instruments and return rich investor profiles sorted by conviction."""
    cutoff = stamp(cutoff)
    instruments = {r["key"]: r for r in records(session, "instrument", cutoff=cutoff)}
    raw_items = []
    for key, inst_rec in instruments.items():
        inst = inst_rec["data"]
        if inst.get("status", "active") != "active":
            continue
        bars = adjusted_history(session, key, cutoff)
        if not bars:
            continue
        p_feat = price_features(bars) if len(bars) >= 2 else {
            "price": float(bars[-1]["data"]["close"]),
            "observations": 1,
        }
        if len(bars) >= 750 and bars[-750]["data"]["close"] > 0:
            p_feat["cagr_3y_price"] = float((bars[-1]["data"]["close"] / bars[-750]["data"]["close"]) ** (1 / 3) - 1)
        elif len(bars) >= 252 and bars[0]["data"]["close"] > 0:
            yrs = max(1.0, len(bars) / 252.0)
            p_feat["cagr_3y_price"] = float((bars[-1]["data"]["close"] / bars[0]["data"]["close"]) ** (1 / yrs) - 1)

        f_rows = records(session, "fundamental", key, cutoff=cutoff)
        f_feat = fund_features(f_rows)
        vals = {**f_feat, **p_feat}
        if inst.get("market_cap") and not vals.get("market_cap"):
            vals["market_cap"] = float(inst["market_cap"])

        last_ts = bars[-1]["event_time"]
        closes = [float(b["data"]["close"]) for b in bars]
        age_hours = (
            datetime.fromisoformat(cutoff) - datetime.fromisoformat(last_ts)
        ).total_seconds() / 3600.0
        ev_rows = records(session, "evidence", key, cutoff=cutoff)

        raw_items.append(
            {
                "symbol": key,
                "trading_symbol": inst.get("symbol", key.split(":")[-1]),
                "company_name": inst.get("company_name", key),
                "sector": inst.get("sector", "Diversified"),
                "segment": inst.get("segment", "mid"),
                "instrument_type": inst.get("instrument_type", "equity"),
                "equity_tax_qualified": bool(
                    inst.get("equity_tax_qualified", inst.get("instrument_type") == "equity")
                ),
                "price": float(vals["price"]),
                "data_timestamp": last_ts,
                "stale": age_hours > 144,
                "features": vals,
                "evidence_count": len(ev_rows),
                "latest_fundamental_time": f_rows[-1]["event_time"] if f_rows else None,
                "latest_evidence_hash": ev_rows[-1]["content_hash"] if ev_rows else "",
                "vol_stats": compute_vol_stats(closes),
                "_bars": bars,
            }
        )

    ret60_list = [
        item["features"]["return_60d"]
        for item in raw_items
        if item["features"].get("return_60d") is not None
    ]
    med_60 = float(np.median(ret60_list)) if ret60_list else 0.0

    enriched = []
    for item in raw_items:
        vals = item["features"]
        is_etf = item["instrument_type"] == "etf"
        rel_60 = (vals.get("return_60d") or 0.0) - med_60
        vals["relative_strength_60d"] = round(rel_60, 4)

        obs_g_parts = [
            vals[k]
            for k in ("eps_growth", "profit_cagr_3y", "revenue_growth", "sales_cagr_3y")
            if isinstance(vals.get(k), (int, float))
        ]
        obs_g = float(np.median(obs_g_parts)) if obs_g_parts else None

        item_bars = item.pop("_bars", None)
        built = build_profile(item["symbol"], item, vals, rel_60, bars=item_bars)
        rdcf, forensic, tech, pillars = (
            built["reverse_dcf"],
            built["forensic"],
            built["technicals"],
            built["pillars"],
        )
        profile = {
            k: v
            for k, v in built.items()
            if k not in ("reverse_dcf", "forensic", "technicals", "pillars")
        }
        profile["outlook"] = build_outlook(item["vol_stats"], profile["base_3y_cagr"], is_etf)

        # Attach cached living thesis if available
        stored_thesis = latest(session, "living_thesis", item["symbol"], cutoff=cutoff)
        thesis_data = stored_thesis["data"] if stored_thesis else None

        enriched.append(
            {
                **item,
                "reverse_dcf": rdcf,
                "forensic": forensic,
                "technicals": tech,
                "pillars": pillars,
                **profile,
                "living_thesis": thesis_data,
            }
        )

    enriched.sort(key=lambda x: x["quant_score"], reverse=True)
    return enriched
