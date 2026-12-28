import re
import numpy as np
from .db import append, records, latest, stamp, digest, lock_portfolio


KINDS = {
    "instrument",
    "price",
    "fundamental",
    "document",
    "evidence",
    "event",
    "benchmark",
    "membership",
    "corporate_action",
}


def finite(value):
    if isinstance(value, (float, int)) and not np.isfinite(value):
        raise ValueError("Non-finite financial input")
    if isinstance(value, dict):
        for v in value.values():
            finite(v)
    if isinstance(value, list):
        for v in value:
            finite(v)


def ingest(session, rows):
    # A caller may catch validation errors (e.g. a data refresh). Never retain half a batch.
    with session.begin_nested():
        return _ingest(session, rows)


def _ingest(session, rows):
    lock_portfolio(session)
    if not rows or len(rows) > 20000:
        raise ValueError("Import must contain between 1 and 20000 records")
    result = []
    for row in rows:
        kind, key, data = row["kind"], row["key"].upper(), row["data"]
        if not isinstance(data, dict):
            raise ValueError("Record data must be an object")
        finite(data)
        if kind not in KINDS:
            raise ValueError("Unsupported import type")
        if not re.fullmatch(r"[A-Z0-9_.:&-]{1,100}", key):
            raise ValueError("Invalid instrument key")
        for name in ("event_time", "published_time", "effective_time"):
            stamp(row[name])
        if stamp(row["published_time"]) > stamp():
            raise ValueError("Publication time cannot be in the future")
        if not row.get("source", "").strip():
            raise ValueError("A source URL or reference is required")
        if (
            kind in ("price", "benchmark", "fundamental")
            and stamp(row["event_time"]) > stamp()
        ):
            raise ValueError("Financial observations cannot be in the future")
        if kind == "instrument":
            if not all(
                data.get(k)
                for k in (
                    "isin",
                    "symbol",
                    "exchange",
                    "company_name",
                    "instrument_type",
                    "listing_date",
                )
            ):
                raise ValueError(
                    "Instrument requires ISIN, symbol, exchange, company name, type and listing date"
                )
            if data["exchange"] not in ("NSE", "BSE") or data[
                "instrument_type"
            ] not in ("equity", "etf", "index"):
                raise ValueError("Unsupported exchange or instrument type")
            from datetime import date

            date.fromisoformat(data["listing_date"])
            for other in records(session, "instrument"):
                if other["key"] == key and other["data"]["isin"] != data["isin"]:
                    raise ValueError("A canonical instrument key cannot change ISIN")
                if other["data"]["isin"] == data["isin"] and other["key"] != key:
                    raise ValueError(
                        "ISIN already exists: use one canonical key for dual listings"
                    )
        elif kind in ("price", "benchmark"):
            if kind == "price" and not latest(session, "instrument", key):
                raise ValueError(f"Import security master first for {key}")
            for field in ("open", "high", "low", "close", "volume"):
                if field not in data or (
                    not isinstance(data[field], (int, float))
                    or isinstance(data[field], bool)
                ):
                    raise ValueError(f"Missing numeric {field}")
            if (
                min(data["open"], data["high"], data["low"], data["close"]) <= 0
                or data["volume"] < 0
            ):
                raise ValueError("Prices must be positive and volume nonnegative")
            if data["high"] < max(data["open"], data["close"], data["low"]) or data[
                "low"
            ] > min(data["open"], data["close"]):
                raise ValueError("Inconsistent OHLC range")
        elif kind == "document":
            if (
                not isinstance(data.get("text"), str)
                or not data["text"].strip()
                or len(data["text"].encode()) > 2_000_000
            ):
                raise ValueError("Document requires extracted text, at most 2 MB")
            data = {
                **data,
                "hash": digest(data["text"]),
                "chunks": [
                    data["text"][i : i + 3000]
                    for i in range(0, len(data["text"]), 2600)
                ],
            }
        elif kind == "evidence":
            if (
                not isinstance(data.get("claim"), str)
                or not isinstance(data.get("excerpt"), str)
                or not data["claim"].strip()
                or not data["excerpt"].strip()
            ):
                raise ValueError("Evidence requires claim and source excerpt")
            if (
                not isinstance(data.get("reliability"), (int, float))
                or isinstance(data["reliability"], bool)
                or not 0 <= data["reliability"] <= 1
            ):
                raise ValueError("Evidence reliability must be between zero and one")
        elif kind == "corporate_action":
            if data.get("type") not in ("split", "dividend", "delisting"):
                raise ValueError("Unsupported corporate action")
            field = {
                "split": "ratio",
                "dividend": "amount_per_share",
                "delisting": "recovery_price",
            }[data["type"]]
            if (
                field not in data
                or not isinstance(data[field], (int, float))
                or isinstance(data[field], bool)
                or data[field] < 0
                or (field == "ratio" and data[field] == 0)
            ):
                raise ValueError("Corporate action requires valid " + field)
        elif kind == "fundamental":
            if not data.get("period_end"):
                raise ValueError("Fundamental record requires period_end")
            from datetime import date

            date.fromisoformat(data["period_end"])
            if data.get("frequency", "quarterly") not in ("quarterly", "annual"):
                raise ValueError("Fundamental frequency must be quarterly or annual")
            from .quant import HUNTERS

            numeric = {k for rules in HUNTERS.values() for k, _, _ in rules} | {
                "revenue",
                "eps",
                "pat",
                "ebitda",
                "equity",
                "operating_cash_flow",
                "capex",
                "debt",
                "assets",
                "liabilities",
                "cash",
                "roce",
                "share_count",
                "market_cap",
                "pe",
                "pb",
                "fcf_yield",
                "promoter_ownership",
                "pledging",
                "institutional_ownership",
            }
            if any(
                k in data
                and (not isinstance(data[k], (float, int)) or isinstance(data[k], bool))
                for k in numeric
            ):
                raise ValueError("Financial feature inputs must be numeric")
        result.append(
            append(
                session,
                kind,
                key,
                data,
                row["source"],
                row["event_time"],
                row["published_time"],
                row["effective_time"],
                row.get("revision", 1),
            )
        )
    return result


