from decimal import Decimal
from scipy.optimize import brentq
from .db import append, records, latest, stamp, lock_portfolio


def dec(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Amounts must be finite")
    return result


def replay(events):
    cash = dec(0)
    contributed = dec(0)
    realized = dec(0)
    dividends = dec(0)
    fees = dec(0)
    lots = {}
    for event in events:
        d = event["data"]
        kind, symbol = d["type"], d.get("symbol", "")
        amount, fee = dec(d.get("amount", 0)), dec(d.get("fee", 0))
        quantity, price = dec(d.get("quantity", 0)), dec(d.get("price", 0))
        if min(amount, fee, quantity, price) < 0:
            raise ValueError("Amounts, prices and quantities cannot be negative")
        if kind == "contribution":
            cash += amount
            contributed += amount
        elif kind == "withdrawal":
            cash -= amount
            contributed -= amount
        elif kind == "dividend":
            cash += amount
            dividends += amount
        elif kind in ("fee", "tax"):
            cash -= amount
            fees += amount
        elif kind == "buy":
            if not symbol or quantity <= 0 or price <= 0:
                raise ValueError("Buy requires symbol, positive quantity and price")
            cash -= quantity * price + fee
            lots.setdefault(symbol, []).append(
                {
                    "quantity": quantity,
                    "price": price + fee / quantity,
                    "date": event["event_time"],
                }
            )
            fees += fee
        elif kind == "sell":
            if quantity <= 0 or price <= 0:
                raise ValueError("Sell requires positive quantity and price")
            owned = lots.get(symbol, [])
            if sum(x["quantity"] for x in owned) < quantity:
                raise ValueError("Cannot sell more than held")
            left = quantity
            cost = dec(0)
            for lot in owned:
                used = min(left, lot["quantity"])
                cost += used * lot["price"]
                lot["quantity"] -= used
                left -= used
            cash += quantity * price - fee
            realized += quantity * price - fee - cost
            fees += fee
        elif kind == "split":
            ratio = dec(d.get("ratio", 0))
            if ratio <= 0 or not lots.get(symbol):
                raise ValueError(
                    "Split requires a positive ratio and an existing holding"
                )
            for lot in lots[symbol]:
                lot["quantity"] *= ratio
                lot["price"] /= ratio
        else:
            raise ValueError(f"Unsupported ledger event: {kind}")
        if cash < 0:
            raise ValueError("Transaction would overdraw cash")
    holdings = []
    for symbol, owned in lots.items():
        active = [x for x in owned if x["quantity"] > 0]
        q = sum((x["quantity"] for x in active), dec(0))
        if q:
            cost = sum(x["quantity"] * x["price"] for x in active)
            holdings.append(
                {
                    "symbol": symbol,
                    "quantity": float(q),
                    "cost_basis": float(cost),
                    "average_price": float(cost / q),
                    "lots": [
                        dict(
                            quantity=float(x["quantity"]),
                            price=float(x["price"]),
                            date=x["date"],
                        )
                        for x in active
                    ],
                }
            )
    return dict(
        cash=float(cash),
        net_contributions=float(contributed),
        realized_pnl=float(realized),
        dividends=float(dividends),
        fees=float(fees),
        holdings=holdings,
    )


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
