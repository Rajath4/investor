from scipy.optimize import brentq
from .db import append, records, latest, stamp, lock_portfolio
from .lots import replay_ledger


def replay(events):
    """Exact Decimal FIFO replay delegating to the unified lots engine."""
    result = replay_ledger(events)
    return {
        "cash": result["cash"],
        "net_contributions": result["net_contributions"],
        "realized_pnl": result["realized_pnl"],
        "dividends": result["dividends"],
        "fees": result["fees"],
        "holdings": result["holdings"],
    }


def add_transaction(session, data):
    lock_portfolio(session)
    key = data["reference"]
    old = latest(session, "ledger", key)
    if old:
        if old["data"] != data:
            raise ValueError("Reference already used with different data")
        return old
    ts = stamp(data["timestamp"])
    if ts > stamp():
        raise ValueError("Future portfolio transactions are not allowed")
    events = records(session, "ledger")
    proposed = {"data": data, "event_time": ts}
    replay(sorted(events + [proposed], key=lambda x: x["event_time"]))
    return append(session, "ledger", key, data, event_time=ts)


def portfolio(session, cutoff=None, strict=False):
    cutoff = cutoff or stamp()
    events = records(session, "ledger", cutoff=cutoff, strict=strict)
    state = replay(events)
    missing = []
    market_times = []
    for h in state["holdings"]:
        quotes = records(session, "price", h["symbol"], cutoff, strict)
        quote = quotes[-1] if quotes else None
        p = quote["data"]["close"] if quote else None
        if p is not None:
            for event in events:
                if (
                    event["event_time"] > quote["event_time"]
                    and event["data"]["type"] == "split"
                    and event["data"].get("symbol") == h["symbol"]
                ):
                    p /= event["data"]["ratio"]
        h.update(
            current_price=p,
            market_value=p * h["quantity"] if p else None,
            unrealized_pnl=p * h["quantity"] - h["cost_basis"] if p else None,
            price_time=quote["event_time"] if quote else None,
        )
        if quote:
            market_times.append(quote["event_time"])
        else:
            missing.append(h["symbol"])
    state["initialized"] = bool(events)
    state["missing_prices"] = missing
    state["capital"] = (
        state["cash"] + sum(h["market_value"] or 0 for h in state["holdings"])
        if not missing
        else None
    )
    state["investment_pnl"] = (
        state["capital"] - state["net_contributions"]
        if state["capital"] is not None
        else None
    )
    state["last_transaction"] = events[-1]["event_time"] if events else None
    state["oldest_price"] = min(market_times) if market_times else None
    return state


def twrr(periods):
    """Exact subperiod valuations: (start value, end value BEFORE next cash flow)."""
    result = 1.0
    for start, end in periods:
        if start <= 0 or end < 0:
            raise ValueError(
                "TWRR requires positive starting values and nonnegative ending values"
            )
        result *= end / start
    return result - 1


def xirr(flows):
    if (
        len(flows) < 2
        or not any(v < 0 for _, v in flows)
        or not any(v > 0 for _, v in flows)
    ):
        return None
    origin = min(d for d, _ in flows)
    years = [(d - origin).total_seconds() / (365.25 * 86400) for d, _ in flows]
    if max(years) == 0:
        return None

    def npv(rate):
        return sum(v / (1 + rate) ** y for y, (_, v) in zip(years, flows))

    # Nonconventional cash flows can have multiple IRRs; return unavailable in that case.
    import numpy as np

    grid = np.concatenate(
        (np.linspace(-0.9999, 0, 100), np.geomspace(0.001, 10000, 300))
    )
    roots = []
    for a, b in zip(grid, grid[1:]):
        if npv(a) == 0:
            roots.append(a)
        elif npv(a) * npv(b) < 0:
            roots.append(brentq(npv, a, b))
    roots = sorted(set(round(float(x), 9) for x in roots))
    return roots[0] if len(roots) == 1 else None
