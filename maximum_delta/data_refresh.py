"""Incremental daily-bar cache refresh. Exchange entitlement remains external."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .db import records, latest, stamp, now, append
from .market import ingest
from .broker import GrowwBroker, reconcile
from .config import settings


def refresh_market(session, broker=None):
    broker = broker or GrowwBroker()
    instruments = {r["key"]: r for r in records(session, "instrument")}
    imported = 0
    failures = []
    local_now = now().astimezone(ZoneInfo("Asia/Kolkata"))
    for symbol, instrument in instruments.items():
        if instrument["data"].get("status", "active") != "active":
            continue
        last = latest(session, "price", symbol)
        start = (
            datetime.fromisoformat(last["event_time"]).astimezone(
                ZoneInfo("Asia/Kolkata")
            )
            - timedelta(days=1)
            if last
            else local_now - timedelta(days=1095)
        )
        cursor = start
        try:
            # Small windows respect daily-candle response limits and keep retries cheap.
            while cursor < local_now:
                end = min(cursor + timedelta(days=90), local_now)
                response = broker.get_historical_data(
                    instrument["data"]["symbol"],
                    instrument["data"]["exchange"],
                    cursor.strftime("%Y-%m-%d %H:%M:%S"),
                    end.strftime("%Y-%m-%d %H:%M:%S"),
                )
                if "candles" not in response:
                    raise ValueError("Incomplete candle response")
                batch = []
                for candle in response["candles"]:
                    ts = datetime.fromisoformat(candle[0])
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
                    ts = ts.replace(hour=16, minute=0, second=0, microsecond=0)
                    if ts > local_now:
                        continue  # Never treat an unfinished daily candle as final.
                    batch.append(
                        dict(
                            kind="price",
                            key=symbol,
                            event_time=stamp(ts),
                            published_time=stamp(ts),
                            effective_time=stamp(ts),
                            source="Groww historical candles",
                            data=dict(
                                zip(
                                    ("open", "high", "low", "close", "volume"),
                                    candle[1:6],
                                )
                            ),
                        )
                    )
                if batch:
                    imported += len(ingest(session, batch))
                cursor = end
        except Exception as exc:
            failures.append({"symbol": symbol, "error_type": type(exc).__name__})
    result = {
        "imported_or_cached": imported,
        "failures": failures,
        "symbols": len(instruments),
        "status": "failed" if failures else "complete",
    }
    append(session, "run", "market_refresh", result)
    return result


def scheduled_refresh(session):
    if not settings.groww_access_token:
        return
    prior = latest(session, "run", "market_refresh")
    if prior and now() - datetime.fromisoformat(prior["event_time"]) < timedelta(
        hours=12
    ):
        return
    broker = GrowwBroker()
    try:
        reconcile(session, broker)
    except Exception as exc:
        append(session, "broker_failure", "groww", {"error_type": type(exc).__name__})
    refresh_market(session, broker)
