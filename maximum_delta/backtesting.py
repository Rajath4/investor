"""Walk-forward, next-open simulation on supplied point-in-time data."""

from datetime import datetime
import math
import numpy as np
from .db import records, append, stamp
from .market import history, features
from .allocation import costs
from .config import settings


def metrics(curve, trades, initial):
    if len(curve) < 2:
        return {}
    values = np.array([x["value"] for x in curve])
    rets = np.diff(values) / values[:-1]
    days = (
        datetime.fromisoformat(curve[-1]["date"])
        - datetime.fromisoformat(curve[0]["date"])
    ).days
    return dict(
        total_return=float(values[-1] / initial - 1),
        twrr=float(values[-1] / initial - 1),
        cagr=float((values[-1] / initial) ** (365.25 / days) - 1)
        if days >= 365
        else None,
        max_drawdown=float(np.min(values / np.maximum.accumulate(values) - 1)),
        annualized_volatility=float(np.std(rets, ddof=1) * np.sqrt(252))
        if len(rets) > 1
        else None,
        turnover=sum(t["notional"] for t in trades) / initial,
        transaction_cost_drag=sum(t["cost"] for t in trades) / initial,
        tax_drag=None,
        tax_note="Tax excluded from this baseline simulation; not after-tax results.",
    )


def backtest(
    session,
    start,
    end,
    initial=300000,
    lookback=60,
    frequency=21,
    strategy="momentum",
    strict=False,
):
    start, end = stamp(start), stamp(end)
    if start >= end or initial <= 0 or lookback < 2 or frequency < 1:
        raise ValueError("Invalid backtest window, capital, lookback or frequency")
    if strategy not in ("momentum", "equal_weight", "cash"):
        raise ValueError("Supported baselines: momentum, equal_weight, cash")
    all_prices = records(session, "price", cutoff=end, strict=strict)
    times = sorted(
        {r["event_time"] for r in all_prices if start <= r["event_time"] <= end}
    )
    if len(times) < lookback + 2:
        raise ValueError("Insufficient point-in-time prices for this window")
    cash = initial
    positions = {}
    last_prices = {}
    pending = None
    curve, trades = [], []
    for index, ts in enumerate(times):
        # The row used for execution is selected as it was known by this session's close.
        # Signals were frozen on the prior session, never on execution-day returns.
        visible = {}
        master = {}
        for r in records(session, "instrument", cutoff=ts, strict=strict):
            master[r["key"]] = r
        for symbol, inst in master.items():
            rows = history(session, symbol, ts, strict)
            if (
                rows
                and rows[-1]["event_time"] == ts
                and inst["data"]["listing_date"] <= ts[:10]
            ):
                visible[symbol] = rows
        for action in records(session, "corporate_action", cutoff=ts, strict=strict):
            if action["effective_time"] != ts or action["key"] not in positions:
                continue
            d, symbol = action["data"], action["key"]
            if d.get("type") == "split":
                ratio = float(d["ratio"])
                if ratio <= 0:
                    raise ValueError("Invalid split")
                positions[symbol] *= ratio
                if symbol in last_prices:
                    last_prices[symbol] /= ratio
            elif d.get("type") == "dividend":
                cash += positions[symbol] * float(d["amount_per_share"])
            elif d.get("type") == "delisting":
                if "recovery_price" not in d:
                    raise ValueError(
                        "Delisting needs explicit recovery price; refusing survivorship bias"
                    )
                cash += positions.pop(symbol) * float(d["recovery_price"])
        if pending is not None:
            # Mark equity at current open, honoring cash constraints and participation.
            equity = cash + sum(
                q * (visible[s][-1]["data"]["open"] if s in visible else last_prices[s])
                for s, q in positions.items()
            )
            desired = {}
            for s, weight in pending.items():
                if s in visible:
                    desired[s] = math.floor(
                        equity * weight / visible[s][-1]["data"]["open"]
                    )
            for side in ("sell", "buy"):
                for symbol in sorted(set(positions) | set(desired)):
                    if symbol not in visible:
                        continue
                    bar = visible[symbol][-1]["data"]
                    old = positions.get(symbol, 0)
                    delta = desired.get(symbol, 0) - old
                    if side == "sell" and delta >= 0 or side == "buy" and delta <= 0:
                        continue
                    # Capacity comes from PRIOR known turnover, not full execution-day volume.
                    previous = visible[symbol][:-1]
                    capacity = math.floor(
                        features(previous).get("average_traded_value", 0)
                        * settings.max_participation
                        / bar["open"]
                    )
                    q = min(abs(delta), capacity)
                    if side == "buy":
                        q = min(
                            q, math.floor(cash / (bar["open"] * (1 + costs(1, "buy"))))
                        )
                    if q <= 0:
                        continue
                    value = q * bar["open"]
                    fee = costs(value, side)
                    cash += value - fee if side == "sell" else -value - fee
                    positions[symbol] = old - q if side == "sell" else old + q
                    trades.append(
                        dict(
                            date=ts,
                            symbol=symbol,
                            side=side,
                            quantity=q,
                            price=bar["open"],
                            notional=value,
                            cost=fee,
                        )
                    )
            positions = {s: q for s, q in positions.items() if q > 0}
            pending = None
        for symbol, rows in visible.items():
            last_prices[symbol] = rows[-1]["data"]["close"]
        missing = [s for s in positions if s not in visible]
        if missing:
            # Missing held prices could be a suspension/delisting; never silently forward-fill.
            raise ValueError(
                "Missing execution/valuation data for held securities: "
                + ", ".join(missing)
            )
        value = cash + sum(q * last_prices[s] for s, q in positions.items())
        curve.append(dict(date=ts, value=value, cash=cash))
        if index >= lookback and (index - lookback) % frequency == 0:
            candidates = []
            for s, rows in visible.items():
                if (
                    master[s]["data"].get("status", "active") != "active"
                    or len(rows) <= lookback
                ):
                    continue
                f = features(rows)
                signal = (
                    rows[-1]["data"]["close"] / rows[-lookback - 1]["data"]["close"] - 1
                )
                if (
                    f["average_traded_value"] >= settings.min_traded_value
                    and signal > 0
                ):
                    candidates.append((s, signal))
            if strategy == "cash" or not candidates:
                pending = {}
            elif strategy == "momentum":
                pending = {max(candidates, key=lambda x: x[1])[0]: 1.0}
            else:
                pending = {s: 1 / len(candidates) for s, _ in candidates}
    result = dict(
        start=start,
        end=end,
        initial=initial,
        strategy=strategy,
        lookback=lookback,
        frequency=frequency,
        point_in_time_mode="observed" if strict else "published",
        metrics=metrics(curve, trades, initial),
        curve=curve,
        trades=trades,
        limitations=[
            "Unadjusted prices required with explicit corporate actions.",
            "Universe coverage depends on imported historical listings and delistings.",
            "Tax not modeled; not evidence of after-tax alpha.",
            "Three baseline strategies; production allocator is evaluated separately.",
        ],
    )
    return append(session, "backtest", strategy, result)
