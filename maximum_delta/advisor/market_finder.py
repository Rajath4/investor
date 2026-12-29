"""Market Finder: scans the whole Nifty 500 (+ ETFs + watchlist) for the best ideas over
3 months, 6 months and 1 year, then builds a swap report against what you hold.

Two stages keep it fast and free:
1. Price scan of every stock (cached Yahoo daily history) -> cheap momentum/trend/risk ranks.
2. Fundamentals + valuation + forensic checks (Screener, cached) only for the shortlist.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import csv
import io
import logging
import math
from types import SimpleNamespace
from uuid import uuid4

import httpx
import numpy as np

from ..db import append, latest, records, stamp
from ..fees import trade_charges
from ..lots import simulate_sale_tax
from ..market import features as price_features
from .market_data import (
    USER_AGENT,
    _disk_get,
    _disk_put,
    classify_catalyst_tags,
    fetch_company_news_rss,
    fetch_india_macro_catalysts,
    fetch_screener_fundamentals,
    fetch_yahoo_chart,
)
from .outlook import build_outlook, compute_vol_stats, outlook_row, probability_beats
from .quant_brain import build_profile
from .settings_store import AdvisorSettings
from .switch_engine import (
    _exit_tax_rate_for_incumbent,
    _exit_tax_rate_for_new,
    inspect_lot_ltcg_cliff,
)
from .universe_seed import DEFAULT_UNIVERSE

logger = logging.getLogger("maximum_delta.advisor.market_finder")

NIFTY500_URL = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
HORIZON_KEYS = ("3M", "6M", "1Y", "3Y")
HORIZON_STRATEGY: dict[str, dict] = {
    "3M": {
        "name": "Short-Term Momentum & Trend",
        "summary": "Focuses on 3-month trend strength, risk-adjusted momentum, and near-high breakouts. New positions held 3 months are taxed at STCG.",
        "exit_tax": "STCG",
        "weights": {"pre": 0.35, "sharpe": 0.30, "base": 0.25, "quant": 0.10},
    },
    "6M": {
        "name": "Swing Momentum & Earnings Acceleration",
        "summary": "Balances 6-month trend momentum with earnings growth and forensic hygiene. New positions held 6 months are taxed at STCG.",
        "exit_tax": "STCG",
        "weights": {"base": 0.30, "sharpe": 0.25, "pre": 0.25, "quant": 0.20},
    },
    "1Y": {
        "name": "1-Year GARP (Growth & Valuation)",
        "summary": "Targets strong 1-year earnings growth, reasonable valuation, and steady trend for 12+ month LTCG efficiency.",
        "exit_tax": "LTCG",
        "weights": {"base": 0.35, "quant": 0.25, "sharpe": 0.25, "pre": 0.15},
    },
    "3Y": {
        "name": "3-Year High-ROCE Compounders",
        "summary": "Prioritizes durable ROCE, Reverse-DCF mispricing, and clean cash flows for multi-year LTCG compounding.",
        "exit_tax": "LTCG",
        "weights": {"quant": 0.40, "base": 0.35, "sharpe": 0.15, "pre": 0.10},
    },
}
PICKS_PER_HORIZON = 8
MAX_PER_SECTOR = 3
SHORTLIST_PER_HORIZON = 22
MIN_TRADED_VALUE_STOCK = 2.5e7  # ~Rs 2.5 Cr / day
MIN_TRADED_VALUE_ETF = 1.0e7


# --------------------------------------------------------------------------- universe
def load_nifty500(ttl_seconds: int = 86400 * 3) -> list[dict]:
    cached = _disk_get("universe", "nifty500", ttl_seconds)
    if isinstance(cached, dict) and cached.get("rows"):
        return cached["rows"]
    try:
        with httpx.Client(timeout=15, follow_redirects=True) as client:
            resp = client.get(NIFTY500_URL, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
        rows = []
        for r in csv.DictReader(io.StringIO(resp.text)):
            sym = (r.get("Symbol") or "").strip().upper()
            if not sym or (r.get("Series") or "EQ").strip() not in ("EQ", "BE"):
                continue
            rows.append(
                {
                    "symbol": f"NSE:{sym}",
                    "trading_symbol": sym,
                    "company_name": (r.get("Company Name") or sym).strip(),
                    "sector": (r.get("Industry") or "Diversified").strip(),
                    "instrument_type": "equity",
                    "equity_tax_qualified": True,
                }
            )
        if rows:
            _disk_put("universe", "nifty500", {"rows": rows})
            return rows
    except Exception as exc:
        logger.warning("nifty500_download_failed err=%s", type(exc).__name__)
    return []


def build_scan_universe(extra_symbols: list[str], universe_loader=load_nifty500) -> list[dict]:
    by_sym: dict[str, dict] = {}
    for row in universe_loader() or []:
        by_sym[row["symbol"]] = row
    for item in DEFAULT_UNIVERSE:
        sym = f"NSE:{item['symbol']}"
        by_sym.setdefault(
            sym,
            {
                "symbol": sym,
                "trading_symbol": item["symbol"],
                "company_name": item["name"],
                "sector": item["sector"],
                "instrument_type": item["type"],
                "equity_tax_qualified": item.get("equity_tax", item["type"] == "equity"),
            },
        )
        if item["type"] == "etf":
            by_sym[sym]["instrument_type"] = "etf"
            by_sym[sym]["equity_tax_qualified"] = item.get("equity_tax", False)
    for sym in extra_symbols or []:
        canon = sym if ":" in sym else f"NSE:{sym}"
        by_sym.setdefault(
            canon,
            {
                "symbol": canon,
                "trading_symbol": canon.split(":")[-1],
                "company_name": canon.split(":")[-1],
                "sector": "Diversified",
                "instrument_type": "equity",
                "equity_tax_qualified": True,
            },
        )
    return list(by_sym.values())


# --------------------------------------------------------------------------- helpers
def _pr(values: dict[str, float]) -> dict[str, float]:
    """Percentile rank 0..1 of each key's value."""
    items = sorted(values.items(), key=lambda kv: kv[1])
    n = len(items)
    return {k: (i / (n - 1) if n > 1 else 0.5) for i, (k, _) in enumerate(items)}


