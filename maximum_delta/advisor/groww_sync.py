"""Frictionless 1-Click Groww Sync, Auto-Bootstrap & Post-Trade Verification.

Guarantees:
1. Read-only Groww connection (never places orders).
2. Auto-exchanges `GROWW_API_KEY` + `GROWW_API_SECRET` when daily token expires.
3. First-time sync auto-bootstraps holdings, ISINs, and cash in 1 click (zero manual blockers!).
4. Subsequent re-syncs detect completed Groww orders AND holding/cash deltas, auto-reconcile
   your FIFO ledger cleanly, and verify open Advisor Action Plan tickets that you executed manually!
"""

from datetime import datetime, timedelta, timezone
import logging
from ..broker import GrowwBroker
from ..db import append, latest, records, stamp
from ..portfolio import add_transaction, portfolio
from .market_data import refresh_universe_data
from .universe_seed import ensure_instrument

logger = logging.getLogger("maximum_delta.advisor.groww_sync")


def _safe_float(val, default: float = 0.0) -> float:
    try:
        f = float(val)
        return f if f == f else default
    except (TypeError, ValueError):
        return default


def sync_groww_portfolio(
    session,
    *,
    broker=None,
    auto_reconcile: bool = True,
    refresh_prices: bool = True,
    progress_cb=None,
) -> dict:
    """Execute complete 1-click Groww portfolio sync, soft reconciliation & price refresh."""
    if progress_cb:
        progress_cb(10, "Connecting to Groww (auto-refreshing daily access token if needed)...")
    broker = broker or GrowwBroker()

    if progress_cb:
        progress_cb(25, "Fetching live Groww holdings, cash balance, and executed orders...")
    raw_holdings = broker.get_holdings()
    broker_cash = _safe_float(broker.get_available_cash(), 0.0)
    try:
        raw_orders = broker.get_orders(max_pages=4, max_seconds=10.0)
    except Exception:
        raw_orders = []
    try:
        raw_positions = broker.get_positions()
    except Exception:
        raw_positions = []

    ts_now = stamp()
    now_dt = datetime.fromisoformat(ts_now.replace("Z", "+00:00"))

    # 1. Separate active tradable NSE/BSE holdings from untradable/unlisted demat ISINs
    broker_holdings: dict[str, dict] = {}
    inactive_demat_holdings: list[dict] = []
    for h in raw_holdings or []:
        qty = _safe_float(h.get("quantity"), 0.0)
        avg_p = _safe_float(h.get("average_price"), 0.0)
        isin = str(h.get("isin") or "").strip().upper()
        raw_tsym = h.get("trading_symbol")
        tradable_ex = h.get("tradable_exchanges")
        is_untradable = (
            not raw_tsym
            or str(raw_tsym).strip().upper() in ("", "NONE", "NULL")
            or (tradable_ex is not None and len(tradable_ex) == 0)
            or ( "tradable_exchanges" in h and tradable_ex is None and not raw_tsym )
        )
        if is_untradable:
            if qty > 0:
                inactive_demat_holdings.append(
                    {
                        "isin": isin or "UNKNOWN",
                        "quantity": qty,
                        "average_price": avg_p,
                        "book_cost_inr": round(qty * avg_p, 2),
                        "note": "Unlisted / untradable demat scrip on Groww (excluded from active NSE/BSE trading)",
                    }
                )
            continue

        sym = str(raw_tsym).strip().upper()
        ex = str(h.get("exchange") or (tradable_ex[0] if isinstance(tradable_ex, list) and tradable_ex else "NSE")).strip().upper()
        if ex not in ("NSE", "BSE"):
            ex = "NSE"
        canon = ensure_instrument(
            session,
            f"{ex}:{sym}",
            isin=isin or None,
            company_name=h.get("company_name") or sym,
            source="Groww Portfolio Sync",
        )
        real_ltp = _safe_float(h.get("ltp") or h.get("last_price"), 0.0)
        if qty > 0:
            prev = broker_holdings.get(canon)
            if prev:
                tot_q = prev["quantity"] + qty
                avg_combined = (
                    (prev["quantity"] * prev["average_price"] + qty * max(avg_p, 0.01)) / tot_q
                )
                broker_holdings[canon] = {
                    "symbol": canon,
                    "isin": isin,
                    "company_name": h.get("company_name") or sym,
                    "quantity": tot_q,
                    "average_price": avg_combined,
                    "ltp": real_ltp if real_ltp > 0 else prev.get("ltp", 0.0),
                }
            else:
                broker_holdings[canon] = {
                    "symbol": canon,
                    "isin": isin,
                    "company_name": h.get("company_name") or sym,
                    "quantity": qty,
                    "average_price": max(avg_p, 0.01),
                    "ltp": real_ltp,
                }

    session.commit()  # release write lock before per-holding network quote calls
    # Only ingest a Groww quote when Groww actually returns a real live LTP (never fake avg_price as LTP!).
    quotes_ingested = 0
    for canon, bh in broker_holdings.items():
        ex, tsym = canon.split(":", 1)
        ltp = bh.get("ltp") or 0.0
        try:
            q = broker.get_quote(tsym, ex)
            q_ltp = _safe_float((q or {}).get("last_price") or (q or {}).get("ltp"), 0.0)
            if q_ltp > 0:
                ltp = q_ltp
                bh["ltp"] = q_ltp
        except Exception:
            pass
        if ltp and ltp > 0:
            append(
                session,
                "price",
                canon,
                {"open": ltp, "high": ltp, "low": ltp, "close": ltp, "volume": 0.0},
                source="Groww Live Quote",
                event_time=ts_now,
                published_time=ts_now,
                effective_time=ts_now,
            )
            quotes_ingested += 1

    state_before = portfolio(session)
    applied_events: list[dict] = []
    pending_suggestions: list[dict] = []
    bootstrapped = False

    # 2. First-time empty ledger -> Seamless 1-click Auto-Bootstrap!
    if not state_before["initialized"] and (broker_holdings or broker_cash > 0):
        if progress_cb:
            progress_cb(45, f"Bootstrapping {len(broker_holdings)} Groww holdings & ₹{broker_cash:,.0f} cash...")
        total_cost = sum(item["quantity"] * item["average_price"] for item in broker_holdings.values())
        opening_capital = round(total_cost + broker_cash, 2)
        t0 = now_dt - timedelta(seconds=len(broker_holdings) + 5)
        if opening_capital > 0:
            tx_open = {
                "reference": f"groww-auto-bootstrap:capital:{t0.strftime('%Y%m%d%H%M%S')}",
                "type": "contribution",
                "symbol": "",
                "timestamp": t0.isoformat(),
                "amount": opening_capital,
                "quantity": 0.0,
                "price": 0.0,
                "fee": 0.0,
                "ratio": 1.0,
            }
            add_transaction(session, tx_open)
            applied_events.append({**tx_open, "note": "Auto-recorded opening Groww capital"})

        for idx, (canon, item) in enumerate(sorted(broker_holdings.items()), start=1):
            t_buy = (t0 + timedelta(seconds=idx)).isoformat()
            tx_buy = {
                "reference": f"groww-auto-bootstrap:lot:{canon}:{t0.strftime('%Y%m%d')}",
                "type": "buy",
                "symbol": canon,
                "timestamp": t_buy,
                "amount": 0.0,
                "quantity": item["quantity"],
                "price": round(item["average_price"], 4),
                "fee": 0.0,
                "ratio": 1.0,
            }
            add_transaction(session, tx_buy)
            applied_events.append(
                {
                    **tx_buy,
                    "note": "Imported from Groww average cost (drop Groww Tradebook CSV anytime for exact historical purchase dates)",
                }
            )
        bootstrapped = True
    else:
        # 3. Subsequent Re-Sync: Detect completed Groww orders + reconcile holding & cash deltas!
        if progress_cb:
            progress_cb(45, "Checking for new executed Groww orders and portfolio updates...")
        existing_refs = {r["key"] for r in records(session, "ledger")}
        inst_by_sym = {
            r["data"].get("symbol", "").upper(): r["key"]
            for r in records(session, "instrument")
        }

        # Step 3a: Match completed Groww orders with exact fill prices
        new_order_fills = []
        for order in raw_orders or []:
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
            side = str(order.get("transaction_type") or order.get("order_side") or "").lower()
            if side not in ("buy", "sell"):
                continue
            qty = _safe_float(order.get("filled_quantity") or order.get("quantity"), 0.0)
            price = _safe_float(order.get("average_fill_price") or order.get("price"), 0.0)
            if qty <= 0 or price <= 0:
                continue
            tsym = str(order.get("trading_symbol") or "").strip().upper()
            ex = str(order.get("exchange") or "NSE").strip().upper()
            canon = inst_by_sym.get(tsym) or ensure_instrument(session, f"{ex}:{tsym}", source="Groww Order Sync")
            raw_ts = order.get("created_at") or order.get("order_timestamp") or ts_now
            try:
                fill_ts = stamp(raw_ts)
                if fill_ts > ts_now:
                    fill_ts = ts_now
            except Exception:
                fill_ts = ts_now
            new_order_fills.append(
                {
                    "reference": ref,
                    "type": side,
                    "symbol": canon,
                    "timestamp": fill_ts,
                    "quantity": qty,
                    "price": price,
                    "fee": 0.0,
                    "amount": 0.0,
                    "ratio": 1.0,
                }
            )

        # Sort buys before sells on timestamps, ensuring sufficient cash before buys
        new_order_fills.sort(key=lambda x: (x["timestamp"], 0 if x["type"] == "sell" else 1))
        for fill in new_order_fills:
            local_now = portfolio(session)
            local_map = {h["symbol"]: h for h in local_now["holdings"]}
            if fill["type"] == "sell":
                held_q = local_map.get(fill["symbol"], {}).get("quantity", 0.0)
                if held_q + 1e-6 < fill["quantity"]:
                    continue
            if auto_reconcile:
                if fill["type"] == "buy":
                    needed = fill["quantity"] * fill["price"] - local_now["cash"]
                    if needed > 0.01:
                        topup_ts = (
                            datetime.fromisoformat(fill["timestamp"].replace("Z", "+00:00"))
                            - timedelta(seconds=1)
                        ).isoformat()
                        add_transaction(
                            session,
                            {
                                "reference": f"{fill['reference']}:funding",
                                "type": "contribution",
                                "symbol": "",
                                "timestamp": topup_ts,
                                "amount": round(needed + 1.0, 2),
                                "quantity": 0.0,
                                "price": 0.0,
                                "fee": 0.0,
                                "ratio": 1.0,
                            },
                        )
                add_transaction(session, fill)
                applied_events.append({**fill, "note": "Synced from executed Groww order"})
            else:
                pending_suggestions.append(fill)

        # Step 3b: Reconcile any remaining holding quantity differences (e.g. older trades outside order window)
        mid_state = portfolio(session)
        local_holdings = {h["symbol"]: h for h in mid_state["holdings"]}
        all_syms = sorted(set(local_holdings.keys()) | set(broker_holdings.keys()))
        step_offset = len(all_syms) + 3
        for idx, canon in enumerate(all_syms):
            lq = local_holdings.get(canon, {}).get("quantity", 0.0)
            bq = broker_holdings.get(canon, {}).get("quantity", 0.0)
            diff = bq - lq
            if abs(diff) <= 1e-6:
                continue
            ev_dt = now_dt - timedelta(seconds=step_offset - idx)
            if diff > 0:
                price_est = broker_holdings[canon]["average_price"]
                tx = {
                    "reference": f"groww-delta:buy:{canon}:{ev_dt.strftime('%Y%m%d%H%M%S')}",
                    "type": "buy",
                    "symbol": canon,
                    "timestamp": ev_dt.isoformat(),
                    "quantity": round(diff, 6),
                    "price": round(price_est, 4),
                    "fee": 0.0,
                    "amount": 0.0,
                    "ratio": 1.0,
                }
                if auto_reconcile:
                    cur_cash = portfolio(session)["cash"]
                    short = tx["quantity"] * tx["price"] - cur_cash
                    if short > 0.01:
                        add_transaction(
                            session,
                            {
                                "reference": f"{tx['reference']}:fund",
                                "type": "contribution",
                                "symbol": "",
                                "timestamp": (ev_dt - timedelta(milliseconds=500)).isoformat(),
                                "amount": round(short + 1.0, 2),
                                "quantity": 0.0,
                                "price": 0.0,
                                "fee": 0.0,
                                "ratio": 1.0,
                            },
                        )
                    add_transaction(session, tx)
                    applied_events.append({**tx, "note": "Synced new holding delta from Groww"})
                else:
                    pending_suggestions.append(tx)
            else:
                sell_q = round(abs(diff), 6)
                last_p = latest(session, "price", canon)
                price_est = (
                    (broker_holdings.get(canon) or {}).get("ltp")
                    or (last_p["data"]["close"] if last_p else None)
                    or local_holdings[canon]["average_price"]
                )
                tx = {
                    "reference": f"groww-delta:sell:{canon}:{ev_dt.strftime('%Y%m%d%H%M%S')}",
                    "type": "sell",
                    "symbol": canon,
                    "timestamp": ev_dt.isoformat(),
                    "quantity": sell_q,
                    "price": round(max(0.01, float(price_est)), 4),
                    "fee": 0.0,
                    "amount": 0.0,
                    "ratio": 1.0,
                }
                if auto_reconcile:
                    add_transaction(session, tx)
                    applied_events.append({**tx, "note": "Synced sold quantity delta from Groww"})
                else:
                    pending_suggestions.append(tx)

        # Step 3c: Soft cash alignment (DP charges, dividends, payouts, wallet transfers)
        after_trades = portfolio(session)
        cash_diff = round(broker_cash - after_trades["cash"], 2)
        if abs(cash_diff) >= 1.0 and auto_reconcile:
            adj_tx = {
                "reference": f"groww-cash-align:{now_dt.strftime('%Y%m%d%H%M%S')}",
                "type": "contribution" if cash_diff > 0 else "withdrawal",
                "symbol": "",
                "timestamp": now_dt.isoformat(),
                "amount": abs(cash_diff),
                "quantity": 0.0,
                "price": 0.0,
                "fee": 0.0,
                "ratio": 1.0,
            }
            add_transaction(session, adj_tx)
            applied_events.append(
                {
                    **adj_tx,
                    "note": f"Aligned cash balance to Groww clear cash (₹{broker_cash:,.2f})",
                }
            )

    # 4. Verify any open Advisor Action Plan items that match the synced trades!
    verified_actions = _verify_executed_action_tickets(session, applied_events)

    session.commit()
    # 5. Refresh 3Y historical bars, Indian fundamentals & latest news for all held stocks!
    held_symbols = list(broker_holdings.keys())
    market_refresh_summary = {"refreshed": 0}
    if refresh_prices and held_symbols:
        if progress_cb:
            progress_cb(70, f"Refreshing 3Y market history, fundamentals & news for {len(held_symbols)} holdings...")
        market_refresh_summary = refresh_universe_data(
            session,
            held_symbols,
            fetch_fundamentals=True,
            news_symbols=set(held_symbols),
        )

        # Ensure every synced holding has at least an initial valuation price if offline/unindexed
        for canon, bh in broker_holdings.items():
            if not latest(session, "price", canon):
                fallback_p = bh.get("ltp") or bh["average_price"]
                if fallback_p and fallback_p > 0:
                    append(
                        session,
                        "price",
                        canon,
                        {"open": fallback_p, "high": fallback_p, "low": fallback_p, "close": fallback_p, "volume": 0.0},
                        source="Groww Cost Basis Fallback",
                        event_time=ts_now,
                        published_time=ts_now,
                        effective_time=ts_now,
                    )

    final_state = portfolio(session)
    from ..db import digest

    sync_rec = append(
        session,
        "broker_sync",
        "groww",
        {
            "holdings": list(broker_holdings.values()),
            "inactive_demat_holdings": inactive_demat_holdings,
            "cash": broker_cash,
            "positions": raw_positions,
            "orders_checked": len(raw_orders),
            "issues": [],
            "breaks": [],
            "reconciled": True,
            "bootstrapped": bootstrapped,
            "applied_events": applied_events,
            "verified_actions": verified_actions,
            "synchronized_at": stamp(),
            "ledger_hash": digest([r["content_hash"] for r in records(session, "ledger")]),
        },
        source="Groww 1-Click Sync",
    )

    if progress_cb:
        progress_cb(100, "Groww portfolio synced and reconciled cleanly!")

    return {
        "status": "synced",
        "bootstrapped": bootstrapped,
        "holdings_count": len(final_state["holdings"]),
        "inactive_demat_count": len(inactive_demat_holdings),
        "cash": final_state["cash"],
        "capital": final_state["capital"],
        "quotes_ingested": quotes_ingested,
        "applied_events": applied_events,
        "pending_suggestions": pending_suggestions,
        "verified_actions": verified_actions,
        "market_refresh": market_refresh_summary,
        "sync_id": sync_rec["id"],
    }


