"""Incremental daily-bar cache refresh. Exchange entitlement remains external."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .db import records, latest, stamp, now, append
from .market import ingest
from .broker import GrowwBroker, reconcile
from .config import settings


def candle_rows(symbol, response, cutoff=None):
    zone = ZoneInfo("Asia/Kolkata")
    cutoff = cutoff or now()
    if not isinstance(response, dict) or not isinstance(response.get("candles"), list):
        raise ValueError("Incomplete candle response")
    batch = []
    for candle in response["candles"]:
        if not isinstance(candle, (list, tuple)) or len(candle) < 6:
            raise ValueError("Malformed daily candle")
        value = candle[0]
        if type(value) in (int, float):
            ts = datetime.fromtimestamp(value, zone)
        elif isinstance(value, str):
            ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
            ts = ts.replace(tzinfo=zone) if ts.tzinfo is None else ts.astimezone(zone)
        else:
            raise ValueError("Invalid daily candle timestamp")
        ts = ts.replace(hour=16, minute=0, second=0, microsecond=0)
        if ts > cutoff:
            continue
        batch.append(
            dict(
                kind="price",
                key=symbol,
                event_time=stamp(ts),
                published_time=stamp(ts),
                effective_time=stamp(ts),
                source="Groww historical candles",
                data=dict(zip(("open", "high", "low", "close", "volume"), candle[1:6])),
            )
        )
    return batch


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
                batch = candle_rows(symbol, response, local_now)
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
        hours=1 if prior["data"].get("status") == "failed" else 12
    ):
        return
    broker = GrowwBroker()
    try:
        reconcile(session, broker)
    except Exception as exc:
        append(session, "broker_failure", "groww", {"error_type": type(exc).__name__})
    refresh_market(session, broker)


def _quote_to_price_row(symbol: str, quote: dict, ts_iso: str) -> dict | None:
    if not isinstance(quote, dict):
        return None
    ltp = quote.get("last_price") or quote.get("ltp")
    if not isinstance(ltp, (int, float)) or ltp <= 0:
        return None
    ohlc = quote.get("ohlc") if isinstance(quote.get("ohlc"), dict) else {}
    open_p = float(ohlc.get("open") or ltp)
    high_p = float(ohlc.get("high") or max(open_p, float(ltp)))
    low_p = float(ohlc.get("low") or min(open_p, float(ltp)))
    close_p = float(ltp)
    if min(open_p, high_p, low_p, close_p) <= 0:
        return None
    return {
        "kind": "price",
        "key": symbol,
        "event_time": ts_iso,
        "published_time": ts_iso,
        "effective_time": ts_iso,
        "source": "Groww live quote",
        "data": {
            "open": open_p,
            "high": max(high_p, open_p, close_p),
            "low": min(low_p, open_p, close_p),
            "close": close_p,
            "volume": float(quote.get("volume") or 0),
        },
    }


def detect_unrecorded_fills(session, orders: list[dict]) -> list[dict]:
    """Identify completed Groww orders not yet recorded in the local immutable ledger."""
    existing_refs = {r["key"] for r in records(session, "ledger")}
    instruments = {r["key"]: r for r in records(session, "instrument")}
    by_trading_sym = {
        r["data"].get("symbol", "").upper(): r["key"] for r in instruments.values()
    }
    fills = []
    for order in orders or []:
        if not isinstance(order, dict):
            continue
        status = str(order.get("order_status") or "").upper()
        if status not in ("COMPLETED", "EXECUTED"):
            continue
        oid = str(order.get("groww_order_id") or "").strip()
        if not oid:
            continue
        ref = f"groww-order:{oid}"
        if ref in existing_refs:
            continue
        tx_type = str(order.get("transaction_type") or order.get("order_side") or "").lower()
        if tx_type not in ("buy", "sell"):
            continue
        qty = float(order.get("filled_quantity") or order.get("quantity") or 0)
        price = float(order.get("average_fill_price") or order.get("price") or 0)
        if qty <= 0 or price <= 0:
            continue
        tsym = str(order.get("trading_symbol") or "").upper()
        exchange = str(order.get("exchange") or "NSE").upper()
        canon = by_trading_sym.get(tsym, f"{exchange}:{tsym}" if tsym else "")
        if not canon:
            continue
        ts_raw = order.get("created_at") or order.get("order_timestamp") or stamp()
        try:
            ts = stamp(ts_raw)
        except Exception:
            ts = stamp()
        fills.append(
            {
                "reference": ref,
                "order_id": oid,
                "type": tx_type,
                "symbol": canon,
                "quantity": qty,
                "price": price,
                "fee": 0.0,
                "amount": 0.0,
                "ratio": 1.0,
                "timestamp": ts,
            }
        )
    return fills


def sync_everything(session, broker=None) -> dict:
    """1-click Groww sync: live quotes + optional candles + reconcile + unrecorded fill detection."""
    broker = broker or GrowwBroker()
    ts_iso = stamp()

    # 1. Try live quotes for all active instruments (never fail sync if quote entitlement is missing).
    quotes_imported = 0
    quote_warnings = []
    instruments = [
        r for r in records(session, "instrument") if r["data"].get("status", "active") == "active"
    ]
    for inst in instruments:
        sym_name = inst["data"].get("symbol") or ""
        if not sym_name or sym_name.startswith("INE"):
            continue
        exchange = inst["data"].get("exchange") or "NSE"
        try:
            q = broker.get_quote(sym_name, exchange)
            row = _quote_to_price_row(inst["key"], q, ts_iso)
            if row:
                quotes_imported += len(ingest(session, [row]))
        except Exception as exc:
            quote_warnings.append(f"{inst['key']}: {type(exc).__name__}")

    # 2. Try incremental historical candles (graceful if account lacks historical data entitlement).
    candle_result = {"imported_or_cached": 0, "status": "skipped", "failures": []}
    try:
        candle_result = refresh_market(session, broker)
    except Exception as exc:
        candle_result = {
            "imported_or_cached": 0,
            "status": "unavailable",
            "failures": [{"error_type": type(exc).__name__}],
        }

    # 3. Always run full read-only reconciliation against Groww holdings/cash/orders/positions.
    sync_record = reconcile(session, broker)
    detected_fills = detect_unrecorded_fills(session, sync_record["data"].get("orders", []))

    return {
        "sync": sync_record,
        "quotes_imported": quotes_imported,
        "quote_warnings": quote_warnings,
        "candles": candle_result,
        "detected_fills": detected_fills,
        "data_entitlement_note": (
            "Groww Live/Historical Data API access was denied for this account; "
            "holdings, cash, and orders synced cleanly. Use NSE Bhavcopy CSV for multi-day price history."
            if quote_warnings and quotes_imported == 0
            else None
        ),
    }
