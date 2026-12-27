"""Read-only broker boundary with hot-reloadable token manager & structured breaks.

This module deliberately exposes NO order placement.
"""

from datetime import datetime, timedelta, timezone
import math
import os
from pathlib import Path
import threading
import time
from typing import Protocol
from zoneinfo import ZoneInfo
from .config import settings
from .db import append, stamp, lock_portfolio, digest, records
from .portfolio import portfolio

_TOKEN_LOCK = threading.RLock()
_RUNTIME_TOKEN: dict = {"token": "", "expires_at": ""}


def next_groww_expiry_iso(from_dt: datetime | None = None) -> str:
    """Groww daily access tokens typically expire at 06:00 IST the next morning."""
    ist = ZoneInfo("Asia/Kolkata")
    now_ist = (from_dt or datetime.now(timezone.utc)).astimezone(ist)
    exp = now_ist.replace(hour=6, minute=0, second=0, microsecond=0)
    if exp <= now_ist:
        exp += timedelta(days=1)
    return exp.astimezone(timezone.utc).isoformat()


def _auto_exchange_token_if_configured() -> tuple[str, str]:
    """If GROWW_API_KEY and GROWW_API_SECRET are set, exchange for a fresh daily access token."""
    from dotenv import dotenv_values

    local = dotenv_values(".env")
    api_key = os.environ.get("GROWW_API_KEY") or local.get("GROWW_API_KEY") or ""
    api_secret = os.environ.get("GROWW_API_SECRET") or local.get("GROWW_API_SECRET") or ""
    if not api_key or not api_secret:
        return "", ""
    from growwapi import GrowwAPI

    exchanged = GrowwAPI.get_access_token(api_key=api_key, secret=api_secret)
    if isinstance(exchanged, dict):
        exchanged = exchanged.get("token") or exchanged.get("access_token") or ""
    if not isinstance(exchanged, str) or not exchanged.strip() or exchanged == api_key:
        return "", ""
    exp = next_groww_expiry_iso()
    set_groww_token(exchanged.strip(), expires_at=exp, persist=True)
    return exchanged.strip(), exp


def active_groww_token() -> tuple[str, str]:
    """Return (token, expires_at_iso) preferring runtime hot-reloaded token."""
    with _TOKEN_LOCK:
        if _RUNTIME_TOKEN["token"]:
            return _RUNTIME_TOKEN["token"], _RUNTIME_TOKEN["expires_at"]
    return settings.groww_access_token, getattr(settings, "groww_token_expires_at", "")


