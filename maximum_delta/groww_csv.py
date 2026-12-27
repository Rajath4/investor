"""Groww CSV importer (Tradebook, Holdings, Realized P&L) with dry-run preview.

Zero paid APIs: lets users drop exported Groww CSV files directly in the UI to
populate accurate FIFO tax lots, fees, and security master entries.
"""

import csv
from datetime import datetime, timezone
from io import StringIO
import re
from .db import latest, stamp
from .market import ingest
from .portfolio import add_transaction


def _norm(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", header.strip().lower()).strip("_")


def _parse_num(val, default=0.0) -> float:
    if val is None:
        return default
    cleaned = re.sub(r"[₹,\s]", "", str(val)).strip()
    if cleaned in ("", "-", "NA", "N/A"):
        return default
    return float(cleaned)


def _parse_dt(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return stamp()
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%d-%m-%Y",
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d %b %Y",
        "%d %b %Y %H:%M",
    ):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return stamp(s)


def detect_format(headers: list[str]) -> str:
    cols = {_norm(h) for h in headers}
    if {"execution_date_and_time", "type", "quantity", "value"} <= cols or (
        {"stock_name", "symbol", "type", "quantity"} <= cols
        and ("order_execution_time" in cols or "execution_date_and_time" in cols or "date" in cols)
    ):
        return "tradebook"
    if {"symbol", "trade_type", "quantity", "price"} <= cols or (
        {"trading_symbol", "transaction_type", "quantity", "price"} <= cols
    ):
        return "tradebook"
    if {"isin", "quantity", "average_buy_price"} <= cols or (
        {"stock_name", "isin", "quantity"} <= cols
    ):
        return "holdings"
    if {"stock_name", "quantity", "buy_date", "sell_date"} <= cols:
        return "capital_gains"
    return "unknown"


def _col(row: dict, *candidates: str, default=""):
    for name in candidates:
        if name in row and row[name] not in (None, ""):
            return row[name]
    return default


def parse_groww_csv(csv_text: str) -> dict:
    """Parse Groww CSV into normalized preview rows without mutating the DB."""
    if not csv_text or not csv_text.strip():
        raise ValueError("CSV content is empty")
    reader = csv.DictReader(StringIO(csv_text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("CSV header row is missing")
    fmt = detect_format(list(reader.fieldnames))
    if fmt == "unknown":
        raise ValueError(
            "Unrecognized Groww CSV format. Supported: Tradebook, Holdings, or Capital Gains export."
        )
    parsed_trades = []
    parsed_instruments = []
    warnings = []
    for idx, raw_row in enumerate(reader, start=1):
        row = {_norm(k): (v.strip() if isinstance(v, str) else v) for k, v in raw_row.items() if k}
        if not any(row.values()):
            continue
        raw_sym = _col(row, "symbol", "trading_symbol", "stock_symbol", "scrip_code")
        name = _col(row, "stock_name", "company_name", "security_name", default=raw_sym)
        if not raw_sym and name:
            raw_sym = re.sub(r"[^A-Z0-9]", "", name.upper())[:20]
        if not raw_sym:
            warnings.append(f"Row {idx}: missing symbol; skipped")
            continue
        exchange = (_col(row, "exchange", default="NSE") or "NSE").upper()
        if exchange not in ("NSE", "BSE"):
            exchange = "NSE"
        canon = raw_sym if ":" in raw_sym else f"{exchange}:{raw_sym.upper()}"
        isin = _col(row, "isin", default="").upper()
        if isin:
            parsed_instruments.append(
                {
                    "kind": "instrument",
                    "key": canon,
                    "source": "Groww CSV import",
                    "data": {
                        "isin": isin,
                        "symbol": raw_sym.upper().split(":")[-1],
                        "exchange": exchange,
                        "company_name": name or raw_sym,
                        "instrument_type": "equity",
                        "listing_date": "2000-01-01",
                        "sector": _col(row, "sector", default="Unknown"),
                    },
                }
            )
        if fmt == "tradebook":
            side = _col(row, "type", "trade_type", "transaction_type", "side").lower()
            if side in ("b", "buy"):
                side = "buy"
            elif side in ("s", "sell"):
                side = "sell"
            else:
                warnings.append(f"Row {idx}: unsupported side '{side}'; skipped")
                continue
            qty = _parse_num(_col(row, "quantity", "qty"))
            value = _parse_num(_col(row, "value", "trade_value"))
            price = _parse_num(_col(row, "price", "execution_price", "avg_price"))
            if price <= 0 and qty > 0 and value > 0:
                price = value / qty
            fee = _parse_num(_col(row, "fee", "charges", "brokerage", "total_charges"), 0.0)
            ts = _parse_dt(
                _col(row, "execution_date_and_time", "order_execution_time", "trade_date", "date")
            )
            order_id = _col(row, "order_id", "groww_order_id", "trade_id")
            ref = f"groww-csv:{order_id}" if order_id else f"groww-csv:{idx}:{canon}:{ts[:10]}:{side}:{qty}"
            if qty <= 0 or price <= 0:
                warnings.append(f"Row {idx}: non-positive quantity/price; skipped")
                continue
            parsed_trades.append(
                {
                    "reference": ref,
                    "type": side,
                    "symbol": canon,
                    "timestamp": ts,
                    "quantity": qty,
                    "price": price,
                    "fee": fee,
                    "amount": 0.0,
                    "ratio": 1.0,
                }
            )
        elif fmt == "holdings":
            qty = _parse_num(_col(row, "quantity", "qty"))
            avg_price = _parse_num(_col(row, "average_buy_price", "average_price", "buy_price"))
            if qty <= 0 or avg_price <= 0:
                continue
            parsed_trades.append(
                {
                    "reference": f"groww-holding:{canon}",
                    "type": "buy",
                    "symbol": canon,
                    "timestamp": _parse_dt(_col(row, "buy_date", "date")),
                    "quantity": qty,
                    "price": avg_price,
                    "fee": 0.0,
                    "amount": 0.0,
                    "ratio": 1.0,
                }
            )
        elif fmt == "capital_gains":
            qty = _parse_num(_col(row, "quantity", "qty"))
            buy_p = _parse_num(_col(row, "buy_price", "average_buy_price"))
            sell_p = _parse_num(_col(row, "sell_price", "average_sell_price"))
            if qty <= 0 or buy_p <= 0 or sell_p <= 0:
                continue
            buy_ts = _parse_dt(_col(row, "buy_date"))
            sell_ts = _parse_dt(_col(row, "sell_date"))
            parsed_trades.append(
                {
                    "reference": f"groww-cg:{idx}:buy:{canon}:{buy_ts[:10]}",
                    "type": "buy",
                    "symbol": canon,
                    "timestamp": buy_ts,
                    "quantity": qty,
                    "price": buy_p,
                    "fee": 0.0,
                    "amount": 0.0,
                    "ratio": 1.0,
                }
            )
            parsed_trades.append(
                {
                    "reference": f"groww-cg:{idx}:sell:{canon}:{sell_ts[:10]}",
                    "type": "sell",
                    "symbol": canon,
                    "timestamp": sell_ts,
                    "quantity": qty,
                    "price": sell_p,
                    "fee": _parse_num(_col(row, "charges", "fee"), 0.0),
                    "amount": 0.0,
                    "ratio": 1.0,
                }
            )
    parsed_trades.sort(key=lambda t: (t["timestamp"], 0 if t["type"] == "buy" else 1))
    return {
        "format": fmt,
        "instruments": parsed_instruments,
        "trades": parsed_trades,
        "warnings": warnings,
        "counts": {
            "instruments": len(parsed_instruments),
            "trades": len(parsed_trades),
        },
    }


def import_groww_csv(session, csv_text: str, dry_run: bool = True, auto_fund_opening: bool = False) -> dict:
    """Preview or commit parsed Groww CSV instruments and trades."""
    preview = parse_groww_csv(csv_text)
    if dry_run:
        return {"dry_run": True, "committed": 0, **preview}

    ts_now = stamp()
    new_instruments = []
    for inst in preview["instruments"]:
        if not latest(session, "instrument", inst["key"]):
            new_instruments.append(
                {
                    **inst,
                    "event_time": ts_now,
                    "published_time": ts_now,
                    "effective_time": ts_now,
                }
            )
    if new_instruments:
        ingest(session, new_instruments)

    pending_trades = [
        t for t in preview["trades"] if not latest(session, "ledger", t["reference"])
    ]
    # Optionally record opening contribution covering new buys only (idempotent on re-import).
    if auto_fund_opening and pending_trades:
        from .portfolio import portfolio

        state = portfolio(session)
        needed = sum(
            t["quantity"] * t["price"] + t["fee"]
            for t in pending_trades
            if t["type"] == "buy"
        )
        shortfall = needed - state["cash"]
        if shortfall > 0:
            earliest_ts = pending_trades[0]["timestamp"]
            fund_ts = datetime.fromisoformat(earliest_ts.replace("Z", "+00:00"))
            from datetime import timedelta

            fund_ref = f"groww-csv:auto-opening:{earliest_ts[:10]}"
            if not latest(session, "ledger", fund_ref):
                add_transaction(
                    session,
                    {
                        "reference": fund_ref,
                        "type": "contribution",
                        "symbol": "",
                        "timestamp": stamp(fund_ts - timedelta(seconds=1)),
                        "amount": round(shortfall, 2),
                        "quantity": 0.0,
                        "price": 0.0,
                        "fee": 0.0,
                        "ratio": 1.0,
                    },
                )

    committed = 0
    skipped = 0
    for trade in preview["trades"]:
        if latest(session, "ledger", trade["reference"]):
            skipped += 1
            continue
        add_transaction(session, trade)
        committed += 1

    return {
        "dry_run": False,
        "format": preview["format"],
        "instruments_added": len(new_instruments),
        "committed": committed,
        "skipped_duplicates": skipped,
        "warnings": preview["warnings"],
    }