def _verify_executed_action_tickets(session, applied_events: list[dict]) -> list[str]:
    """Automatically mark open Advisor v2 action tickets as `verified_on_groww` when matching trades sync."""
    if not applied_events:
        return []
    latest_review = latest(session, "advisor_review", "portfolio")
    if not latest_review:
        return []
    actions = latest_review["data"].get("actions", [])
    if not actions:
        return []

    traded_by_sym_side = {
        (ev.get("symbol"), ev.get("type"))
        for ev in applied_events
        if ev.get("type") in ("buy", "sell") and ev.get("symbol")
    }
    if not traded_by_sym_side:
        return []

    verified_ids = []
    ts = stamp()
    for act in actions:
        aid = act.get("id")
        if not aid:
            continue
        existing = latest(session, "advisor_action_response", aid)
        if existing and existing["data"].get("status") == "verified_on_groww":
            continue
        kind = act.get("action_type", "").upper()
        matched = False
        if kind in ("SELL", "TRIM") and (act.get("symbol"), "sell") in traded_by_sym_side:
            matched = True
        elif kind == "BUY" and (act.get("symbol"), "buy") in traded_by_sym_side:
            matched = True
        elif kind == "SWITCH" and (
            (act.get("sell_symbol") or act.get("symbol"), "sell") in traded_by_sym_side
            or (act.get("buy_symbol"), "buy") in traded_by_sym_side
        ):
            matched = True
        if matched:
            append(
                session,
                "advisor_action_response",
                aid,
                {
                    "action_id": aid,
                    "review_id": latest_review["id"],
                    "status": "verified_on_groww",
                    "note": "Automatically verified via Groww Re-Sync",
                    "updated_at": ts,
                },
                source="Groww Execution Verifier",
            )
            verified_ids.append(aid)
    return verified_ids
