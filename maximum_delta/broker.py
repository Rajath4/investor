"""Read-only broker boundary. This module deliberately exposes no order placement."""

from typing import Protocol
import math
from .config import settings
from .db import append, stamp, lock_portfolio, digest
from .portfolio import portfolio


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
            token = token or settings.groww_access_token
            if not token:
                raise ValueError("Configure GROWW_ACCESS_TOKEN in .env before syncing")
            from growwapi import GrowwAPI

            self.client = GrowwAPI(token)

    def get_holdings(self):
        response = self.client.get_holdings_for_user(timeout=10)
        if not isinstance(response, dict) or "holdings" not in response:
            raise ValueError("Groww did not return a complete holdings response")
        return response["holdings"]

    def get_positions(self):
        response = self.client.get_positions_for_user()
        if "positions" not in response:
            raise ValueError("Groww position response is incomplete")
        return response["positions"]

    def get_orders(self):
        return self.client.get_order_list(segment="CASH")

    def get_available_cash(self):
        response = self.client.get_available_margin_details()
        # Never count collateral or leverage as entrusted cash.
        cash = float(response["clear_cash"])
        if not math.isfinite(cash) or cash < 0:
            raise ValueError("Negative broker cash; resolve margin obligations first")
        return cash

    def get_quote(self, symbol, exchange="NSE"):
        return self.client.get_quote(
            exchange=exchange, segment="CASH", trading_symbol=symbol
        )

    def get_historical_data(self, symbol, exchange, start, end):
        return self.client.get_historical_candles(
            exchange=exchange,
            segment="CASH",
            groww_symbol=f"{exchange}-{symbol}",
            start_time=start,
            end_time=end,
            candle_interval="1day",
        )


def reconcile(session, broker):
    # Fetch everything before persisting. An incomplete fetch never replaces known state.
    holdings = broker.get_holdings()
    positions = broker.get_positions()
    cash = broker.get_available_cash()
    if (
        not isinstance(holdings, list)
        or not isinstance(positions, list)
        or not math.isfinite(cash)
        or cash < 0
    ):
        raise ValueError("Invalid broker snapshot")
    for item in holdings:
        for field in ("quantity", "average_price"):
            value = float(item[field])
            if not math.isfinite(value) or value < 0:
                raise ValueError("Invalid broker holding " + field)
    for position in positions:
        if "quantity" not in position or not math.isfinite(float(position["quantity"])):
            raise ValueError("Invalid broker position quantity")
    lock_portfolio(session)
    state = portfolio(session)
    local = {h["symbol"]: h for h in state["holdings"]}
    from .db import records

    canonical = {r["data"]["isin"]: r["key"] for r in records(session, "instrument")}
    normalized = []
    issues = []
    for holding in holdings:
        key = canonical.get(holding["isin"])
        if not key:
            issues.append(f"Import security master for ISIN {holding['isin']}")
            key = holding["trading_symbol"]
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
        if (
            abs(
                local.get(key, {}).get("quantity", 0)
                - broker_map.get(key, {}).get("quantity", 0)
            )
            > 1e-6
        ):
            issues.append(
                f"{key}: quantity differs; import actual transactions with dates and costs"
            )
    if abs(state["cash"] - cash) > 0.01:
        issues.append("Cash differs; reconcile actual cash flows and unsettled trades")
    if any(float(p.get("quantity", 0)) != 0 for p in positions):
        issues.append(
            "Broker reports open positions; reconcile positions and delivery settlement before allocation"
        )
    return append(
        session,
        "broker_sync",
        "groww",
        dict(
            holdings=normalized,
            cash=cash,
            positions=positions,
            issues=issues,
            reconciled=not issues,
            synchronized_at=stamp(),
            ledger_hash=digest([r["content_hash"] for r in records(session, "ledger")]),
        ),
        source="Groww API",
    )