def _num(v, default=0.0):
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else default


def _snapshot_with_reason(item: dict, fetch_chart) -> tuple[dict | None, str | None]:
    try:
        chart = fetch_chart(item["symbol"])
        bars = (chart or {}).get("bars") or []
        if not bars:
            return None, "no_data"
        if len(bars) < 120:
            return None, "insufficient_history"
        last = datetime.strptime(bars[-1]["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - last).days > 10:
            return None, "stale_quote"
        feats = price_features([{"data": b} for b in bars])
        closes = [b["close"] for b in bars]
        feats["above_ma200"] = bool(len(closes) >= 200 and closes[-1] > float(np.mean(closes[-200:])))
        if len(bars) >= 750 and closes[-750] > 0:
            feats["cagr_3y_price"] = (closes[-1] / closes[-750]) ** (1 / 3) - 1
        elif len(bars) >= 252 and closes[0] > 0:
            feats["cagr_3y_price"] = (closes[-1] / closes[0]) ** (252 / len(bars)) - 1
        is_etf = item["instrument_type"] == "etf"
        floor = MIN_TRADED_VALUE_ETF if is_etf else MIN_TRADED_VALUE_STOCK
        if _num(feats.get("average_traded_value")) < floor:
            return None, "illiquid"
        return {"item": item, "feats": feats, "closes": closes, "bars": bars, "name": chart.get("long_name")}, None
    except Exception as exc:
        logger.debug("snapshot_failed sym=%s err=%s", item.get("symbol"), type(exc).__name__)
        return None, "error"


def _snapshot(item: dict, fetch_chart) -> dict | None:
    snap, _ = _snapshot_with_reason(item, fetch_chart)
    return snap


def _pre_scores(snaps: dict[str, dict]) -> dict[str, dict[str, float]]:
    def g(sym, key):
        return _num(snaps[sym]["feats"].get(key))

    keys = list(snaps)
    r60 = _pr({k: g(k, "return_60d") for k in keys})
    r120 = _pr({k: g(k, "return_120d") for k in keys})
    r252 = _pr({k: g(k, "return_252d") for k in keys})
    sharpe60 = _pr({k: g(k, "return_60d") / max(0.12, _num(snaps[k]["feats"].get("volatility"), 0.3)) for k in keys})
    sharpe120 = _pr({k: g(k, "return_120d") / max(0.12, _num(snaps[k]["feats"].get("volatility"), 0.3)) for k in keys})
    near_high = _pr({k: g(k, "distance_high") for k in keys})
    calm = _pr({k: -_num(snaps[k]["feats"].get("volatility"), 0.3) for k in keys})
    cagr3 = _pr({k: g(k, "cagr_3y_price") for k in keys})

    out: dict[str, dict[str, float]] = {}
    for k in keys:
        f = snaps[k]["feats"]
        s3 = 0.40 * r60[k] + 0.25 * r120[k] + 0.20 * sharpe60[k] + 0.15 * near_high[k]
        if not f.get("above_ma60"):
            s3 *= 0.6
        if _num(f.get("return_20d")) > 0.30 or _num(f.get("rsi14"), 50.0) > 80.0 or _num(f.get("dist_from_ma50_pct")) > 0.28:
            s3 *= 0.72  # over-extended, mean-reversion risk
        if f.get("above_ma50") and f.get("above_ma200"):
            s3 *= 1.06
        if _num(f.get("up_down_vol_ratio_20d"), 1.0) > 1.25:
            s3 *= 1.05
        s6 = 0.35 * r120[k] + 0.25 * r252[k] + 0.20 * r60[k] + 0.20 * sharpe120[k]
        if f.get("above_ma50") and f.get("above_ma200"):
            s6 *= 1.05
        if _num(f.get("up_down_vol_ratio_20d"), 1.0) > 1.25:
            s6 *= 1.04
        s1 = 0.40 * r252[k] + 0.30 * r120[k] + 0.30 * calm[k]
        if not f.get("above_ma200"):
            s1 *= 0.8
        s3y = 0.45 * cagr3[k] + 0.30 * r252[k] + 0.25 * calm[k]
        if not f.get("above_ma200"):
            s3y *= 0.85
        out[k] = {"3M": s3, "6M": s6, "1Y": s1, "3Y": s3y}
    return out


def _why_now(prof: dict, vals: dict, hkey: str = "1Y") -> str:
    bits = []
    if hkey == "3M":
        r60 = vals.get("return_60d")
        if r60 is not None:
            trend = "above" if vals.get("above_ma60") else "below"
            bits.append(f"{r60*100:+.0f}% in 3M, {trend} 60-day trend")
        dh = vals.get("distance_high")
        if dh is not None:
            bits.append(f"{abs(dh)*100:.0f}% from 52W high" if dh < -0.01 else "at 52W high")
    elif hkey == "6M":
        r120 = vals.get("return_120d")
        if r120 is not None:
            bits.append(f"{r120*100:+.0f}% in 6M")
        g = vals.get("eps_growth") if vals.get("eps_growth") is not None else vals.get("revenue_growth")
        if g is not None:
            bits.append(f"growth {g*100:+.0f}% YoY")
        if vals.get("roce") is not None and vals["roce"] > 0:
            bits.append(f"ROCE {vals['roce']*100:.0f}%")
    elif hkey == "3Y":
        c3 = vals.get("cagr_3y_price")
        if c3 is not None:
            bits.append(f"{c3*100:+.0f}%/yr 3Y trend")
        if vals.get("roce") is not None and vals["roce"] > 0:
            bits.append(f"ROCE {vals['roce']*100:.0f}%")
        g = vals.get("eps_growth") if vals.get("eps_growth") is not None else vals.get("revenue_growth")
        if g is not None:
            bits.append(f"growth {g*100:+.0f}% YoY")
        label = (prof.get("reverse_dcf") or {}).get("label")
        if label and label not in ("Valuation Data Pending", "Index / Commodity ETF"):
            bits.append(label.lower())
    else:
        r252 = vals.get("return_252d")
        if r252 is not None:
            bits.append(f"{r252*100:+.0f}% in 1Y")
        g = vals.get("eps_growth") if vals.get("eps_growth") is not None else vals.get("revenue_growth")
        if g is not None:
            bits.append(f"growth {g*100:+.0f}% YoY")
        if vals.get("roce") is not None and vals["roce"] > 0:
            bits.append(f"ROCE {vals['roce']*100:.0f}%")
        label = (prof.get("reverse_dcf") or {}).get("label")
        if label and label not in ("Valuation Data Pending", "Index / Commodity ETF"):
            bits.append(label.lower())
    if not bits:
        bits = prof.get("reasons", [])[:2]
    return "; ".join(bits).capitalize() + "."


def _pick_payload(
    sym: str,
    snap: dict,
    prof: dict,
    vals: dict,
    outlook: dict,
    fund_ok: bool,
    score: float,
    hkey: str,
    score_breakdown: dict | None = None,
) -> dict:
    row = outlook_row(outlook, hkey)
    item = snap["item"]
    return {
        "symbol": sym,
        "trading_symbol": item["trading_symbol"],
        "company_name": snap.get("name") or item["company_name"],
        "sector": item["sector"],
        "instrument_type": item["instrument_type"],
        "equity_tax_qualified": item.get("equity_tax_qualified", True),
        "price": round(vals["price"], 2),
        "primary_lens": prof["primary_lens"],
        "lenses": prof["lenses"],
        "why_now": _why_now(prof, vals, hkey),
        "score": round(score, 1),
        "score_breakdown": score_breakdown,
        "horizon": hkey,
        "horizon_bear": row["bear"],
        "horizon_base": row["base"],
        "horizon_bull": row["bull"],
        "prob_gain": row["prob_gain"],
        "outlook": outlook,
        "forensic": {k: prof["forensic"][k] for k in ("badge", "score", "ruin_risk", "flags")},
        "reverse_dcf": {
            k: prof["reverse_dcf"].get(k)
            for k in ("label", "pe", "implied_growth_5y", "observed_growth", "summary")
        },
        "base_3y_cagr": prof["base_3y_cagr"],
        "quant_score": prof["quant_score"],
        "avg_traded_value": round(_num(vals.get("average_traded_value")), 0),
        "fundamentals_available": fund_ok,
        "return_60d": vals.get("return_60d"),
        "roce": vals.get("roce"),
        "growth_yoy": vals.get("eps_growth") if vals.get("eps_growth") is not None else vals.get("revenue_growth"),
        "pe": prof["reverse_dcf"].get("pe"),
        "peg": vals.get("peg"),
        "margin_delta_yoy": vals.get("margin_delta_yoy"),
        "inst_delta_qoq": vals.get("inst_delta_qoq"),
        "max_drawdown": vals.get("max_drawdown"),
        "from_52w_high": vals.get("distance_high"),
        "cagr_3y_price": vals.get("cagr_3y_price"),
        "technicals": {
            k: prof.get("technicals", {}).get(k)
            for k in (
                "stage",
                "stage_label",
                "entry_timing",
                "technical_score",
                "rsi14",
                "rsi_zone",
                "macd_state",
                "up_down_vol_ratio_20d",
                "volume_signal",
                "dist_from_ma50_pct",
                "support_level",
                "resistance_level",
                "trailing_stop_atr",
                "volatility_squeeze",
            )
        },
        "pillars": {
            pk: {
                "score": (prof.get("pillars") or {}).get(pk, {}).get("score"),
                "label": (prof.get("pillars") or {}).get(pk, {}).get("label"),
            }
            for pk in ("technical", "fundamental", "valuation", "smart_money")
        },
    }


def _compute_market_pulse(snaps: dict[str, dict]) -> dict:
    equities = [sn for sn in snaps.values() if sn["item"]["instrument_type"] != "etf"]
    if not equities:
        equities = list(snaps.values())
    above_200 = sum(1 for sn in equities if sn["feats"].get("above_ma200"))
    breadth = (above_200 / len(equities)) if equities else 0.0
    if breadth >= 0.60:
        regime = "Bullish"
    elif breadth >= 0.40:
        regime = "Mixed"
    else:
        regime = "Weak"
    r60_all = [_num(sn["feats"].get("return_60d")) for sn in equities if isinstance(sn["feats"].get("return_60d"), (int, float))]
    med_3m = float(np.median(r60_all)) if r60_all else 0.0

    by_sector: dict[str, list[float]] = {}
    for sn in equities:
        r = sn["feats"].get("return_60d")
        sec = sn["item"].get("sector") or "Diversified"
        if isinstance(r, (int, float)) and math.isfinite(r):
            by_sector.setdefault(sec, []).append(float(r))
    sector_stats = [
        {"sector": sec, "median_3m_return": round(float(np.median(vals)), 4), "count": len(vals)}
        for sec, vals in by_sector.items()
        if len(vals) >= 3
    ]
    sector_stats.sort(key=lambda x: x["median_3m_return"], reverse=True)
    return {
        "breadth_above_ma200_pct": round(breadth, 4),
        "regime": regime,
        "median_3m_return": round(med_3m, 4),
        "leading_sectors": sector_stats[:3],
        "lagging_sectors": sector_stats[-3:][::-1] if len(sector_stats) >= 3 else [],
    }


def _enrich_picks_with_news(picks: dict, focus: str, fetch_news_fn) -> dict:
    """Fetch company-specific order, policy, trade & earnings news in parallel for the active timeframe."""
    focus_list = (picks or {}).get(focus) or []
    targets = {p["symbol"]: p.get("company_name") or p["trading_symbol"] for p in focus_list}
    if not targets or fetch_news_fn is None:
        return picks
    news_by_sym: dict[str, list[dict]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(fetch_news_fn, sym, name): sym for sym, name in targets.items()}
        for fut in as_completed(futs):
            sym = futs[fut]
            try:
                news_by_sym[sym] = fut.result() or []
            except Exception:
                news_by_sym[sym] = []

    out: dict[str, list[dict]] = {}
    for hkey, lst in (picks or {}).items():
        new_lst = []
        for p in lst:
            sym = p["symbol"]
            if sym in news_by_sym:
                items = news_by_sym[sym]
                new_lst.append(
                    {
                        **p,
                        "recent_news": items[:3],
                        "catalyst_tags": classify_catalyst_tags(items),
                    }
                )
            else:
                new_lst.append(p)
        out[hkey] = new_lst
    return out


def _attach_ai_vetting(picks: dict, memo: dict | None) -> dict:
    """Merge AI Stock Picker verdicts (`Top Buy` / `Strong Buy` / `Watch` / `Avoid Trap`) into picks."""
    if not memo:
        return picks
    vetted = {
        str(v.get("trading_symbol") or "").upper(): v
        for v in (memo.get("vetted_picks") or [])
        if v.get("trading_symbol")
    }
    focus = memo.get("focus_horizon")
    out: dict[str, list[dict]] = {}
    for hkey, lst in (picks or {}).items():
        new_lst = []
        for p in lst:
            clean = dict(p)
            if focus is None or hkey == focus:
                clean.pop("ai_verdict", None)
                clean.pop("ai_conviction", None)
                clean.pop("ai_thesis", None)
                clean.pop("key_risk", None)
                clean.pop("news_catalyst", None)
            v = vetted.get(str(p.get("trading_symbol") or "").upper())
            if v and (focus is None or hkey == focus):
                clean["ai_verdict"] = v.get("ai_verdict")
                clean["ai_conviction"] = v.get("ai_conviction")
                clean["ai_thesis"] = v.get("ai_thesis")
                clean["key_risk"] = v.get("key_risk")
                if v.get("news_catalyst"):
                    clean["news_catalyst"] = v.get("news_catalyst")
            new_lst.append(clean)
        out[hkey] = new_lst
    return out


# --------------------------------------------------------------------------- the scan
def run_market_scan(
    session,
    cfg: AdvisorSettings,
    held_symbols: list[str],
    progress_cb=None,
    *,
    focus_horizon: str | None = None,
    universe_loader=load_nifty500,
    fetch_chart=None,
    fetch_fund=fetch_screener_fundamentals,
    fetch_news=fetch_company_news_rss,
    fetch_macro=fetch_india_macro_catalysts,
    memo_fn=None,
) -> dict:
    focus = focus_horizon or cfg.investment_horizon
    fetch_chart = fetch_chart or (lambda c: fetch_yahoo_chart(c, "3y", allow_fallback=False))

    def tick(pct, msg):
        if progress_cb:
            progress_cb(pct, msg)

    tick(8, "Loading the Nifty 500 list and ETF universe...")
    universe = build_scan_universe(list(cfg.watchlist) + list(held_symbols), universe_loader)
    if not cfg.allow_etfs_and_cash:
        universe = [u for u in universe if u["instrument_type"] != "etf"]
    total = len(universe)

    tick(12, f"Reading price history for {total} stocks & ETFs...")
    snaps: dict[str, dict] = {}
    rejected_counts: dict[str, int] = {
        "no_data": 0,
        "insufficient_history": 0,
        "stale_quote": 0,
        "illiquid": 0,
        "error": 0,
    }
    done = 0
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(_snapshot_with_reason, u, fetch_chart): u for u in universe}
        for fut in as_completed(futures):
            done += 1
            snap, reason = fut.result()
            if snap:
                snaps[futures[fut]["symbol"]] = snap
            elif reason:
                rejected_counts[reason] = rejected_counts.get(reason, 0) + 1
            if done % 25 == 0 or done == total:
                tick(12 + int(38 * done / total), f"Scanned prices {done}/{total} ({len(snaps)} liquid & usable)")
    if len(snaps) < 3:
        raise ValueError(
            "Could not read market prices (network offline or data source busy). Try again in a minute."
        )

    pre = _pre_scores(snaps)
    shortlist: set[str] = set()
    for hkey in HORIZON_KEYS:
        ranked = sorted(snaps, key=lambda s: pre[s][hkey], reverse=True)
        # Deeper fundamental shortlist for the active timeframe
        limit = 34 if hkey == focus else 16
        shortlist.update(ranked[:limit])
    shortlist.update(s for s, sn in snaps.items() if sn["item"]["instrument_type"] == "etf")
    shortlist.update(s for s in held_symbols if s in snaps)

    tick(52, f"Checking business quality & valuation for {len(shortlist)} finalists...")
    fund_by_sym: dict[str, dict | None] = {}
    need = [s for s in shortlist if snaps[s]["item"]["instrument_type"] != "etf"]
    done = 0
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(fetch_fund, s): s for s in need}
        for fut in as_completed(futures):
            done += 1
            try:
                fund_by_sym[futures[fut]] = fut.result()
            except Exception:
                fund_by_sym[futures[fut]] = None
            tick(52 + int(30 * done / max(1, len(need))), f"Fundamentals {done}/{len(need)}")

    tick(84, "Ranking ideas by expected return and risk...")
    med60 = float(np.median([_num(sn["feats"].get("return_60d")) for sn in snaps.values()]))
    cands: dict[str, dict] = {}
    for sym in shortlist:
        snap = snaps[sym]
        item = snap["item"]
        is_etf = item["instrument_type"] == "etf"
        fund = fund_by_sym.get(sym)
        ratios = (fund or {}).get("ratios") or {}
        vals = {**snap["feats"], **{k: v for k, v in ratios.items() if isinstance(v, (int, float))}}
        vals["price"] = float(snap["feats"].get("price") or snap["closes"][-1])
        prof = build_profile(sym, item, vals, _num(vals.get("return_60d")) - med60, bars=snap.get("bars"))
        outlook = build_outlook(compute_vol_stats(snap["closes"]), prof["base_3y_cagr"], is_etf)
        cands[sym] = {
            "snap": snap,
            "vals": vals,
            "prof": prof,
            "outlook": outlook,
            "fund_ok": bool(ratios) or is_etf,
        }

    picks: dict[str, list[dict]] = {}
    funnel_by_horizon: dict[str, dict] = {}
    for hkey in HORIZON_KEYS:
        eligible = {}
        excluded_forensic: list[dict] = []
        excluded_negative_base = 0
        for sym, c in cands.items():
            row = outlook_row(c["outlook"], hkey)
            if c["prof"]["forensic"]["ruin_risk"] == "high":
                if len(excluded_forensic) < 10:
                    excluded_forensic.append(
                        {
                            "symbol": sym,
                            "trading_symbol": c["snap"]["item"]["trading_symbol"],
                            "flags": (c["prof"]["forensic"].get("flags") or [])[:2],
                        }
                    )
                continue
            if row["base"] <= 0:
                excluded_negative_base += 1
                continue
            eligible[sym] = row
        strat = HORIZON_STRATEGY[hkey]
        w = strat["weights"]
        if not eligible:
            picks[hkey] = []
            funnel_by_horizon[hkey] = {
                "strategy_name": strat["name"],
                "weights": w,
                "eligible_count": 0,
                "excluded_forensic": excluded_forensic,
                "excluded_negative_base": excluded_negative_base,
                "sector_capped": [],
                "selected_count": 0,
            }
            continue
        base_rank = _pr({s: r["base"] for s, r in eligible.items()})
        sharpe_rank = _pr({s: r["base"] / max(1e-6, r["log_sd"]) for s, r in eligible.items()})
        quant_rank = _pr({s: cands[s]["prof"]["quant_score"] for s in eligible})
        pre_rank = _pr({s: pre[s][hkey] for s in eligible})
        scored = []
        breakdown_by_sym: dict[str, dict] = {}
        for s in eligible:
            raw_score = 100 * (
                w["base"] * base_rank[s]
                + w["sharpe"] * sharpe_rank[s]
                + w["quant"] * quant_rank[s]
                + w["pre"] * pre_rank[s]
            )
            score = raw_score
            penalties: list[str] = []
            if not cands[s]["fund_ok"]:
                score *= 0.85
                penalties.append("Missing fundamentals (-15%)")
            if cands[s]["prof"]["reverse_dcf"]["label"] == "Priced for Perfection":
                score *= 0.92
                penalties.append("Priced for Perfection (-8%)")
            if cands[s]["prof"]["forensic"]["ruin_risk"] == "medium":
                score *= 0.93
                penalties.append("Medium forensic risk (-7%)")
            scored.append((score, s))
            breakdown_by_sym[s] = {
                "eligible_pool": len(eligible),
                "raw_score": round(raw_score, 1),
                "final_score": round(score, 1),
                "base_rank": round(base_rank[s] * 100, 1),
                "sharpe_rank": round(sharpe_rank[s] * 100, 1),
                "quant_rank": round(quant_rank[s] * 100, 1),
                "pre_rank": round(pre_rank[s] * 100, 1),
                "weights": w,
                "penalties": penalties,
            }
        scored.sort(reverse=True)
        chosen, per_sector, sector_capped = [], {}, []
        for score, s in scored:
            sector = cands[s]["snap"]["item"]["sector"]
            if per_sector.get(sector, 0) >= MAX_PER_SECTOR and cands[s]["snap"]["item"]["instrument_type"] != "etf":
                if len(sector_capped) < 8:
                    sector_capped.append(
                        {
                            "symbol": s,
                            "trading_symbol": cands[s]["snap"]["item"]["trading_symbol"],
                            "sector": sector,
                            "score": round(score, 1),
                        }
                    )
                continue
            per_sector[sector] = per_sector.get(sector, 0) + 1
            c = cands[s]
            sb = {**breakdown_by_sym[s], "rank": len(chosen) + 1}
            chosen.append(
                _pick_payload(s, c["snap"], c["prof"], c["vals"], c["outlook"], c["fund_ok"], score, hkey, score_breakdown=sb)
            )
            if len(chosen) >= PICKS_PER_HORIZON:
                break
        picks[hkey] = chosen
        funnel_by_horizon[hkey] = {
            "strategy_name": strat["name"],
            "weights": w,
            "eligible_count": len(eligible),
            "excluded_forensic": excluded_forensic,
            "excluded_negative_base": excluded_negative_base,
            "sector_capped": sector_capped,
            "selected_count": len(chosen),
        }

    tick(88, "Checking latest Indian policy, trade & company order news...")
    macro_catalysts = None
    if fetch_macro is not None:
        try:
            macro_catalysts = fetch_macro()
        except Exception as exc:
            logger.debug("macro_catalysts_failed err=%s", type(exc).__name__)
    picks = _enrich_picks_with_news(picks, focus, fetch_news)

    funnel_trace = {
        "universe_total": total,
        "passed_liquidity_gate": len(snaps),
        "rejected_counts": rejected_counts,
        "shortlist_total": len(shortlist),
        "fundamentals_attempted": len(need),
        "fundamentals_ok": sum(1 for v in fund_by_sym.values() if v and v.get("ratios")),
        "by_horizon": funnel_by_horizon,
    }

    pulse = _compute_market_pulse(snaps)
    result = {
        "run_id": f"scan-{uuid4().hex[:8]}",
        "generated_at": stamp(),
        "focus_horizon": focus,
        "universe_size": total,
        "scanned_ok": len(snaps),
        "finalists": len(shortlist),
        "funnel_trace": funnel_trace,
        "market_pulse": pulse,
        "macro_catalysts": macro_catalysts,
        "picks": picks,
        "memo": None,
        "ai_cost_inr": 0.0,
    }
    if memo_fn:
        tick(93, f"Running AI Stock Picker vetting for {focus}...")
        try:
            try:
                memo, cost = memo_fn(session, picks, pulse, macro_catalysts)
            except TypeError:
                try:
                    memo, cost = memo_fn(session, picks, pulse)
                except TypeError:
                    memo, cost = memo_fn(session, picks)
            result["memo"], result["ai_cost_inr"] = memo, cost
            result["picks"] = _attach_ai_vetting(picks, memo)
        except Exception as exc:
            logger.warning("finder_memo_failed err=%s", type(exc).__name__)
    saved = append(session, "market_finder_run", "latest", result, source="Market Finder (Nifty 500 + ETFs)")
    session.commit()
    tick(100, "Market scan complete")
    result["record_id"] = saved["id"]
    return result


