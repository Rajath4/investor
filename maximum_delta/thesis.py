"""Explicit numeric thesis conditions, evaluated only against fresh local facts."""

import operator
from .db import records, latest, append, stamp, digest

OPS = {"gt": operator.gt, "gte": operator.ge, "lt": operator.lt, "lte": operator.le}


def evaluate_rules(session, candidates):
    by_symbol = {c["symbol"]: c for c in candidates}
    rules = {r["key"]: r for r in records(session, "thesis_rule", cutoff=stamp())}
    results = []
    for symbol, row in rules.items():
        candidate = by_symbol.get(symbol)
        for i, rule in enumerate(row["data"]["rules"]):
            value = candidate["features"].get(rule["feature"]) if candidate else None
            known = (
                candidate is not None
                and not candidate["stale"]
                and type(value) in (int, float)
            )
            triggered = known and OPS[rule["operator"]](value, rule["threshold"])
            results.append(
                {
                    "symbol": symbol,
                    "rule_id": f"{row['id']}:{i}",
                    **rule,
                    "observed": value if known else None,
                    "status": "triggered"
                    if triggered
                    else "clear"
                    if known
                    else "unknown",
                    "data_timestamp": candidate["data_timestamp"]
                    if candidate
                    else None,
                    "source_ids": [row["id"]],
                }
            )
    return results


def monitor(session, candidates):
    results = evaluate_rules(session, candidates)
    for item in results:
        prior = latest(session, "thesis_check", item["rule_id"])
        # Only transitions create events, not every poll or daily price update.
        if prior and prior["data"]["status"] == item["status"]:
            continue
        append(session, "thesis_check", item["rule_id"], item)
        if item["status"] == "triggered":
            append(
                session,
                "event",
                item["symbol"],
                {
                    "type": "thesis_breaker",
                    "title": item["label"],
                    "rule_id": item["rule_id"],
                    "observed": item["observed"],
                    "threshold": item["threshold"],
                    "fingerprint": digest(item),
                },
                source="User-defined thesis condition evaluated against local sourced features",
            )
    return results


def ensure_owned_theses(session, state):
    for holding in state["holdings"]:
        symbol = holding["symbol"]
        if not latest(session, "thesis", symbol):
            append(
                session,
                "thesis",
                symbol,
                {
                    "status": "incomplete",
                    "created_at": stamp(),
                    "last_updated": stamp(),
                    "why_owned": "Recorded ownership; investment rationale has not yet been researched.",
                    "expected_value_creation": [],
                    "expected_horizon": None,
                    "supporting_claims": [],
                    "catalysts": [],
                    "risks": [],
                    "unknowns": ["Research is required for this existing holding."],
                    "conditions_to_add": [],
                    "conditions_to_hold": [],
                    "conditions_to_reduce": [],
                    "thesis_breakers": [],
                    "next_known_event": None,
                    "next_review": None,
                },
            )
