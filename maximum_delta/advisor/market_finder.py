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
    fetch_screener_fundamentals,
    fetch_yahoo_chart,
)
from .outlook import build_outlook, compute_vol_stats, outlook_row, probability_beats
from .quant_brain import build_profile
from .settings_store import AdvisorSettings
from .switch_engine import inspect_lot_ltcg_cliff
from .universe_seed import DEFAULT_UNIVERSE

logger = logging.getLogger("maximum_delta.advisor.market_finder")

NIFTY500_URL = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
HORIZON_KEYS = ("3M", "6M", "1Y")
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


def _snapshot(item: dict, fetch_chart) -> dict | None:
    try:
        chart = fetch_chart(item["symbol"])
        bars = (chart or {}).get("bars") or []
        if len(bars) < 120:
            return None
        last = datetime.strptime(bars[-1]["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - last).days > 10:
            return None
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
            return None
        return {"item": item, "feats": feats, "closes": closes, "name": chart.get("long_name")}
    except Exception as exc:
        logger.debug("snapshot_failed sym=%s err=%s", item.get("symbol"), type(exc).__name__)
        return None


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

    out: dict[str, dict[str, float]] = {}
    for k in keys:
        f = snaps[k]["feats"]
        s3 = 0.40 * r60[k] + 0.25 * r120[k] + 0.20 * sharpe60[k] + 0.15 * near_high[k]
        if not f.get("above_ma60"):
            s3 *= 0.6
        if _num(f.get("return_20d")) > 0.30:
            s3 *= 0.7  # over-extended, mean-reversion risk
        s6 = 0.35 * r120[k] + 0.25 * r252[k] + 0.20 * r60[k] + 0.20 * sharpe120[k]
        s1 = 0.40 * r252[k] + 0.30 * r120[k] + 0.30 * calm[k]
        if not f.get("above_ma200"):
            s1 *= 0.8
        out[k] = {"3M": s3, "6M": s6, "1Y": s1}
    return out


def _why_now(prof: dict, vals: dict) -> str:
    bits = []
    r60 = vals.get("return_60d")
    if r60 is not None:
        trend = "above" if vals.get("above_ma60") else "below"
        bits.append(f"{r60*100:+.0f}% in ~3 months, {trend} its 60-day trend")
    if vals.get("roce") is not None and vals["roce"] > 0:
        bits.append(f"ROCE {vals['roce']*100:.0f}%")
    g = vals.get("eps_growth") if vals.get("eps_growth") is not None else vals.get("revenue_growth")
    if g is not None:
        bits.append(f"growth {g*100:+.0f}% YoY")
    label = (prof.get("reverse_dcf") or {}).get("label")
    if label and label not in ("Valuation Data Pending", "Index / Commodity ETF"):
        bits.append(label.lower())
    if not bits:
        bits = prof.get("reasons", [])[:2]
    return "; ".join(bits).capitalize() + "."


def _pick_payload(sym: str, snap: dict, prof: dict, vals: dict, outlook: dict, fund_ok: bool, score: float, hkey: str) -> dict:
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
        "why_now": _why_now(prof, vals),
        "score": round(score, 1),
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
    }


# --------------------------------------------------------------------------- the scan
def run_market_scan(
    session,
    cfg: AdvisorSettings,
    held_symbols: list[str],
    progress_cb=None,
    *,
    universe_loader=load_nifty500,
    fetch_chart=None,
    fetch_fund=fetch_screener_fundamentals,
    memo_fn=None,
) -> dict:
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
    done = 0
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(_snapshot, u, fetch_chart): u for u in universe}
        for fut in as_completed(futures):
            done += 1
            snap = fut.result()
            if snap:
                snaps[futures[fut]["symbol"]] = snap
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
        shortlist.update(ranked[:SHORTLIST_PER_HORIZON])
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
        prof = build_profile(sym, item, vals, _num(vals.get("return_60d")) - med60)
        outlook = build_outlook(compute_vol_stats(snap["closes"]), prof["base_3y_cagr"], is_etf)
        cands[sym] = {
            "snap": snap,
            "vals": vals,
            "prof": prof,
            "outlook": outlook,
            "fund_ok": bool(ratios) or is_etf,
        }

    picks: dict[str, list[dict]] = {}
    for hkey in HORIZON_KEYS:
        eligible = {}
        for sym, c in cands.items():
            row = outlook_row(c["outlook"], hkey)
            if c["prof"]["forensic"]["ruin_risk"] == "high" or row["base"] <= 0:
                continue
            eligible[sym] = row
        if not eligible:
            picks[hkey] = []
            continue
        base_rank = _pr({s: r["base"] for s, r in eligible.items()})
        sharpe_rank = _pr({s: r["base"] / max(1e-6, r["log_sd"]) for s, r in eligible.items()})
        quant_rank = _pr({s: cands[s]["prof"]["quant_score"] for s in eligible})
        pre_rank = _pr({s: pre[s][hkey] for s in eligible})
        scored = []
        for s in eligible:
            score = 100 * (0.35 * base_rank[s] + 0.25 * sharpe_rank[s] + 0.20 * quant_rank[s] + 0.20 * pre_rank[s])
            if not cands[s]["fund_ok"]:
                score *= 0.85
            if cands[s]["prof"]["reverse_dcf"]["label"] == "Priced for Perfection":
                score *= 0.92
            if cands[s]["prof"]["forensic"]["ruin_risk"] == "medium":
                score *= 0.93
            scored.append((score, s))
        scored.sort(reverse=True)
        chosen, per_sector = [], {}
        for score, s in scored:
            sector = cands[s]["snap"]["item"]["sector"]
            if per_sector.get(sector, 0) >= MAX_PER_SECTOR and cands[s]["snap"]["item"]["instrument_type"] != "etf":
                continue
            per_sector[sector] = per_sector.get(sector, 0) + 1
            c = cands[s]
            chosen.append(_pick_payload(s, c["snap"], c["prof"], c["vals"], c["outlook"], c["fund_ok"], score, hkey))
            if len(chosen) >= PICKS_PER_HORIZON:
                break
        picks[hkey] = chosen

    result = {
        "run_id": f"scan-{uuid4().hex[:8]}",
        "generated_at": stamp(),
        "universe_size": total,
        "scanned_ok": len(snaps),
        "finalists": len(shortlist),
        "picks": picks,
        "memo": None,
        "ai_cost_inr": 0.0,
    }
    if memo_fn:
        tick(93, "Writing the plain-English summary...")
        try:
            memo, cost = memo_fn(session, picks)
            result["memo"], result["ai_cost_inr"] = memo, cost
        except Exception as exc:
            logger.warning("finder_memo_failed err=%s", type(exc).__name__)
    saved = append(session, "market_finder_run", "latest", result, source="Market Finder (Nifty 500 + ETFs)")
    session.commit()
    tick(100, "Market scan complete")
    result["record_id"] = saved["id"]
    return result


