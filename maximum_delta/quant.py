"""Deterministic discovery and deliberately conservative empirical estimates."""

from datetime import datetime, timedelta
import numpy as np
from .config import settings
from .db import records, stamp
from .market import features, fundamentals
from .corporate_actions import adjusted_history

HUNTERS = {
    "Momentum": [("return_60d", 0.08, 1), ("above_ma60", 0.5, 1)],
    "Earnings acceleration": [("eps_acceleration", 0.05, 1)],
    "Growth": [("revenue_growth", 0.15, 1), ("eps_growth", 0.15, 1)],
    "Quality": [("roe", 0.15, 1), ("cash_conversion", 0.8, 1)],
    "Value": [("pe", 15, -1), ("fcf_yield", 0.05, 1)],
    "Turnaround": [("pat_turned_positive", 0.5, 1), ("debt_change", 0, -1)],
    "Catalyst": [("verified_catalyst", 0.5, 1)],
    "Breakout": [("breakout", 0.5, 1), ("volume_expansion", 1.5, 1)],
    "Long-term compounder": [
        ("roe", 0.18, 1),
        ("revenue_growth", 0.12, 1),
        ("cash_conversion", 1, 1),
    ],
    "Asymmetric": [("revenue_acceleration", 0.1, 1), ("debt_equity", 0.5, -1)],
    "Sector rotation": [("sector_relative_strength", 0.05, 1)],
    "ETF opportunity": [("is_etf", 0.5, 1), ("return_60d", 0.05, 1)],
}


def hunt(symbol, values, timestamp):
    results = []
    for name, rules in HUNTERS.items():
        if all(
            values.get(k) is not None and values[k] * sign > threshold * sign
            for k, threshold, sign in rules
        ):
            # Discovery strength, not a probability or forecast.
            margins = [
                min(abs(values[k] - t) / max(abs(t), 0.1), 3) for k, t, sign in rules
            ]
            results.append(
                dict(
                    hunter=name,
                    score=float(np.mean(margins)),
                    signals=[
                        {"feature": k, "value": values[k], "threshold": t}
                        for k, t, _ in rules
                    ],
                    reasons=[f"{k} clears {t:g}" for k, t, _ in rules],
                    instrument=symbol,
                    time_horizon="research required",
                    data_timestamp=timestamp,
                )
            )
    return results


def estimate(rows, horizons=(5, 21, 63, 126, 252, 756, 1260), min_analogues=None):
    """Non-overlapping completed historical returns; no fabricated market probabilities.

    This is an unconditional empirical baseline, not validated alpha. Conservative
    uncertainty includes sampling error plus half the outcome dispersion.
    """
    c = np.array([r["data"]["close"] for r in rows], dtype=float)
    results = []
    for horizon in horizons:
        outcomes = [
            float(c[i + horizon] / c[i] - 1)
            for i in range(0, len(c) - horizon, horizon)
        ]
        n = len(outcomes)
        if n < (min_analogues or settings.min_analogues):
            results.append(
                dict(
                    horizon_days=horizon,
                    status="insufficient_history",
                    analogue_count=n,
                )
            )
            continue
        mean, std = float(np.mean(outcomes)), float(np.std(outcomes, ddof=1))
        uncertainty = 1.96 * std / np.sqrt(n) + 0.5 * std
        results.append(
            dict(
                horizon_days=horizon,
                status="available",
                analogue_count=n,
                bear=float(np.quantile(outcomes, 0.1)),
                base=float(np.median(outcomes)),
                bull=float(np.quantile(outcomes, 0.9)),
                expected_return=mean,
                uncertainty=float(uncertainty),
                conservative_return=float(mean - uncertainty),
                model="non-overlapping-historical-v1",
                calibration="unvalidated",
                note="Historical distribution; quantiles are not forecast probabilities.",
            )
        )
    return results


def universe(session, cutoff=None):
    cutoff = stamp(cutoff)
    instruments = {}
    for row in records(session, "instrument", cutoff=cutoff):
        instruments[row["key"]] = row
    result = []
    for key, instrument in instruments.items():
        if (
            instrument["data"].get("status", "active") != "active"
            or instrument["data"]["listing_date"] > cutoff[:10]
        ):
            continue
        rows = adjusted_history(session, key, cutoff)
        if len(rows) < 2:
            continue
        values = {
            **fundamentals(records(session, "fundamental", key, cutoff)),
            **features(rows),
        }
        values["is_etf"] = instrument["data"]["instrument_type"] == "etf"
        fresh = datetime.fromisoformat(cutoff) - datetime.fromisoformat(
            rows[-1]["event_time"]
        ) <= timedelta(hours=settings.max_data_age_hours)
        evidence = records(session, "evidence", key, cutoff)
        tradable = instrument["data"]["instrument_type"] == "equity" or (
            instrument["data"]["instrument_type"] == "etf"
            and instrument["data"].get("equity_tax_qualified") is True
        )
        eligible = (
            tradable
            and fresh
            and values.get("average_traded_value", 0) >= settings.min_traded_value
        )
        signals = hunt(key, values, rows[-1]["event_time"]) if eligible else []
        result.append(
            dict(
                symbol=key,
                company_name=instrument["data"]["company_name"],
                sector=instrument["data"].get("sector", "Unknown"),
                instrument_type=instrument["data"]["instrument_type"],
                features=values,
                hunters=signals,
                eligible=eligible,
                data_timestamp=rows[-1]["event_time"],
                stale=not fresh,
                evidence_count=len(evidence),
                scenarios=estimate(rows),
                source=rows[-1]["source"],
                market_cap=instrument["data"].get("market_cap"),
                return_history={
                    b["event_time"]: b["data"]["close"] / a["data"]["close"] - 1
                    for a, b in zip(rows[-253:-1], rows[-252:])
                }
                if len(rows) > 252
                else {
                    b["event_time"]: b["data"]["close"] / a["data"]["close"] - 1
                    for a, b in zip(rows[:-1], rows[1:])
                },
            )
        )
    complete = [
        c
        for c in result
        if not c["stale"] and c["features"].get("return_60d") is not None
    ]
    if complete:
        market = float(np.median([c["features"]["return_60d"] for c in complete]))
        for c in complete:
            c["features"]["relative_strength"] = c["features"]["return_60d"] - market
            sector = [
                x
                for x in complete
                if x["sector"] == c["sector"] and x["sector"] != "Unknown"
            ]
            if len(sector) >= 2:
                c["features"]["sector_relative_strength"] = (
                    float(np.mean([x["features"]["return_60d"] for x in sector]))
                    - market
                )
            c["hunters"] = (
                hunt(c["symbol"], c["features"], c["data_timestamp"])
                if c["eligible"]
                else []
            )
    return sorted(
        result,
        key=lambda c: max([h["score"] for h in c["hunters"]], default=-1),
        reverse=True,
    )


def regime(candidates):
    trends = [
        x["features"]["above_ma60"]
        for x in candidates
        if not x["stale"] and x["features"].get("above_ma60") is not None
    ]
    if not trends:
        return {"label": "Unknown", "breadth": None, "coverage": 0}
    breadth = sum(trends) / len(trends)
    return {
        "label": "Positive breadth"
        if breadth > 0.6
        else "Negative breadth"
        if breadth < 0.4
        else "Mixed breadth",
        "breadth": breadth,
        "coverage": len(trends),
        "note": "Imported universe only; not the entire Indian market.",
    }
