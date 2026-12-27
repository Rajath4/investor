"""Deterministic What-If & Stress-Test Simulator (zero LLM calls, <50ms)."""

from .config import settings
from .db import now
from .fees import trade_charges
from .lots import simulate_sale_tax
from .policy import active_policy
from .portfolio import portfolio
from .quant import universe
from .risk import drawdown_state, etf_overlap_xray, governor


def run_simulation(
    session,
    market_shock: float = 0.0,
    sector_shocks: dict[str, float] | None = None,
    symbol_shocks: dict[str, float] | None = None,
    proposed_trades: list[dict] | None = None,
) -> dict:
    """Apply shocks and/or hypothetical manual trades to current portfolio state."""
    sector_shocks = sector_shocks or {}
    symbol_shocks = symbol_shocks or {}
    proposed_trades = proposed_trades or []

    state = portfolio(session)
    candidates = universe(session)
    by_sym = {c["symbol"]: c for c in candidates}
    policy = active_policy(session)
    dd_before = drawdown_state(session, policy)

    holdings_sim = []
    cash_sim = float(state["cash"])
    total_fees = 0.0
    total_tax = 0.0
    trade_details = []

    by_holding = {h["symbol"]: dict(h) for h in state["holdings"]}

    # 1. Execute hypothetical trades at current market price.
    for pt in proposed_trades:
        sym = pt["symbol"].upper()
        side = pt["side"].lower()
        qty = float(pt["quantity"])
        if qty <= 0 or side not in ("buy", "sell"):
            continue
        price = float(
            pt.get("price")
            or by_holding.get(sym, {}).get("current_price")
            or by_sym.get(sym, {}).get("features", {}).get("price")
            or 0
        )
        if price <= 0:
            continue
        notional = qty * price
        adv = by_sym.get(sym, {}).get("features", {}).get("average_traded_value")
        charges = trade_charges(side, notional, quantity=qty, adv=adv, config=settings)
        fee = charges["total"]
        tax = 0.0
        if side == "sell" and sym in by_holding:
            qty = min(qty, float(by_holding[sym]["quantity"]))
            notional = qty * price
            tax = simulate_sale_tax(
                by_holding[sym]["lots"], qty, price, now(), config=settings
            )
            by_holding[sym]["quantity"] = float(by_holding[sym]["quantity"]) - qty
            cash_sim += notional - fee - tax
        elif side == "buy":
            cash_sim -= notional + fee
            if sym in by_holding:
                by_holding[sym]["quantity"] = float(by_holding[sym]["quantity"]) + qty
                by_holding[sym]["cost_basis"] = float(by_holding[sym]["cost_basis"]) + notional + fee
            else:
                by_holding[sym] = {
                    "symbol": sym,
                    "quantity": qty,
                    "current_price": price,
                    "cost_basis": notional + fee,
                    "average_price": price + fee / qty,
                    "market_value": notional,
                    "lots": [{"quantity": qty, "price": price + fee / qty, "date": now().isoformat()}],
                }
        total_fees += fee
        total_tax += tax
        trade_details.append(
            {
                "symbol": sym,
                "side": side,
                "quantity": qty,
                "price": price,
                "notional": notional,
                "charge_breakdown": charges,
                "estimated_tax": tax,
            }
        )

    # 2. Apply market/sector/symbol price shocks.
    val_after = cash_sim
    for sym, h in by_holding.items():
        if h["quantity"] <= 1e-8:
            continue
        base_p = float(h.get("current_price") or h.get("average_price") or 0)
        sec = by_sym.get(sym, {}).get("sector") or "Unknown"
        shock = float(symbol_shocks.get(sym, sector_shocks.get(sec, market_shock)))
        shocked_p = max(0.0, base_p * (1.0 + shock))
        mv = h["quantity"] * shocked_p
        val_after += mv
        holdings_sim.append(
            {
                **h,
                "shock_pct": shock,
                "shocked_price": shocked_p,
                "market_value": mv,
            }
        )

    capital_before = state.get("capital") or 0
    capital_after = val_after
    base_dd = dd_before.get("drawdown") or 0.0
    if capital_before > 0:
        shock_loss = max(0.0, (capital_before - capital_after) / capital_before)
        projected_dd = min(1.0, 1.0 - (1.0 - base_dd) * (capital_after / capital_before))
    else:
        shock_loss = 0.0
        projected_dd = base_dd

    gov_after = governor(policy, projected_dd)
    sim_state = {"capital": capital_after, "cash": cash_sim, "holdings": holdings_sim}
    xray = etf_overlap_xray(sim_state, candidates)

    return {
        "capital_before": capital_before,
        "capital_after": capital_after,
        "delta": capital_after - capital_before,
        "delta_pct": ((capital_after - capital_before) / capital_before) if capital_before > 0 else None,
        "cash_after": cash_sim,
        "drawdown_before": base_dd,
        "drawdown_after": projected_dd,
        "shock_loss_pct": shock_loss,
        "governor_before": dd_before["governor"],
        "governor_after": gov_after,
        "estimated_fees": total_fees,
        "estimated_tax": total_tax,
        "trade_details": trade_details,
        "holdings_after": holdings_sim,
        "xray": xray,
    }