def latest_run(session) -> dict | None:
    rec = latest(session, "market_finder_run", "latest")
    return {**rec["data"], "record_id": rec["id"]} if rec else None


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
    now_dt = datetime.now(timezone.utc)
    realized_fy = (tax_summary or {}).get("realized") or {}
    exemption_rem = float(realized_fy.get("exemption_remaining_after", cfg.ltcg_exemption_inr))
    held = {h["symbol"] for h in holdings}
    report: dict = {}

    for hkey in HORIZON_KEYS:
        days = {"3M": 63, "6M": 126, "1Y": 252}[hkey]
        years = days / 252.0
        needed_edge = cfg.long_term_hurdle_cagr * years
        candidates = [
            p for p in (run.get("picks", {}).get(hkey) or []) if p["symbol"] not in held
        ]
        rows = []
        total_net_edge = 0.0
        for h in holdings:
            hold_row = outlook_row(h["outlook"], hkey)
            value = float(h["market_value"])
            if not hold_row or value <= 0:
                continue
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

            best = None
            for c in candidates:
                c_row = outlook_row(c["outlook"], hkey)
                if not c_row:
                    continue
                proceeds = max(0.0, value - tax - sell_ch)
                buy_ch = trade_charges("buy", proceeds, adv=c.get("avg_traded_value") or None)["total"]
                friction = tax + sell_ch + buy_ch
                net_edge = (value - friction) * (1.0 + c_row["base"]) - value * (1.0 + hold_row["base"])
                option = {
                    "candidate": c,
                    "edge_pct": round(c_row["base"] - hold_row["base"], 4),
                    "net_edge_inr": round(net_edge, 0),
                    "friction_inr": round(friction, 0),
                    "tax_inr": round(tax, 0),
                    "charges_inr": round(sell_ch + buy_ch, 0),
                    "prob_beat": round(probability_beats(c_row, hold_row), 3),
                    "cand_row": c_row,
                }
                if best is None or option["net_edge_inr"] > best["net_edge_inr"]:
                    best = option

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
                    "best": (
                        {
                            "symbol": best["candidate"]["symbol"],
                            "trading_symbol": best["candidate"]["trading_symbol"],
                            "company_name": best["candidate"]["company_name"],
                            "price": best["candidate"]["price"],
                            "base": best["cand_row"]["base"],
                            "bear": best["cand_row"]["bear"],
                            "bull": best["cand_row"]["bull"],
                            "why_now": best["candidate"]["why_now"],
                            "edge_pct": best["edge_pct"],
                            "net_edge_inr": best["net_edge_inr"],
                            "tax_inr": best["tax_inr"],
                            "charges_inr": best["charges_inr"],
                            "friction_inr": best["friction_inr"],
                            "prob_beat": best["prob_beat"],
                        }
                        if best
                        else None
                    ),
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
        }
    return report