def reverify_market_scan_ai(
    session,
    cfg: AdvisorSettings,
    *,
    focus_horizon: str | None = None,
    model_override: str | None = None,
    thinking_level_override: str | None = None,
    holdings_summary: list[dict] | None = None,
    fetch_news=fetch_company_news_rss,
    fetch_macro=fetch_india_macro_catalysts,
    progress_cb=None,
    transport=None,
) -> dict:
    """Fast AI-only re-vetting on the latest scanned picks using any selected model & thinking level."""
    from .finder_memo import make_memo_fn

    run = latest_run(session)
    if not run:
        raise ValueError("Run a Market Scan first before running AI Re-Verify.")
    run = ensure_all_horizon_picks(run)
    focus = focus_horizon or cfg.investment_horizon
    chosen_model = model_override or cfg.gemini_deep_model

    if progress_cb:
        progress_cb(18, "Refreshing latest Indian policy, trade & company catalyst news...")
    macro_catalysts = run.get("macro_catalysts")
    if fetch_macro is not None:
        try:
            fresh_macro = fetch_macro()
            if fresh_macro and fresh_macro.get("headlines"):
                macro_catalysts = fresh_macro
        except Exception as exc:
            logger.debug("macro_refresh_failed err=%s", type(exc).__name__)
    enriched_picks = _enrich_picks_with_news(run["picks"], focus, fetch_news)

    if progress_cb:
        progress_cb(45, f"Vetting {focus} picks with {chosen_model}...")
    memo_fn = make_memo_fn(
        cfg,
        focus_horizon=focus,
        model_override=model_override,
        thinking_level_override=thinking_level_override,
        holdings_summary=holdings_summary,
        macro_catalysts=macro_catalysts,
        transport=transport,
    )
    memo, cost = memo_fn(session, enriched_picks, run.get("market_pulse"), macro_catalysts)
    updated = {
        **run,
        "macro_catalysts": macro_catalysts,
        "picks": _attach_ai_vetting(enriched_picks, memo),
        "memo": memo,
        "ai_cost_inr": cost,
        "focus_horizon": focus,
        "ai_verified_at": stamp(),
    }
    updated.pop("record_id", None)
    saved = append(session, "market_finder_run", "latest", updated, source=f"Market Finder AI ({chosen_model})")
    session.commit()
    if progress_cb:
        progress_cb(100, "AI Re-Verify complete")
    updated["record_id"] = saved["id"]
    return updated


