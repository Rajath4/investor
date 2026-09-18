"""Version-aware corporate actions and point-in-time split-adjusted signals."""

from copy import deepcopy
from .db import records, stamp


def action_identity(row):
    d = row["data"]
    return (row["key"], d.get("action_id") or (d["type"], row["effective_time"]))


def actions(session, symbol=None, cutoff=None, strict=False):
    visible = {}
    for row in records(session, "corporate_action", symbol, cutoff or stamp(), strict):
        identity = action_identity(row)
        previous = visible.get(identity)
        if not previous or (
            row["revision"],
            row["published_time"],
            row["ingested_time"],
        ) > (
            previous["revision"],
            previous["published_time"],
            previous["ingested_time"],
        ):
            visible[identity] = row
    return sorted(
        visible.values(),
        key=lambda r: (r["effective_time"], r["data"]["type"] != "split", r["id"]),
    )


def adjusted_history(session, symbol, cutoff=None, strict=False):
    from .market import history

    cutoff = cutoff or stamp()
    rows = deepcopy(history(session, symbol, cutoff, strict))
    for action in actions(session, symbol, cutoff, strict):
        if action["data"]["type"] != "split":
            continue
        for row in rows:
            if row["event_time"] < action["effective_time"]:
                for field in ("open", "high", "low", "close"):
                    row["data"][field] /= action["data"]["ratio"]
                row["data"]["volume"] *= action["data"]["ratio"]
    return rows


def total_return(session, symbol, start, end, start_price, end_price):
    quantity, cash = 1.0, 0.0
    for action in actions(session, symbol, end):
        if action["effective_time"] <= start:
            continue
        d = action["data"]
        if d["type"] == "split":
            quantity *= d["ratio"]
        elif d["type"] == "dividend":
            cash += quantity * d["amount_per_share"]
        elif d["type"] == "delisting":
            cash += quantity * d["recovery_price"]
            quantity = 0
    return (quantity * end_price + cash) / start_price - 1
