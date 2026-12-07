"""Exact-date TRI comparisons. Missing benchmark coverage stays unavailable."""

from .db import records, stamp
from .market import history

REQUIRED = ("NIFTY50TRI", "NIFTY500TRI", "NIFTYMIDCAP150TRI", "NIFTYSMALLCAP250TRI")


def comparisons(session, curve):
    keys = set(REQUIRED) | {
        r["key"] for r in records(session, "benchmark", cutoff=stamp())
    }
    results = []
    usable = [r for r in curve if r.get("growth_index") is not None]
    for key in sorted(keys):
        rows = history(session, key, kind="benchmark")
        # An ordinary price index must never be called a total-return benchmark.
        prices = {
            r["event_time"][:10]: r
            for r in rows
            if r["data"].get("is_total_return") is True
        }
        aligned = [
            (r, prices[r["date"][:10]]) for r in usable if r["date"][:10] in prices
        ]
        if len(aligned) < 2:
            results.append(
                dict(
                    symbol=key,
                    status="unavailable",
                    reason="Requires two matching portfolio valuation dates and explicitly identified TRI data.",
                )
            )
            continue
        first, last = aligned[0], aligned[-1]
        benchmark_return = last[1]["data"]["close"] / first[1]["data"]["close"] - 1
        portfolio_return = last[0]["growth_index"] / first[0]["growth_index"] - 1
        results.append(
            dict(
                symbol=key,
                status="available",
                start=first[0]["date"],
                end=last[0]["date"],
                observations=len(aligned),
                benchmark_return=benchmark_return,
                portfolio_return=portfolio_return,
                relative_return=portfolio_return - benchmark_return,
                source_ids=[first[1]["id"], last[1]["id"]],
            )
        )
    return results