def ensure_all_horizon_picks(run: dict) -> dict:
    """Synthesize missing horizon picks (e.g. `3Y` on older scans) from the scan's existing pool."""
    picks = dict((run or {}).get("picks") or {})
    if picks.get("3Y"):
        return run
    pool_by_sym: dict[str, dict] = {}
    for k in ("1Y", "6M", "3M"):
        for item in picks.get(k) or []:
            pool_by_sym.setdefault(item["symbol"], item)
    if not pool_by_sym:
        return run
    eligible = {}
    for sym, item in pool_by_sym.items():
        row = outlook_row(item.get("outlook") or {}, "3Y")
        if not row or (item.get("forensic") or {}).get("ruin_risk") == "high" or row["base"] <= 0:
            continue
        eligible[sym] = row
    if not eligible:
        return run
    base_rank = _pr({s: r["base"] for s, r in eligible.items()})
    sharpe_rank = _pr({s: r["base"] / max(1e-6, r.get("log_sd", 0.35)) for s, r in eligible.items()})
    quant_rank = _pr({s: _num(pool_by_sym[s].get("quant_score")) for s in eligible})
    pre_rank = _pr({s: _num(pool_by_sym[s].get("score")) for s in eligible})
    w = HORIZON_STRATEGY["3Y"]["weights"]
    scored = []
    for s in eligible:
        sc = 100 * (
            w["base"] * base_rank[s]
            + w["sharpe"] * sharpe_rank[s]
            + w["quant"] * quant_rank[s]
            + w["pre"] * pre_rank[s]
        )
        scored.append((sc, s))
    scored.sort(reverse=True)
    chosen, per_sector = [], {}
    for sc, s in scored:
        item = pool_by_sym[s]
        sector = item.get("sector") or "Diversified"
        if per_sector.get(sector, 0) >= MAX_PER_SECTOR and item.get("instrument_type") != "etf":
            continue
        per_sector[sector] = per_sector.get(sector, 0) + 1
        row = eligible[s]
        chosen.append(
            {
                **item,
                "score": round(sc, 1),
                "score_breakdown": {
                    "rank": len(chosen) + 1,
                    "eligible_pool": len(eligible),
                    "raw_score": round(sc, 1),
                    "final_score": round(sc, 1),
                    "base_rank": round(base_rank[s] * 100, 1),
                    "sharpe_rank": round(sharpe_rank[s] * 100, 1),
                    "quant_rank": round(quant_rank[s] * 100, 1),
                    "pre_rank": round(pre_rank[s] * 100, 1),
                    "weights": w,
                    "penalties": [],
                    "synthesized_from_pool": True,
                },
                "horizon": "3Y",
                "horizon_bear": row["bear"],
                "horizon_base": row["base"],
                "horizon_bull": row["bull"],
                "prob_gain": row["prob_gain"],
            }
        )
        if len(chosen) >= PICKS_PER_HORIZON:
            break
    picks["3Y"] = chosen
    return {**run, "picks": picks}