def token_status() -> dict:
    tok, exp = active_groww_token()
    configured = bool(tok)
    expired = False
    remaining_minutes = None
    if configured and exp:
        try:
            exp_dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
            delta = (exp_dt - datetime.now(timezone.utc)).total_seconds()
            remaining_minutes = max(0, int(delta // 60))
            expired = delta <= 0
        except ValueError:
            pass
    return {
        "configured": configured,
        "expires_at": exp or None,
        "expired": expired,
        "remaining_minutes": remaining_minutes,
        "storage": _secret_storage_mode(),
    }


def _secret_storage_mode() -> str:
    try:
        import keyring  # noqa: F401

        return "os_keyring"
    except Exception:
        return "env_0600"


def set_groww_token(token: str, expires_at: str | None = None, persist: bool = True) -> dict:
    """Hot-reload Groww access token into memory and persist securely (keyring or 0o600 .env)."""
    cleaned = (token or "").strip()
    if not cleaned:
        raise ValueError("Token cannot be empty")
    exp = stamp(expires_at) if expires_at else next_groww_expiry_iso()
    with _TOKEN_LOCK:
        _RUNTIME_TOKEN["token"] = cleaned
        _RUNTIME_TOKEN["expires_at"] = exp
    settings.groww_access_token = cleaned
    settings.groww_token_expires_at = exp
    if persist:
        _persist_token(cleaned, exp)
    return token_status()


def _persist_token(token: str, expires_at: str):
    try:
        import keyring

        keyring.set_password("maximum_delta", "groww_access_token", token)
        keyring.set_password("maximum_delta", "groww_token_expires_at", expires_at)
        return
    except Exception:
        pass
    env_path = Path(".env")
    lines = env_path.read_text().splitlines() if env_path.exists() else []
    updates = {
        "GROWW_ACCESS_TOKEN": token,
        "GROWW_TOKEN_EXPIRES_AT": expires_at,
    }
    found = set()
    new_lines = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in updates:
            new_lines.append(f"{key}={updates[key]}")
            found.add(key)
        else:
            new_lines.append(line)
    for k, v in updates.items():
        if k not in found:
            new_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(new_lines) + "\n")
    try:
        os.chmod(env_path, 0o600)
    except OSError:
        pass


class Broker(Protocol):
    def get_holdings(self) -> list[dict]: ...
    def get_positions(self) -> list[dict]: ...
    def get_orders(self) -> list[dict]: ...
    def get_available_cash(self) -> float: ...
    def get_quote(self, symbol: str, exchange: str) -> dict: ...
    def get_historical_data(
        self, symbol: str, exchange: str, start: str, end: str
    ) -> dict: ...


class GrowwBroker:
    def __init__(self, token=None, client=None):
        if client:
            self.client = client
        else:
            tok, exp = active_groww_token()
            # Auto-exchange if missing, expired, or mistakenly set to the 25-year API key JWT.
            from dotenv import dotenv_values

            api_key = os.environ.get("GROWW_API_KEY") or dotenv_values(".env").get("GROWW_API_KEY") or ""
            is_expired = False
            if exp:
                try:
                    is_expired = datetime.fromisoformat(exp.replace("Z", "+00:00")) <= datetime.now(timezone.utc)
                except ValueError:
                    is_expired = False
            if not token and (not tok or is_expired or (api_key and tok == api_key)):
                new_tok, _ = _auto_exchange_token_if_configured()
                if new_tok:
                    tok = new_tok
            token = token or tok
            if not token:
                raise ValueError("Configure GROWW_ACCESS_TOKEN (or GROWW_API_KEY + GROWW_API_SECRET) in Settings or .env before syncing")
            from growwapi import GrowwAPI

            self.client = GrowwAPI(token)

    def get_holdings(self):
        response = self.client.get_holdings_for_user(timeout=10)
        if not isinstance(response, dict) or "holdings" not in response:
            raise ValueError("Groww did not return a complete holdings response")
        return response["holdings"]

    def get_positions(self):
        response = self.client.get_positions_for_user(timeout=10)
        if "positions" not in response:
            raise ValueError("Groww position response is incomplete")
        return response["positions"]

    def get_orders(self, max_pages: int = 10, max_seconds: float = 15.0):
        orders = []
        seen = set()
        deadline = time.monotonic() + max_seconds
        for segment in ("CASH", "FNO"):
            for page in range(max_pages):
                if time.monotonic() > deadline:
                    raise ValueError("Groww order sync timed out; retry when API is responsive")
                response = self.client.get_order_list(
                    segment=segment, page=page, page_size=25, timeout=min(10, max(1, deadline - time.monotonic()))
                )
                if not isinstance(response, dict) or not isinstance(
                    response.get("order_list"), list
                ):
                    raise ValueError("Groww order response is incomplete")
                batch = response["order_list"]
                for order in batch:
                    identity = order.get("groww_order_id")
                    if not identity or identity in seen:
                        raise ValueError(
                            "Groww order pagination is incomplete or duplicated"
                        )
                    seen.add(identity)
                orders.extend(batch)
                if len(batch) < 25:
                    break
            else:
                raise ValueError("Groww order pagination exceeded its safety limit")
        return orders

    def get_available_cash(self):
        response = self.client.get_available_margin_details(timeout=10)
        clear = float(response["clear_cash"])
        available = float(response["equity_margin_details"]["cnc_balance_available"])
        if not all(math.isfinite(value) and value >= 0 for value in (clear, available)):
            raise ValueError("Invalid broker cash or delivery buying power")
        cash = min(clear, available)
        if not math.isfinite(cash) or cash < 0:
            raise ValueError("Negative broker cash; resolve margin obligations first")
        return cash

    def get_quote(self, symbol, exchange="NSE"):
        return self.client.get_quote(
            exchange=exchange, segment="CASH", trading_symbol=symbol, timeout=10
        )

    def get_historical_data(self, symbol, exchange, start, end):
        return self.client.get_historical_candles(
            exchange=exchange,
            segment="CASH",
            groww_symbol=f"{exchange}-{symbol}",
            start_time=start,
            end_time=end,
            candle_interval="1day",
            timeout=20,
        )


def build_bootstrap_draft(session, broker) -> dict:
    """Fetch current Groww holdings + cash and produce an editable draft opening ledger."""
    holdings = broker.get_holdings()
    cash = broker.get_available_cash()
    canonical = {r["data"]["isin"]: r["key"] for r in records(session, "instrument")}
    instruments = []
    draft_trades = []
    ts = stamp()
    for h in holdings:
        isin = (h.get("isin") or "").upper()
        sym = (h.get("trading_symbol") or isin or "UNKNOWN").upper()
        exchange = (h.get("exchange") or "NSE").upper()
        if exchange not in ("NSE", "BSE"):
            exchange = "NSE"
        canon = canonical.get(isin, f"{exchange}:{sym}")
        if isin not in canonical:
            instruments.append(
                {
                    "key": canon,
                    "isin": isin,
                    "symbol": sym,
                    "exchange": exchange,
                    "company_name": h.get("company_name") or sym,
                    "instrument_type": "equity",
                    "listing_date": "2000-01-01",
                }
            )
        qty = float(h["quantity"])
        avg_p = float(h["average_price"])
        if qty > 0 and avg_p > 0:
            draft_trades.append(
                {
                    "reference": f"groww-bootstrap:{canon}",
                    "type": "buy",
                    "symbol": canon,
                    "quantity": qty,
                    "price": avg_p,
                    "fee": 0.0,
                    "timestamp": ts,
                    "note": "Adjust acquisition date to actual purchase date for exact STCG/LTCG tax.",
                }
            )
    total_cost = sum(t["quantity"] * t["price"] for t in draft_trades)
    return {
        "cash": cash,
        "estimated_opening_contribution": round(total_cost + cash, 2),
        "new_instruments": instruments,
        "draft_trades": draft_trades,
    }


def reconcile(session, broker):
    holdings = broker.get_holdings()
    positions = broker.get_positions()
    orders = broker.get_orders()
    cash = broker.get_available_cash()
    if (
        not isinstance(holdings, list)
        or not isinstance(positions, list)
        or not isinstance(orders, list)
        or not math.isfinite(cash)
        or cash < 0
    ):
        raise ValueError("Invalid broker snapshot")
    for item in holdings:
        for field in (
            "quantity",
            "average_price",
            "pledge_quantity",
            "demat_locked_quantity",
            "groww_locked_quantity",
            "repledge_quantity",
            "t1_quantity",
        ):
            value = float(
                item[field]
                if field in ("quantity", "average_price")
                else item.get(field, 0)
            )
            if not math.isfinite(value) or value < 0:
                raise ValueError("Invalid broker holding " + field)
    for position in positions:
        if "quantity" not in position or not math.isfinite(float(position["quantity"])):
            raise ValueError("Invalid broker position quantity")
    lock_portfolio(session)
    state = portfolio(session)
    local = {h["symbol"]: h for h in state["holdings"]}
    canonical = {r["data"]["isin"]: r["key"] for r in records(session, "instrument")}
    normalized = []
    issues = []
    breaks = []
    terminal = {"REJECTED", "FAILED", "CANCELLED", "COMPLETED", "EXECUTED"}
    for order in orders:
        if not isinstance(order, dict):
            raise ValueError("Invalid broker order")
        if order.get("order_status") not in terminal:
            msg = "Broker has pending or unsettled orders; resolve them before allocation"
            issues.append(msg)
            breaks.append(
                {
                    "code": "pending_order",
                    "symbol": order.get("trading_symbol", ""),
                    "field": "order_status",
                    "local": None,
                    "broker": order.get("order_status"),
                    "severity": "blocker",
                    "suggested_fix": "Wait for settlement or cancel open order in Groww, then sync again.",
                }
            )
            break
    lock_fields = (
        "pledge_quantity",
        "demat_locked_quantity",
        "groww_locked_quantity",
        "repledge_quantity",
        "t1_quantity",
    )
    for holding in holdings:
        nonzero = [f for f in lock_fields if float(holding.get(f, 0)) > 0]
        if nonzero:
            label_sym = holding.get("trading_symbol") or holding.get("isin") or "UNKNOWN"
            msg = (
                f"{label_sym}: locked, pledged or unsettled holdings require reconciliation"
            )
            issues.append(msg)
            for f in nonzero:
                breaks.append(
                    {
                        "code": "locked_or_unsettled",
                        "symbol": label_sym,
                        "field": f,
                        "local": 0,
                        "broker": float(holding.get(f, 0)),
                        "severity": "warning",
                        "suggested_fix": f"Resolve {f} before selling or allocating {label_sym}.",
                    }
                )
        key = canonical.get(holding["isin"])
        if not key:
            label_sym = holding.get("trading_symbol") or holding["isin"]
            issues.append(f"Import security master for ISIN {holding['isin']}")
            breaks.append(
                {
                    "code": "missing_instrument",
                    "symbol": label_sym,
                    "field": "isin",
                    "local": None,
                    "broker": holding["isin"],
                    "severity": "blocker",
                    "suggested_fix": "Run Groww Bootstrap or import security master metadata.",
                }
            )
            key = label_sym
        normalized.append(
            dict(
                symbol=key,
                quantity=float(holding["quantity"]),
                average_price=float(holding["average_price"]),
            )
        )
    broker_map = {h["symbol"]: h for h in normalized}
    if len(broker_map) != len(normalized):
        raise ValueError("Duplicate broker holdings require explicit reconciliation")
    for key in local.keys() | broker_map.keys():
        lq = local.get(key, {}).get("quantity", 0)
        bq = broker_map.get(key, {}).get("quantity", 0)
        if abs(lq - bq) > 1e-6:
            issues.append(
                f"{key}: quantity differs; import actual transactions with dates and costs"
            )
            breaks.append(
                {
                    "code": "quantity_mismatch",
                    "symbol": key,
                    "field": "quantity",
                    "local": lq,
                    "broker": bq,
                    "severity": "blocker",
                    "suggested_fix": "Import Groww Tradebook CSV or record missing buy/sell/split transaction.",
                }
            )
    if abs(state["cash"] - cash) > 0.01:
        issues.append("Cash differs; reconcile actual cash flows and unsettled trades")
        breaks.append(
            {
                "code": "cash_mismatch",
                "symbol": "",
                "field": "cash",
                "local": state["cash"],
                "broker": cash,
                "severity": "blocker",
                "suggested_fix": "Record missing contribution, withdrawal, dividend, or fee transaction.",
            }
        )
    if any(float(p.get("quantity", 0)) != 0 for p in positions):
        issues.append(
            "Broker reports open positions; reconcile positions and delivery settlement before allocation"
        )
        breaks.append(
            {
                "code": "open_position",
                "symbol": "",
                "field": "positions",
                "local": 0,
                "broker": len([p for p in positions if float(p.get("quantity", 0)) != 0]),
                "severity": "blocker",
                "suggested_fix": "Wait for intraday/delivery settlement or record fills.",
            }
        )
    return append(
        session,
        "broker_sync",
        "groww",
        dict(
            holdings=normalized,
            cash=cash,
            positions=positions,
            orders=orders,
            issues=issues,
            breaks=breaks,
            reconciled=not issues,
            synchronized_at=stamp(),
            ledger_hash=digest([r["content_hash"] for r in records(session, "ledger")]),
        ),
        source="Groww API",
    )
