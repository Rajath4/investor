"""Flow-adjusted valuation history with explicit boundary-data requirements."""

from collections import defaultdict
from datetime import datetime
import numpy as np
from .db import records, now, stamp
from .portfolio import replay, xirr


def performance(session):
    cutoff = stamp()
    ledger = records(session, "ledger", cutoff=cutoff)
    price_rows = records(session, "price", cutoff=cutoff)
    if not ledger:
        return dict(
            xirr=None,
            twrr=None,
            cagr=None,
            max_drawdown=None,
            curve=[],
            note="Record actual capital and transactions to begin measuring performance.",
        )
    # Restrict to versions known at their valuation timestamp to prevent restatement leakage.
    prices = defaultdict(dict)
    for r in price_rows:
        if r["published_time"] <= r["event_time"]:
            prices[r["event_time"]][r["key"]] = r["data"]["close"]
    groups = defaultdict(list)
    for r in ledger:
        groups[r["event_time"]].append(r)
    timestamps = sorted(
        set(groups) | {ts for ts in prices if ts >= ledger[0]["event_time"]}
    )
    quotes = {}
    quote_times = {}
    # Opening holdings may refer to a quote before the first cash-flow record.
    for ts in sorted(prices):
        if ts < ledger[0]["event_time"]:
            quotes.update(prices[ts])
            quote_times.update({s: ts for s in prices[ts]})
    seen = []
    curve = []
    growth = 1.0
    previous = None
    complete = True
    # Cash-flow accounting is independent of price availability.
    flows = [
        (
            datetime.fromisoformat(r["event_time"]),
            r["data"]["amount"] * (-1 if r["data"]["type"] == "contribution" else 1),
        )
        for r in ledger
        if r["data"]["type"] in ("contribution", "withdrawal")
    ]
    for ts in timestamps:
        quotes.update(prices.get(ts, {}))
        quote_times.update({s: ts for s in prices.get(ts, {})})
        events = groups.get(ts, [])
        for event in events:
            d = event["data"]
            if (
                d["type"] == "split"
                and d["symbol"] in quotes
                and quote_times[d["symbol"]] < ts
            ):
                quotes[d["symbol"]] /= d["ratio"]
        external = sum(
            r["data"].get("amount", 0)
            * (1 if r["data"]["type"] == "contribution" else -1)
            for r in events
            if r["data"]["type"] in ("contribution", "withdrawal")
        )
        before = replay(seen)
        seen.extend(events)
        state = replay(seen)
        if any(h["symbol"] not in quotes for h in state["holdings"]):
            complete = False
            continue
        capital = state["cash"] + sum(
            h["quantity"] * quotes[h["symbol"]] for h in state["holdings"]
        )
        # Exact flow adjustment needs boundary quotes for all existing holdings.
        if external and any(
            quote_times.get(h["symbol"]) != ts for h in before["holdings"]
        ):
            complete = False
        if previous is None:
            if external > 0:
                growth = capital / external
            elif capital > 0:
                complete = False
        elif previous > 0:
            growth *= (capital - external) / previous
        elif capital > 0 and external <= 0:
            complete = False
        previous = capital
        curve.append(
            dict(
                date=ts,
                value=capital,
                cash=state["cash"],
                external_flow=external,
                growth_index=growth if complete else None,
            )
        )
    from .portfolio import portfolio

    state = portfolio(session)
    if state["capital"] is not None:
        flows.append((now(), state["capital"]))
    indices = [1.0] + [
        r["growth_index"] for r in curve if r["growth_index"] is not None
    ]
    valuation_end = datetime.fromisoformat(curve[-1]["date"]) if curve else now()
    years = (
        valuation_end - datetime.fromisoformat(ledger[0]["event_time"])
    ).total_seconds() / (365.25 * 86400)
    return dict(
        xirr=xirr(flows) if state["capital"] is not None else None,
        twrr=growth - 1 if complete and curve else None,
        cagr=growth ** (1 / years) - 1
        if complete and years >= 1 and growth > 0
        else None,
        max_drawdown=float(
            np.min(np.array(indices) / np.maximum.accumulate(indices) - 1)
        )
        if complete and indices
        else None,
        curve=curve,
        note="Returns use recorded prices and exact flow-boundary marks. TWRR is withheld when boundary quotes are missing. XIRR is annualized; short histories can be misleading.",
    )