def history(session, symbol, cutoff=None, strict=False, kind="price"):
    # At any event time select only the latest revision visible at cutoff.
    by_event = {}
    for row in records(session, kind, symbol, cutoff or stamp(), strict):
        by_event[row["event_time"]] = row
    return list(by_event.values())


def features(rows):
    if len(rows) < 2:
        return {}
    c = np.array([r["data"]["close"] for r in rows], dtype=float)
    h = np.array([r["data"]["high"] for r in rows], dtype=float)
    l = np.array([r["data"]["low"] for r in rows], dtype=float)
    v = np.array([r["data"]["volume"] for r in rows], dtype=float)
    out = {
        f"return_{n}d": float(c[-1] / c[-n - 1] - 1) if len(c) > n else None
        for n in (1, 5, 10, 20, 60, 120, 252)
    }
    r = np.diff(np.log(c))
    out.update(
        price=float(c[-1]),
        observations=len(c),
        volatility=float(np.std(r[-60:], ddof=1) * np.sqrt(252))
        if len(r) > 1
        else None,
        drawdown=float(np.min(c / np.maximum.accumulate(c) - 1)),
        distance_high=float(c[-1] / np.max(h[-252:]) - 1),
        average_traded_value=float(np.mean(c[-20:] * v[-20:])),
        volume_expansion=float(v[-1] / np.mean(v[-21:-1]))
        if np.mean(v[-21:-1]) > 0
        else None,
        atr=float(
            np.mean(
                np.maximum(
                    h[1:] - l[1:], np.maximum(abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1]))
                )[-14:]
            )
        ),
        trend_persistence=float(np.mean(r[-60:] > 0)),
        above_ma60=bool(c[-1] > np.mean(c[-60:])) if len(c) >= 60 else None,
        breakout=bool(c[-1] > max(h[-21:-1])) if len(c) > 20 else None,
    )
    out["momentum_acceleration"] = (
        out["return_20d"] - out["return_60d"] / 3
        if out["return_60d"] is not None
        else None
    )
    try:
        from .advisor.technicals import compute_technical_profile

        tech = compute_technical_profile(c, highs=h, lows=l, volumes=v)
        for tk in (
            "sma20",
            "sma50",
            "sma200",
            "above_ma50",
            "above_ma200",
            "rsi14",
            "macd_hist",
            "up_down_vol_ratio_20d",
            "bb_width_pct",
            "dist_from_ma50_pct",
            "technical_score",
        ):
            out[tk] = tech.get(tk)
    except Exception:
        pass
    return out


def fundamentals(rows):
    from datetime import date
    from calendar import monthrange

    def shift_months(value, months):
        total = value.year * 12 + value.month - 1 + months
        year, month = divmod(total, 12)
        return date(year, month + 1, min(value.day, monthrange(year, month + 1)[1]))

    by_period = {}
    for row in rows:
        d = row["data"]
        by_period[(d["period_end"], d.get("frequency", "quarterly"))] = d
    if not by_period:
        return {}
    # Quarterly and annual reports can share an end date; neither overwrites the other.
    key = max(by_period, key=lambda k: (k[0], k[1] == "quarterly"))
    result = dict(by_period[key])
    end = date.fromisoformat(key[0])
    prior_end = shift_months(end, -12).isoformat()
    old = by_period.get((prior_end, key[1]))
    if old:
        for field in ("revenue", "eps", "ebitda", "pat"):
            if old.get(field, 0) > 0 and field in result:
                result[field + "_growth"] = result[field] / old[field] - 1
        if "pat" in old and "pat" in result:
            result["pat_turned_positive"] = float(old["pat"] <= 0 < result["pat"])
        if "debt" in old and "debt" in result:
            result["debt_change"] = result["debt"] - old["debt"]
    # Annualize ROE with actual annual/TTM profit, never a single quarter's PAT.
    annual = by_period.get((key[0], "annual"))
    trailing = [
        by_period.get((shift_months(end, -3 * i).isoformat(), "quarterly"))
        for i in range(4)
    ]
    annual_pat = annual.get("pat") if annual else None
    if annual_pat is None and all(q is not None and "pat" in q for q in trailing):
        annual_pat = sum(q["pat"] for q in trailing)
    if annual_pat is not None and result.get("equity", 0) > 0:
        result["roe"] = annual_pat / result["equity"]
    for target, num, denom in [
        ("cash_conversion", "operating_cash_flow", "pat"),
        ("debt_equity", "debt", "equity"),
        ("margin", "ebitda", "revenue"),
    ]:
        if result.get(denom, 0) > 0 and num in result:
            result[target] = result[num] / result[denom]
    if "operating_cash_flow" in result and "capex" in result:
        result["fcf"] = result["operating_cash_flow"] - result["capex"]
    previous_end = shift_months(end, -3 if key[1] == "quarterly" else -12)
    previous = by_period.get((previous_end.isoformat(), key[1]))
    before = by_period.get((shift_months(previous_end, -12).isoformat(), key[1]))
    if previous and before:
        for field in ("revenue", "eps"):
            if (
                field + "_growth" in result
                and before.get(field, 0) > 0
                and field in previous
            ):
                result[field + "_acceleration"] = result[field + "_growth"] - (
                    previous[field] / before[field] - 1
                )
    return result
