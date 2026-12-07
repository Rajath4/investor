"""Walk-forward, next-open simulation on supplied point-in-time data."""

from datetime import datetime
import math
import numpy as np
from .db import records, append, stamp
from .market import history, features
from .allocation import costs, tax_for_sale
from .corporate_actions import actions, action_identity, adjusted_history
from .config import settings
from .quant import universe
from .hunter_rules import HUNTERS


def metrics(curve, trades, initial):
    if len(curve) < 2:
        return {}
    values = np.array([x["value"] for x in curve])
    rets = np.diff(values) / values[:-1]
    days = (
        datetime.fromisoformat(curve[-1]["date"])
        - datetime.fromisoformat(curve[0]["date"])
    ).days
    closed = [t for t in trades if t["side"] == "sell"]
    profits = sum(max(0, t.get("realized_pnl", 0)) for t in closed)
    losses = sum(max(0, -t.get("realized_pnl", 0)) for t in closed)
    return dict(
        hit_rate=sum(t.get("realized_pnl", 0) > 0 for t in closed) / len(closed)
        if closed
        else None,
        profit_factor=profits / losses if losses else None,
        profit_factor_note="Undefined without realized losses" if not losses else None,
        average_holding_days=sum(
            t.get("holding_days", 0) * t["quantity"] for t in closed
        )
        / sum(t["quantity"] for t in closed)
        if closed
        else None,
        realized_pnl=sum(t.get("realized_pnl", 0) for t in closed),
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
        tax_drag=sum(t.get("estimated_tax", 0) for t in trades) / initial,
        tax_note="Conservative FIFO equity tax reserve at sale; no annual exemption, loss offsets or dividend income tax. Not a tax filing calculation.",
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
    supported = {
        "momentum",
        "equal_weight",
        "cash",
        "fundamental",
        "quant_only",
        "maximum_delta",
        "previous_portfolio",
    } | {"hunter:" + name for name in HUNTERS}
    if strategy not in supported:
        raise ValueError("Unsupported strategy")
    all_prices = records(session, "price", cutoff=end, strict=strict)
    times = sorted(
        {r["event_time"] for r in all_prices if start <= r["event_time"] <= end}
    )
    if len(times) < lookback + 2:
        raise ValueError("Insufficient point-in-time prices for this window")
    cash = initial
    positions = {}
    last_prices = {}
    lots = {}
    if strategy == "previous_portfolio":
        from .portfolio import portfolio

        state = portfolio(session, start, strict)
        if not state["initialized"] or not state["capital"] or state["missing_prices"]:
            raise ValueError(
                "Previous-portfolio shadow requires a fully valued actual ledger at the start"
            )
        scale = initial / state["capital"]
        cash = state["cash"] * scale
        for holding in state["holdings"]:
            symbol = holding["symbol"]
            positions[symbol] = holding["quantity"] * scale
            last_prices[symbol] = holding["current_price"]
            lots[symbol] = [
                {**lot, "quantity": lot["quantity"] * scale} for lot in holding["lots"]
            ]
    applied_actions = {}
    research_observations = 0
    delisted = set()
    previous_timestamp = start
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
        for action in actions(session, cutoff=ts, strict=strict):
            identity = action_identity(action)
            if identity in applied_actions:
                if applied_actions[identity] != action["content_hash"]:
                    raise ValueError(
                        "A corporate-action revision became available after application; replay from a corrected source window"
                    )
                continue
            applied_actions[identity] = action["content_hash"]
            if action["effective_time"] <= previous_timestamp:
                if action["key"] in positions and action["effective_time"] >= start:
                    raise ValueError(
                        "Late corporate action would revise past holdings; refusing a biased simulation"
                    )
                if action["data"]["type"] == "delisting":
                    delisted.add(action["key"])
                continue
            d, symbol = action["data"], action["key"]
            if d["type"] == "delisting":
                delisted.add(symbol)
            if symbol not in positions:
                continue
            if d["type"] == "split":
                ratio = float(d["ratio"])
                positions[symbol] *= ratio
                for lot in lots[symbol]:
                    lot["quantity"] *= ratio
                    lot["price"] /= ratio
                if symbol in last_prices:
                    last_prices[symbol] /= ratio
            elif d["type"] == "dividend":
                cash += positions[symbol] * float(d["amount_per_share"])
            elif d["type"] == "delisting":
                cash += positions.pop(symbol) * float(d["recovery_price"])
                lots.pop(symbol, None)
        if pending is not None:
            # Mark equity at current open, honoring cash constraints and participation.
            equity = cash + sum(
                q * (visible[s][-1]["data"]["open"] if s in visible else last_prices[s])
                for s, q in positions.items()
            )
            desired = {}
            for s, weight in pending.items():
                if s in visible and s not in delisted:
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
                    previous = (
                        history(session, symbol, times[index - 1], strict)
                        if index
                        else []
                    )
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
                    tax = realized = holding_days = 0.0
                    if side == "sell":
                        tax = tax_for_sale(
                            lots[symbol], q, bar["open"], datetime.fromisoformat(ts)
                        )
                        remaining, basis, weighted_days = q, 0.0, 0.0
                        for lot in lots[symbol]:
                            used = min(remaining, lot["quantity"])
                            basis += used * lot["price"]
                            weighted_days += (
                                used
                                * (
                                    datetime.fromisoformat(ts)
                                    - datetime.fromisoformat(lot["date"])
                                ).total_seconds()
                                / 86400
                            )
                            lot["quantity"] -= used
                            remaining -= used
                        realized = value - fee - tax - basis
                        holding_days = weighted_days / q
                    else:
                        lots.setdefault(symbol, []).append(
                            dict(quantity=q, price=bar["open"] + fee / q, date=ts)
                        )
                    cash += value - fee - tax if side == "sell" else -value - fee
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
                            estimated_tax=tax,
                            realized_pnl=realized,
                            holding_days=holding_days,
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
        if (
            strategy != "previous_portfolio"
            and index >= lookback
            and (index - lookback) % frequency == 0
        ):
            candidates = []
            for s, rows in visible.items():
                if (
                    master[s]["data"].get("status", "active") != "active"
                    or s in delisted
                    or not (
                        master[s]["data"]["instrument_type"] == "equity"
                        or (
                            master[s]["data"]["instrument_type"] == "etf"
                            and master[s]["data"].get("equity_tax_qualified") is True
                        )
                    )
                    or len(rows) <= lookback
                ):
                    continue
                rows = adjusted_history(session, s, ts, strict)
                f = features(rows)
                signal = (
                    rows[-1]["data"]["close"] / rows[-lookback - 1]["data"]["close"] - 1
                )
                if (
                    f["average_traded_value"] >= settings.min_traded_value
                    and signal > 0
                ):
                    candidates.append((s, signal))
            if strategy in (
                "quant_only",
                "maximum_delta",
                "fundamental",
            ) or strategy.startswith("hunter:"):
                discovery = [
                    c
                    for c in universe(session, ts, strict)
                    if c["symbol"] not in delisted
                ]
                if strategy.startswith("hunter:"):
                    hunter_name = strategy.split(":", 1)[1]
                    from .quant import hunt

                    chosen = [
                        c["symbol"]
                        for c in discovery
                        if c["eligible"]
                        and hunt(c["symbol"], c["features"], ts, [hunter_name])
                    ]
                    pending = {s: 1 / len(chosen) for s in chosen}
                elif strategy == "fundamental":
                    names = {
                        "Growth",
                        "Quality",
                        "Value",
                        "Earnings acceleration",
                        "Long-term compounder",
                        "Turnaround",
                    }
                    chosen = [
                        c["symbol"]
                        for c in discovery
                        if c["eligible"]
                        and any(h["hunter"] in names for h in c["hunters"])
                    ]
                    pending = {s: 1 / len(chosen) for s in chosen}
                else:
                    from .allocation import allocate

                    if strategy == "maximum_delta":
                        research = {
                            r["key"]: r
                            for r in records(
                                session, "research", cutoff=ts, strict=strict
                            )
                        }
                        covered = {
                            s
                            for s, r in research.items()
                            if r["data"]["status"] == "complete"
                            and (
                                datetime.fromisoformat(ts)
                                - datetime.fromisoformat(r["event_time"])
                            ).total_seconds()
                            < 168 * 3600
                        }
                        research_observations += len(covered)
                        # Incomplete research cannot create a new AI-assisted position.
                        discovery = [c for c in discovery if c["symbol"] in covered]
                    state = {
                        "capital": value,
                        "cash": cash,
                        "holdings": [
                            {
                                "symbol": s,
                                "quantity": q,
                                "market_value": q * last_prices[s],
                                "lots": lots[s],
                            }
                            for s, q in positions.items()
                        ],
                    }
                    proposal = allocate(
                        state,
                        discovery,
                        records(session, "evidence", cutoff=ts, strict=strict),
                        datetime.fromisoformat(ts),
                    )
                    pending = {
                        h["symbol"]: h["value"] / value for h in proposal["target"]
                    }
            elif strategy == "cash" or not candidates:
                pending = {}
            elif strategy == "momentum":
                pending = {max(candidates, key=lambda x: x[1])[0]: 1.0}
            else:
                pending = {s: 1 / len(candidates) for s, _ in candidates}
        previous_timestamp = ts
    if strategy == "maximum_delta" and not research_observations:
        raise ValueError(
            "Maximum Delta shadow requires completed research available at historical signal times"
        )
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
            "Conservative equity-sale tax reserves included; dividend taxes, exemptions and loss offsets excluded.",
            "AI-assisted simulation reuses only stored research visible at signal time; it never runs a model with future knowledge.",
        ],
    )
    return append(session, "backtest", strategy, result)