def latest_run(session) -> dict | None:
    rec = latest(session, "market_finder_run", "latest")
    return ensure_all_horizon_picks({**rec["data"], "record_id": rec["id"]}) if rec else None


# --------------------------------------------------------------------------- swap report
def _tax_cfg(cfg: AdvisorSettings):
    return SimpleNamespace(
        stcg_rate=cfg.stcg_rate, ltcg_rate=cfg.ltcg_rate, cess_rate=cfg.cess_rate, surcharge_rate=0.0
    )


def build_swap_report(
    *,
    holdings: list[dict],
    cash: float,
    capital: float,
    run: dict,
    tax_summary: dict,
    cfg: AdvisorSettings,
) -> dict:
    """For each holding and horizon: is there a better stock worth the tax and charges to swap into?"""
    run = ensure_all_horizon_picks(run)
    now_dt = datetime.now(timezone.utc)
    realized_fy = (tax_summary or {}).get("realized") or {}
    exemption_rem = float(realized_fy.get("exemption_remaining_after", cfg.ltcg_exemption_inr))
    held = {h["symbol"] for h in holdings}
    report: dict = {}

    for hkey in HORIZON_KEYS:
        days = {"3M": 63, "6M": 126, "1Y": 252, "3Y": 756}[hkey]
        cal_days = {"3M": 91, "6M": 182, "1Y": 365, "3Y": 1095}[hkey]
        years = days / 252.0
        needed_edge = cfg.long_term_hurdle_cagr * years
        strat = HORIZON_STRATEGY[hkey]
        _, default_cand_tax_label = _exit_tax_rate_for_new(True, cal_days / 365.0, cfg)
        picks_for_h = (run.get("picks") or {}).get(hkey)
        if picks_for_h is None:
            report[hkey] = {
                "rows": [],
                "cash": None,
                "swaps_recommended": 0,
                "total_net_edge_inr": 0.0,
                "strategy": {
                    "name": strat["name"],
                    "summary": strat["summary"],
                    "exit_tax": strat["exit_tax"],
                },
                "exit_tax_type": default_cand_tax_label,
            }
            continue
        candidates = [p for p in picks_for_h if p["symbol"] not in held]
        rows = []
        total_net_edge = 0.0
        for h in holdings:
            hold_row = outlook_row(h["outlook"], hkey)
            value = float(h["market_value"])
            if not hold_row or value <= 0:
                continue
            cost_basis = float(h.get("cost_basis") or value)
            inc_eq_qual = bool(h.get("equity_tax_qualified", True))
            tau_hold, _ = _exit_tax_rate_for_incumbent(
                h.get("lots", []), h["quantity"], inc_eq_qual, cal_days, cfg, now_dt
            )
            keep_gross = value * (1.0 + hold_row["base"])
            keep_gain = max(0.0, keep_gross - cost_basis)
            keep_net = keep_gross - tau_hold * keep_gain

            broken = h["thesis_status"] == "broken" or (h.get("forensic") or {}).get("ruin_risk") == "high"
            tax = simulate_sale_tax(
                h.get("lots", []),
                h["quantity"],
                h["current_price"],
                now_dt,
                exemption=exemption_rem,
                config=_tax_cfg(cfg),
                existing_fy=realized_fy if realized_fy else None,
            )
            sell_ch = trade_charges("sell", value, quantity=h["quantity"])["total"]
            cliff = inspect_lot_ltcg_cliff(h.get("lots", []), h["quantity"], h["current_price"], cfg, as_of=now_dt)

            options = []
            for c in candidates:
                c_row = outlook_row(c["outlook"], hkey)
                if not c_row:
                    continue
                proceeds = max(0.0, value - tax - sell_ch)
                c_price = float(c.get("price") or 0.0)
                est_buy_ch = trade_charges("buy", proceeds, adv=c.get("avg_traded_value") or None)["total"]
                deployable = max(0.0, value - (tax + sell_ch + est_buy_ch))
                buy_qty = math.floor(deployable / c_price) if c_price > 0 else 0
                buy_notional = buy_qty * c_price if buy_qty > 0 else 0.0
                buy_ch = (
                    trade_charges("buy", buy_notional, adv=c.get("avg_traded_value") or None)["total"]
                    if buy_notional > 0
                    else 0.0
                )
                friction = tax + sell_ch + buy_ch
                deployable_after_actual = max(0.0, value - friction)
                if buy_qty > 0 and buy_notional > deployable_after_actual:
                    buy_qty = math.floor(deployable_after_actual / c_price) if c_price > 0 else 0
                    buy_notional = buy_qty * c_price if buy_qty > 0 else 0.0
                    buy_ch = (
                        trade_charges("buy", buy_notional, adv=c.get("avg_traded_value") or None)["total"]
                        if buy_notional > 0
                        else 0.0
                    )
                    friction = tax + sell_ch + buy_ch
                    deployable_after_actual = max(0.0, value - friction)
                residual_cash = max(0.0, deployable_after_actual - buy_notional)
                tau_cand, cand_tax_label = _exit_tax_rate_for_new(
                    bool(c.get("equity_tax_qualified", True)), cal_days / 365.0, cfg
                )
                if buy_qty > 0:
                    swap_equity_gross = buy_notional * (1.0 + c_row["base"])
                    swap_gain = max(0.0, swap_equity_gross - buy_notional)
                    swap_equity_net = swap_equity_gross - tau_cand * swap_gain
                else:
                    swap_equity_net = 0.0
                residual_net = residual_cash * ((1.0 + 0.035) ** years)
                swap_net = swap_equity_net + residual_net
                net_edge = swap_net - keep_net
                ai_v = c.get("ai_verdict")
                ai_tier = {"Top Buy": 3, "Strong Buy": 2, "Watch": 0, "Avoid Trap": -1}.get(ai_v, 1)
                options.append(
                    {
                        "candidate": c,
                        "edge_pct": round(c_row["base"] - hold_row["base"], 4),
                        "net_edge_inr": round(net_edge, 0),
                        "friction_inr": round(friction, 0),
                        "tax_inr": round(tax, 0),
                        "charges_inr": round(sell_ch + buy_ch, 0),
                        "prob_beat": round(probability_beats(c_row, hold_row), 3),
                        "exit_tax_type": cand_tax_label,
                        "buy_qty": buy_qty,
                        "buy_notional_inr": round(buy_notional, 0),
                        "keep_terminal_inr": round(keep_net, 0),
                        "swap_terminal_inr": round(swap_net, 0),
                        "ai_verdict": ai_v,
                        "ai_tier": ai_tier,
                        "cand_row": c_row,
                    }
                )
            # Exclude AI-flagged "Avoid Trap" stocks when vetted alternatives exist
            excluded_traps = [
                {
                    "symbol": o["candidate"]["symbol"],
                    "trading_symbol": o["candidate"]["trading_symbol"],
                    "ai_verdict": o["ai_verdict"],
                    "ai_conviction": o["candidate"].get("ai_conviction"),
                    "key_risk": o["candidate"].get("key_risk", ""),
                }
                for o in options
                if o["ai_verdict"] == "Avoid Trap"
            ]
            non_traps = [o for o in options if o["ai_verdict"] != "Avoid Trap"]
            ranked_pool = non_traps if non_traps else options
            ranked_pool.sort(key=lambda o: (o["ai_tier"], o["net_edge_inr"]), reverse=True)
            best = ranked_pool[0] if ranked_pool else None
            alternatives = ranked_pool[1:3]

            def _fmt_opt(opt: dict) -> dict:
                c = opt["candidate"]
                cr = opt["cand_row"]
                return {
                    "symbol": c["symbol"],
                    "trading_symbol": c["trading_symbol"],
                    "company_name": c["company_name"],
                    "sector": c.get("sector", ""),
                    "instrument_type": c.get("instrument_type", "equity"),
                    "price": c["price"],
                    "base": cr["base"],
                    "bear": cr["bear"],
                    "bull": cr["bull"],
                    "why_now": c["why_now"],
                    "edge_pct": opt["edge_pct"],
                    "net_edge_inr": opt["net_edge_inr"],
                    "tax_inr": opt["tax_inr"],
                    "charges_inr": opt["charges_inr"],
                    "friction_inr": opt["friction_inr"],
                    "prob_beat": opt["prob_beat"],
                    "exit_tax_type": opt["exit_tax_type"],
                    "buy_qty": opt["buy_qty"],
                    "buy_notional_inr": opt["buy_notional_inr"],
                    "keep_terminal_inr": opt["keep_terminal_inr"],
                    "swap_terminal_inr": opt["swap_terminal_inr"],
                    "ai_verdict": c.get("ai_verdict"),
                    "ai_conviction": c.get("ai_conviction"),
                }

            verdict, reason = "KEEP", "No better idea clears the tax and charges."
            if best is None:
                reason = "No replacement idea available for this horizon."
            else:
                clears = (
                    best["net_edge_inr"] > 0
                    and best["edge_pct"] >= needed_edge
                    and best["prob_beat"] >= 0.55
                )
                if broken and best["cand_row"]["base"] > 0:
                    verdict, reason = "SWAP", "Business quality has deteriorated — move capital to a stronger idea."
                elif clears:
                    if cliff["near_cliff"] and cliff["days_to_ltcg"] and cliff["days_to_ltcg"] < days:
                        verdict = "WAIT_THEN_SWAP"
                        reason = (
                            f"Swap looks good, but waiting {cliff['days_to_ltcg']} days for long-term tax "
                            f"saves about ₹{cliff['tax_saved_if_wait']:,.0f}."
                        )
                    else:
                        verdict = "SWAP"
                        reason = (
                            f"Expected +{best['edge_pct']*100:.1f}% better over {hkey} "
                            f"even after ₹{best['friction_inr']:,.0f} tax & charges."
                        )
                else:
                    short = max(0.0, needed_edge - best["edge_pct"])
                    reason = (
                        f"Best idea is only {best['edge_pct']*100:+.1f}% better over {hkey}; "
                        f"needs about {needed_edge*100:.1f}% to beat ₹{best['friction_inr']:,.0f} of tax & charges."
                        if short > 0
                        else "Edge is real but too uncertain to justify the tax and charges."
                    )
            if verdict in ("SWAP", "WAIT_THEN_SWAP") and best:
                total_net_edge += best["net_edge_inr"]

            rows.append(
                {
                    "holding": {
                        "symbol": h["symbol"],
                        "trading_symbol": h["trading_symbol"],
                        "company_name": h["company_name"],
                        "market_value": value,
                        "quantity": h["quantity"],
                        "thesis_status": h["thesis_status"],
                        "ltcg_badge": h["ltcg"]["badge"],
                        "base": hold_row["base"],
                        "bear": hold_row["bear"],
                        "bull": hold_row["bull"],
                    },
                    "best": _fmt_opt(best) if best else None,
                    "alternatives": [_fmt_opt(a) for a in alternatives],
                    "excluded_traps": excluded_traps,
                    "evaluated_count": len(options),
                    "verdict": verdict,
                    "reason": reason,
                    "wait_days": cliff["days_to_ltcg"] if verdict == "WAIT_THEN_SWAP" else None,
                }
            )

        cash_row = None
        pool = (run.get("picks", {}).get(hkey) or [])
        if cash >= max(3500.0, capital * 0.03) and pool:
            top = pool[0]
            cash_row = {
                "cash": round(cash, 0),
                "candidate": {
                    k: top[k]
                    for k in ("symbol", "trading_symbol", "company_name", "price", "why_now", "horizon_bear", "horizon_base", "horizon_bull", "prob_gain")
                },
                "likely_gain_inr": round(cash * top["horizon_base"], 0),
                "worst_inr": round(cash * top["horizon_bear"], 0),
                "best_inr": round(cash * top["horizon_bull"], 0),
                "verdict": "DEPLOY" if top["horizon_base"] >= cfg.min_deploy_expected_cagr * years * 0.8 else "WAIT",
            }
        report[hkey] = {
            "rows": rows,
            "cash": cash_row,
            "swaps_recommended": sum(1 for r in rows if r["verdict"] in ("SWAP", "WAIT_THEN_SWAP")),
            "total_net_edge_inr": round(total_net_edge, 0),
            "strategy": {
                "name": strat["name"],
                "summary": strat["summary"],
                "exit_tax": strat["exit_tax"],
            },
            "exit_tax_type": default_cand_tax_label,
        }
    return report
