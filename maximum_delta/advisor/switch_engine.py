"""3-Year After-Tax Compounding Switch Engine & 60-Day LTCG Cliff Guard.

Core Investor Rules:
- High-risk, high-conviction compounding (prefers < 10 best ideas, zero rigid min/max stock quotas).
- Unrestricted asset choice: NSE/BSE equities, strategic ETFs (Gold/Silver/Nasdaq/Index), or tactical cash.
- Hold-First Anti-Churn Discipline:
  1. Sell on merit immediately if a holding's business thesis is BROKEN or permanent-loss risk is HIGH.
  2. Otherwise, only SWITCH a healthy holding if a challenger's 3-Year Net After-Tax Terminal Wealth
     beats holding the incumbent by the user's Long-Term Preference Hurdle (default +4.5%/yr) AFTER
     paying exact FIFO STCG/LTCG tax + itemized Groww delivery charges + slippage.
  3. LTCG Cliff Guard: If a profitable lot crosses the 365-day LTCG cliff within <= 60 days and saves
     meaningful tax without urgent thesis danger, emit `WAIT_FOR_LTCG` instead of premature selling.
"""

from datetime import datetime, timedelta, timezone
import math
from types import SimpleNamespace
from uuid import uuid4

from ..fees import trade_charges
from ..lots import anniversary, parse_utc, simulate_sale_tax
from .settings_store import AdvisorSettings, horizon_spec


def _tax_cfg(cfg: AdvisorSettings):
    return SimpleNamespace(
        stcg_rate=cfg.stcg_rate,
        ltcg_rate=cfg.ltcg_rate,
        cess_rate=cfg.cess_rate,
        surcharge_rate=0.0,
    )


def _exit_lt_rate(equity_tax_qualified: bool, cfg: AdvisorSettings) -> float:
    base = cfg.ltcg_rate if equity_tax_qualified else cfg.stcg_rate
    return float(base * (1.0 + cfg.cess_rate))


def _horizon_checkpoints(horizon_key: str, years: float) -> list[tuple[str, float]]:
    if horizon_key == "3M":
        return [("Now", 0.0), ("1M", 1.0 / 12.0), ("2M", 2.0 / 12.0), ("3M", 0.25)]
    if horizon_key == "6M":
        return [("Now", 0.0), ("2M", 2.0 / 12.0), ("4M", 4.0 / 12.0), ("6M", 0.5)]
    if horizon_key == "1Y":
        return [("Now", 0.0), ("3M", 0.25), ("6M", 0.5), ("9M", 0.75), ("1Y", 1.0)]
    if horizon_key == "3Y":
        return [("Now", 0.0), ("Y1", 1.0), ("Y2", 2.0), ("Y3", 3.0)]
    return [("Now", 0.0)] + [(f"Y{t}", float(t)) for t in range(1, max(1, int(round(years))) + 1)]


def _exit_tax_rate_for_new(
    equity_tax_qualified: bool, holding_years: float, cfg: AdvisorSettings
) -> tuple[float, str]:
    mult = 1.0 + cfg.cess_rate
    if not equity_tax_qualified:
        return float(cfg.stcg_rate * mult), "STCG/Slab"
    if holding_years < 1.0:
        return float(cfg.stcg_rate * mult), "STCG"
    return float(cfg.ltcg_rate * mult), "LTCG"


def _exit_tax_rate_for_incumbent(
    lots: list[dict],
    sell_qty: float,
    equity_tax_qualified: bool,
    horizon_cal_days: int,
    cfg: AdvisorSettings,
    as_of: datetime,
) -> tuple[float, str]:
    mult = 1.0 + cfg.cess_rate
    if not equity_tax_qualified:
        return float(cfg.stcg_rate * mult), "STCG/Slab"
    st_rate = float(cfg.stcg_rate * mult)
    lt_rate = float(cfg.ltcg_rate * mult)
    exit_dt = as_of + timedelta(days=horizon_cal_days)
    rem = float(sell_qty)
    lt_qty = 0.0
    tot_qty = 0.0
    for lot in lots or []:
        used = min(rem, float(lot.get("quantity", 0.0)))
        if used <= 0:
            continue
        acq = parse_utc(lot["date"])
        if exit_dt > anniversary(acq):
            lt_qty += used
        tot_qty += used
        rem -= used
        if rem <= 1e-8:
            break
    if tot_qty <= 0:
        if horizon_cal_days >= 365:
            return lt_rate, "LTCG"
        return st_rate, "STCG"
    lt_share = lt_qty / tot_qty
    rate = lt_share * lt_rate + (1.0 - lt_share) * st_rate
    if lt_share >= 0.99:
        label = "LTCG"
    elif lt_share <= 0.01:
        label = "STCG"
    else:
        label = "Mixed STCG/LTCG"
    return float(rate), label


def inspect_lot_ltcg_cliff(
    lots: list[dict],
    sell_qty: float,
    current_price: float,
    cfg: AdvisorSettings,
    as_of: datetime | None = None,
) -> dict:
    """Check whether FIFO lots being sold are within `ltcg_cliff_guard_days` of turning LTCG."""
    today = as_of or datetime.now(timezone.utc)
    rem = float(sell_qty)
    mult = 1.0 + cfg.cess_rate
    near_cliff_days: int | None = None
    unlock_date_iso: str | None = None
    tax_saved = 0.0
    near_qty = 0.0

    for lot in lots:
        used = min(rem, float(lot["quantity"]))
        if used <= 0:
            continue
        acq = parse_utc(lot["date"])
        anniv = anniversary(acq)
        is_lt = today > anniv
        gain = (current_price - float(lot["price"])) * used
        if not is_lt and gain > 0:
            days_left = max(1, (anniv - today).days)
            if days_left <= cfg.ltcg_cliff_guard_days:
                st_tax = gain * cfg.stcg_rate * mult
                lt_tax = gain * cfg.ltcg_rate * mult
                saved = max(0.0, st_tax - lt_tax)
                tax_saved += saved
                near_qty += used
                if near_cliff_days is None or days_left > near_cliff_days:
                    near_cliff_days = days_left
                    unlock_date_iso = anniv.strftime("%Y-%m-%d")
        rem -= used
        if rem <= 1e-8:
            break

    return {
        "near_cliff": bool(near_cliff_days is not None and tax_saved >= 500.0),
        "days_to_ltcg": near_cliff_days,
        "unlock_date": unlock_date_iso,
        "near_cliff_quantity": round(near_qty, 4),
        "tax_saved_if_wait": round(tax_saved, 2),
    }


def compare_hold_vs_switch(
    *,
    holding: dict | None,
    cash_amount: float | None = None,
    incumbent_profile: dict | None,
    incumbent_dossier: dict | None,
    challenger_profile: dict,
    challenger_dossier: dict,
    tax_summary: dict,
    cfg: AdvisorSettings,
    sell_fraction: float = 1.0,
) -> dict:
    """Exact After-Tax Terminal Wealth comparison over the configured window: Hold Incumbent (or Cash) vs Buy Challenger."""
    now_dt = datetime.now(timezone.utc)
    spec = horizon_spec(cfg)
    horizon_key = spec["key"]
    horizon_label = spec["label"]
    horizon_title = spec["title"]
    cal_days = int(spec["calendar_days"])
    years = float(spec["years"])
    checkpoints = _horizon_checkpoints(horizon_key, years)

    chal_price = float(challenger_profile["price"])
    chal_adv = float(challenger_profile.get("features", {}).get("average_traded_value") or 5e7)
    chal_eq_qual = bool(challenger_profile.get("equity_tax_qualified", True))
    r_new = float(challenger_dossier.get("base_3y_cagr", challenger_profile["base_3y_cagr"]))
    tau_new_T, new_tax_label = _exit_tax_rate_for_new(chal_eq_qual, years, cfg)

    # Mode 1: Deploying Idle Cash into Challenger
    if holding is None:
        gross_val = max(0.0, float(cash_amount or 0.0))
        est_buy_fee_rate = 0.0025
        buy_qty = math.floor(gross_val / (chal_price * (1.0 + est_buy_fee_rate))) if chal_price > 0 else 0
        buy_notional = buy_qty * chal_price
        buy_charges = trade_charges("buy", buy_notional, quantity=buy_qty, adv=chal_adv)
        while buy_qty > 0 and (buy_notional + buy_charges["total"]) > gross_val + 0.01:
            buy_qty -= 1
            buy_notional = buy_qty * chal_price
            buy_charges = trade_charges("buy", buy_notional, quantity=buy_qty, adv=chal_adv)
        residual = max(0.0, gross_val - buy_notional - buy_charges["total"])

        # Idle cash baseline (~3.5% bank/savings after-tax equivalent)
        r_cash = 0.035
        curve = []
        for label, t in checkpoints:
            tau_t, _ = _exit_tax_rate_for_new(chal_eq_qual, t, cfg)
            w_hold = round(gross_val * ((1.0 + r_cash) ** t), 2)
            gross_new_t = buy_notional * ((1.0 + r_new) ** t) + residual * ((1.0 + r_cash) ** t)
            gain_new_t = max(0.0, buy_notional * (((1.0 + r_new) ** t) - 1.0))
            w_new = round(gross_new_t - (tau_t * gain_new_t if t > 0 else 0.0), 2)
            curve.append({"year": label, "hold_inr": w_hold, "switch_inr": w_new})

        w_hold_T = curve[-1]["hold_inr"]
        w_new_T = curve[-1]["switch_inr"]
        net_adv = round(w_new_T - w_hold_T, 2)
        clears = bool(buy_qty > 0 and r_new >= cfg.min_deploy_expected_cagr and w_new_T > w_hold_T)
        return {
            "mode": "deploy_cash",
            "incumbent_symbol": "CASH",
            "challenger_symbol": challenger_profile["symbol"],
            "horizon_key": horizon_key,
            "horizon_label": horizon_label,
            "horizon_title": horizon_title,
            "horizon_years": years,
            "challenger_exit_tax_type": new_tax_label,
            "incumbent_exit_tax_type": "Cash",
            "capital_evaluated_inr": round(gross_val, 2),
            "sell_quantity": 0,
            "sell_price": 0.0,
            "immediate_tax_inr": 0.0,
            "sell_charges_inr": 0.0,
            "buy_charges_inr": round(buy_charges["total"], 2),
            "buy_charge_breakdown": buy_charges,
            "total_friction_inr": round(buy_charges["total"], 2),
            "friction_drag_pct": round(buy_charges["total"] / gross_val, 4) if gross_val > 0 else 0.0,
            "buy_quantity": buy_qty,
            "buy_price": chal_price,
            "buy_notional_inr": round(buy_notional, 2),
            "residual_cash_inr": round(residual, 2),
            "incumbent_3y_cagr": r_cash,
            "challenger_3y_cagr": r_new,
            "terminal_hold_after_tax_inr": w_hold_T,
            "terminal_switch_after_tax_inr": w_new_T,
            "net_advantage_inr": net_adv,
            "net_3y_advantage_inr": net_adv,
            "breakeven_cagr_required": round(r_cash + 0.005, 4),
            "hurdle_cagr_required": round(cfg.min_deploy_expected_cagr, 4),
            "clears_hurdle": clears,
            "ltcg_cliff": {"near_cliff": False},
            "wealth_curve": curve,
        }

    # Mode 2: Holding vs Challenger Switch
    sell_price = float(holding.get("current_price") or (incumbent_profile or {}).get("price") or holding["average_price"])
    total_qty = float(holding["quantity"])
    sell_qty = max(1, math.floor(total_qty * sell_fraction)) if total_qty >= 1 else total_qty
    gross_proceeds = sell_qty * sell_price
    cost_slice = float(holding["cost_basis"]) * (sell_qty / total_qty) if total_qty > 0 else 0.0
    inc_adv = float((incumbent_profile or {}).get("features", {}).get("average_traded_value") or 5e7)
    inc_eq_qual = bool((incumbent_profile or {}).get("equity_tax_qualified", True))

    sell_charges = trade_charges("sell", gross_proceeds, quantity=sell_qty, adv=inc_adv)
    realized_fy = (tax_summary or {}).get("realized") or {}
    exemption_rem = float(realized_fy.get("exemption_remaining_after", cfg.ltcg_exemption_inr))
    immediate_tax = simulate_sale_tax(
        holding.get("lots", []),
        sell_qty,
        sell_price,
        now_dt,
        exemption=exemption_rem,
        config=_tax_cfg(cfg),
        existing_fy=realized_fy if realized_fy else None,
    )
    cliff = inspect_lot_ltcg_cliff(holding.get("lots", []), sell_qty, sell_price, cfg, as_of=now_dt)

    net_after_sell = max(0.0, gross_proceeds - sell_charges["total"] - immediate_tax)
    buy_qty = math.floor(net_after_sell / (chal_price * 1.0025)) if chal_price > 0 else 0
    buy_notional = buy_qty * chal_price
    buy_charges = trade_charges("buy", buy_notional, quantity=buy_qty, adv=chal_adv)
    while buy_qty > 0 and (buy_notional + buy_charges["total"]) > net_after_sell + 0.01:
        buy_qty -= 1
        buy_notional = buy_qty * chal_price
        buy_charges = trade_charges("buy", buy_notional, quantity=buy_qty, adv=chal_adv)
    residual = max(0.0, net_after_sell - buy_notional - buy_charges["total"])
    total_friction = sell_charges["total"] + buy_charges["total"] + immediate_tax

    r_hold = float((incumbent_dossier or {}).get("base_3y_cagr", (incumbent_profile or {}).get("base_3y_cagr", 0.12)))
    _, hold_tax_label = _exit_tax_rate_for_incumbent(
        holding.get("lots", []), sell_qty, inc_eq_qual, cal_days, cfg, now_dt
    )

    curve = []
    for label, t in checkpoints:
        if t == 0.0:
            w_hold_t = round(gross_proceeds, 2)
            w_sw_t = round(buy_notional + residual, 2)
        else:
            tau_hold_t, _ = _exit_tax_rate_for_incumbent(
                holding.get("lots", []), sell_qty, inc_eq_qual, int(round(t * 365)), cfg, now_dt
            )
            tau_new_t, _ = _exit_tax_rate_for_new(chal_eq_qual, t, cfg)
            v_hold_t = gross_proceeds * ((1.0 + r_hold) ** t)
            gain_hold_t = max(0.0, v_hold_t - cost_slice)
            w_hold_t = round(v_hold_t - tau_hold_t * gain_hold_t, 2)
            v_sw_t = buy_notional * ((1.0 + r_new) ** t) + residual * ((1.035) ** t)
            gain_sw_t = max(0.0, buy_notional * (((1.0 + r_new) ** t) - 1.0))
            w_sw_t = round(v_sw_t - tau_new_t * gain_sw_t, 2)
        curve.append({"year": label, "hold_inr": w_hold_t, "switch_inr": w_sw_t})

    w_hold_T = curve[-1]["hold_inr"]
    w_switch_T = curve[-1]["switch_inr"]
    net_adv = round(w_switch_T - w_hold_T, 2)

    # Solve exact breakeven challenger CAGR and inertia-hurdle CAGR
    def _terminal_switch_for_rate(rate: float) -> float:
        if buy_notional <= 0:
            return residual
        vt = buy_notional * ((1.0 + rate) ** years) + residual * ((1.035) ** years)
        gt = max(0.0, buy_notional * (((1.0 + rate) ** years) - 1.0))
        return vt - tau_new_T * gt

    def _solve_rate(target_wealth: float) -> float:
        if buy_notional <= 0:
            return 0.99
        lo, hi = -0.25, (5.0 if years < 1.0 else 0.80)
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            if _terminal_switch_for_rate(mid) < target_wealth:
                lo = mid
            else:
                hi = mid
        return round(0.5 * (lo + hi), 4)

    hurdle_target_wealth = w_hold_T * ((1.0 + cfg.long_term_hurdle_cagr) ** years)
    breakeven_cagr = _solve_rate(w_hold_T)
    hurdle_cagr = _solve_rate(hurdle_target_wealth)

    inc_broken = (incumbent_dossier or {}).get("thesis_status") == "broken" or (
        (incumbent_dossier or {}).get("permanent_loss_risk") == "high"
    )
    clears_hurdle = bool(
        buy_qty > 0
        and r_new >= cfg.min_deploy_expected_cagr
        and (w_switch_T >= hurdle_target_wealth or (inc_broken and w_switch_T > w_hold_T))
    )

    return {
        "mode": "switch_holding",
        "incumbent_symbol": holding["symbol"],
        "challenger_symbol": challenger_profile["symbol"],
        "horizon_key": horizon_key,
        "horizon_label": horizon_label,
        "horizon_title": horizon_title,
        "horizon_years": years,
        "challenger_exit_tax_type": new_tax_label,
        "incumbent_exit_tax_type": hold_tax_label,
        "capital_evaluated_inr": round(gross_proceeds, 2),
        "sell_quantity": sell_qty,
        "sell_price": sell_price,
        "immediate_tax_inr": round(immediate_tax, 2),
        "sell_charges_inr": round(sell_charges["total"], 2),
        "sell_charge_breakdown": sell_charges,
        "buy_charges_inr": round(buy_charges["total"], 2),
        "buy_charge_breakdown": buy_charges,
        "total_friction_inr": round(total_friction, 2),
        "friction_drag_pct": round(total_friction / gross_proceeds, 4) if gross_proceeds > 0 else 0.0,
        "buy_quantity": buy_qty,
        "buy_price": chal_price,
        "buy_notional_inr": round(buy_notional, 2),
        "residual_cash_inr": round(residual, 2),
        "incumbent_3y_cagr": r_hold,
        "challenger_3y_cagr": r_new,
        "terminal_hold_after_tax_inr": w_hold_T,
        "terminal_switch_after_tax_inr": w_switch_T,
        "hurdle_target_wealth_inr": round(hurdle_target_wealth, 2),
        "net_advantage_inr": net_adv,
        "net_3y_advantage_inr": net_adv,
        "breakeven_cagr_required": breakeven_cagr,
        "hurdle_cagr_required": hurdle_cagr,
        "clears_hurdle": clears_hurdle,
        "incumbent_broken": inc_broken,
        "ltcg_cliff": cliff,
        "wealth_curve": curve,
    }


def build_portfolio_action_plan(
    *,
    portfolio_state: dict,
    profiles_by_sym: dict[str, dict],
    dossiers: dict[str, dict],
    challengers: list[dict],
    tax_summary: dict,
    cfg: AdvisorSettings,
) -> dict:
    """Evaluate every holding and cash balance to produce crystal-clear investor Action Tickets."""
    spec = horizon_spec(cfg)
    h_key = spec["key"]
    h_label = spec["label"]
    h_title = spec["title"]
    h_cal_days = int(spec["calendar_days"])

    capital = float(portfolio_state.get("capital") or portfolio_state.get("cash") or 0.0)
    available_cash = float(portfolio_state.get("cash") or 0.0)
    holdings = list(portfolio_state.get("holdings") or [])
    held_syms = {h["symbol"] for h in holdings}

    # Rank unowned challengers (equities & ETFs) by risk-adjusted expected 3Y CAGR + conviction
    ranked_challengers = []
    for c in challengers:
        sym = c["symbol"]
        if sym in held_syms:
            continue
        if not cfg.allow_etfs_and_cash and c.get("instrument_type") == "etf":
            continue
        dos = dossiers.get(sym) or {}
        status = dos.get("thesis_status", "watch")
        loss_risk = dos.get("permanent_loss_risk", c["forensic"]["ruin_risk"])
        if status == "broken" or loss_risk == "high":
            continue
        cagr = float(dos.get("base_3y_cagr", c["base_3y_cagr"]))
        conv = float(dos.get("conviction", 6.5))
        ranked_challengers.append((cagr + (conv - 6.0) * 0.008, c, dos))
    ranked_challengers.sort(key=lambda x: x[0], reverse=True)

    used_challengers: set[str] = set()
    actions: list[dict] = []
    holding_verdicts: list[dict] = []
    churn_and_tax_saved_inr = 0.0
    freed_cash_inr = 0.0
    active_stock_count = len(holdings)

    def _next_best_challenger():
        for _, c_prof, c_dos in ranked_challengers:
            if c_prof["symbol"] not in used_challengers:
                return c_prof, c_dos
        return None, None

    # 1. Evaluate every existing holding (Hold-First unless Broken or Clear 3Y After-Tax Upgrade)
    # Sort weakest holdings first so the #1 challenger replaces the weakest holding if warranted.
    holdings_sorted = sorted(
        holdings,
        key=lambda h: float((dossiers.get(h["symbol"]) or {}).get("base_3y_cagr", 0.12)),
    )

    for h in holdings_sorted:
        sym = h["symbol"]
        prof = profiles_by_sym.get(sym, {"symbol": sym, "price": h.get("current_price") or h["average_price"], "base_3y_cagr": 0.10, "equity_tax_qualified": True, "features": {}})
        dos = dossiers.get(sym, {})
        status = dos.get("thesis_status", "watch")
        loss_risk = dos.get("permanent_loss_risk", "low")
        conv = float(dos.get("conviction", 6.5))
        cagr = float(dos.get("base_3y_cagr", prof.get("base_3y_cagr", 0.12)))
        mkt_val = float(h.get("market_value") or (h["quantity"] * prof["price"]))
        weight = (mkt_val / capital) if capital > 0 else 0.0

        now_dt = datetime.now(timezone.utc)
        realized_fy = (tax_summary or {}).get("realized") or {}
        exemption_rem = float(realized_fy.get("exemption_remaining_after", cfg.ltcg_exemption_inr))
        full_sell_tax = simulate_sale_tax(
            h.get("lots", []),
            h["quantity"],
            prof["price"],
            now_dt,
            exemption=exemption_rem,
            config=_tax_cfg(cfg),
            existing_fy=realized_fy if realized_fy else None,
        )
        full_sell_fee = trade_charges("sell", mkt_val, quantity=h["quantity"])["total"]
        cliff = inspect_lot_ltcg_cliff(h.get("lots", []), h["quantity"], prof["price"], cfg, as_of=now_dt)

        best_c_prof, best_c_dos = _next_best_challenger()

        # Path 1A: Broken Thesis or High Ruin Risk -> Exit on Merit!
        if status == "broken" or loss_risk == "high":
            if best_c_prof and float(best_c_dos.get("base_3y_cagr", 0)) >= cfg.min_deploy_expected_cagr:
                comp = compare_hold_vs_switch(
                    holding=h,
                    incumbent_profile=prof,
                    incumbent_dossier=dos,
                    challenger_profile=best_c_prof,
                    challenger_dossier=best_c_dos,
                    tax_summary=tax_summary,
                    cfg=cfg,
                )
                if comp["buy_quantity"] > 0:
                    used_challengers.add(best_c_prof["symbol"])
                    actions.append(
                        {
                            "id": f"act-{uuid4().hex[:10]}",
                            "action_type": "SWITCH",
                            "priority": 1,
                            "symbol": sym,
                            "sell_symbol": sym,
                            "sell_company_name": prof.get("company_name", sym),
                            "buy_symbol": best_c_prof["symbol"],
                            "buy_company_name": best_c_prof["company_name"],
                            "sell_quantity": comp["sell_quantity"],
                            "sell_price": comp["sell_price"],
                            "buy_quantity": comp["buy_quantity"],
                            "buy_price": comp["buy_price"],
                            "notional_inr": comp["capital_evaluated_inr"],
                            "immediate_tax_inr": comp["immediate_tax_inr"],
                            "charges_inr": round(comp["sell_charges_inr"] + comp["buy_charges_inr"], 2),
                            "horizon_key": h_key,
                            "horizon_label": h_label,
                            "horizon_title": h_title,
                            "net_advantage_inr": comp["net_advantage_inr"],
                            "net_3y_advantage_inr": comp["net_3y_advantage_inr"],
                            "conviction": float(best_c_dos.get("conviction", 8.0)),
                            "headline": f"Exit broken thesis in {sym.split(':')[-1]} → Upgrade to {best_c_prof['symbol'].split(':')[-1]}",
                            "why_plain_english": (
                                f"{sym.split(':')[-1]} shows thesis deterioration ({str(dos.get('one_line_verdict', 'weakening fundamentals')).rstrip('.')}). "
                                f"Rotating into {best_c_prof['symbol'].split(':')[-1]} (~{comp['challenger_3y_cagr']*100:.1f}%/yr est. return) "
                                f"projects +₹{max(0, comp['net_3y_advantage_inr']):,.0f} higher {h_label} after-tax wealth."
                            ),
                            "comparison": comp,
                        }
                    )
                    holding_verdicts.append({"symbol": sym, "verdict": "SWITCH", "reason": "Thesis broken; rotating capital"})
                    continue

            # No strong replacement -> Clean SELL to Cash
            net_cash = max(0.0, mkt_val - full_sell_fee - full_sell_tax)
            freed_cash_inr += net_cash
            active_stock_count = max(0, active_stock_count - 1)
            years = float(spec["years"])
            r_cash = 0.035
            expected_cash_end = net_cash * ((1.0 + r_cash) ** years)
            expected_broken_end = mkt_val * ((1.0 + min(cagr, -0.05)) ** years)
            sell_edge_inr = round(max(0.0, expected_cash_end - expected_broken_end), 2)
            actions.append(
                {
                    "id": f"act-{uuid4().hex[:10]}",
                    "action_type": "SELL",
                    "priority": 1,
                    "symbol": sym,
                    "company_name": prof.get("company_name", sym),
                    "quantity": h["quantity"],
                    "price": prof["price"],
                    "notional_inr": round(mkt_val, 2),
                    "immediate_tax_inr": round(full_sell_tax, 2),
                    "charges_inr": round(full_sell_fee, 2),
                    "horizon_key": h_key,
                    "horizon_label": h_label,
                    "horizon_title": h_title,
                    "net_advantage_inr": sell_edge_inr,
                    "net_3y_advantage_inr": sell_edge_inr,
                    "conviction": 8.5,
                    "headline": f"Sell {sym.split(':')[-1]} to protect capital (Thesis Broken)",
                    "why_plain_english": (
                        f"{str(dos.get('one_line_verdict') or 'Fundamental & forensic deterioration detected').rstrip('.')}. "
                        f"Protecting principal outweighs tax inertia when permanent-loss risk rises over the next {h_label}."
                    ),
                    "comparison": None,
                }
            )
            holding_verdicts.append({"symbol": sym, "verdict": "SELL", "reason": "Thesis broken / permanent-loss risk"})
            continue

        # Path 1B: Healthy or Watch Holding -> Test against Top Challenger using 3Y After-Tax Hurdle
        if best_c_prof:
            comp = compare_hold_vs_switch(
                holding=h,
                incumbent_profile=prof,
                incumbent_dossier=dos,
                challenger_profile=best_c_prof,
                challenger_dossier=best_c_dos,
                tax_summary=tax_summary,
                cfg=cfg,
            )
            if comp["clears_hurdle"]:
                # Check LTCG Cliff Guard before triggering unnecessary STCG!
                if cliff["near_cliff"] and (cliff["days_to_ltcg"] or 0) < h_cal_days:
                    actions.append(
                        {
                            "id": f"act-{uuid4().hex[:10]}",
                            "action_type": "WAIT_FOR_LTCG",
                            "priority": 2,
                            "symbol": sym,
                            "company_name": prof.get("company_name", sym),
                            "quantity": cliff["near_cliff_quantity"],
                            "price": prof["price"],
                            "notional_inr": round(mkt_val, 2),
                            "days_to_ltcg": cliff["days_to_ltcg"],
                            "unlock_date": cliff["unlock_date"],
                            "tax_saved_inr": cliff["tax_saved_if_wait"],
                            "immediate_tax_inr": 0.0,
                            "charges_inr": 0.0,
                            "horizon_key": h_key,
                            "horizon_label": h_label,
                            "horizon_title": h_title,
                            "net_advantage_inr": cliff["tax_saved_if_wait"],
                            "net_3y_advantage_inr": cliff["tax_saved_if_wait"],
                            "conviction": conv,
                            "headline": f"Wait {cliff['days_to_ltcg']} days on {sym.split(':')[-1]} to unlock LTCG (saves ₹{cliff['tax_saved_if_wait']:,.0f})",
                            "why_plain_english": (
                                f"{best_c_prof['symbol'].split(':')[-1]} offers higher {h_key} upside, but {sym.split(':')[-1]} has no urgent forensic danger "
                                f"and crosses the 12-month LTCG milestone on {cliff['unlock_date']} — saving ₹{cliff['tax_saved_if_wait']:,.0f} in STCG tax."
                            ),
                            "comparison": comp,
                        }
                    )
                    churn_and_tax_saved_inr += cliff["tax_saved_if_wait"]
                    holding_verdicts.append(
                        {
                            "symbol": sym,
                            "verdict": "WAIT_FOR_LTCG",
                            "reason": f"Waiting {cliff['days_to_ltcg']}d saves ₹{cliff['tax_saved_if_wait']:,.0f} tax",
                        }
                    )
                    continue

                used_challengers.add(best_c_prof["symbol"])
                actions.append(
                    {
                        "id": f"act-{uuid4().hex[:10]}",
                        "action_type": "SWITCH",
                        "priority": 2,
                        "symbol": sym,
                        "sell_symbol": sym,
                        "sell_company_name": prof.get("company_name", sym),
                        "buy_symbol": best_c_prof["symbol"],
                        "buy_company_name": best_c_prof["company_name"],
                        "sell_quantity": comp["sell_quantity"],
                        "sell_price": comp["sell_price"],
                        "buy_quantity": comp["buy_quantity"],
                        "buy_price": comp["buy_price"],
                        "notional_inr": comp["capital_evaluated_inr"],
                        "immediate_tax_inr": comp["immediate_tax_inr"],
                        "charges_inr": round(comp["sell_charges_inr"] + comp["buy_charges_inr"], 2),
                        "horizon_key": h_key,
                        "horizon_label": h_label,
                        "horizon_title": h_title,
                        "net_advantage_inr": comp["net_advantage_inr"],
                        "net_3y_advantage_inr": comp["net_3y_advantage_inr"],
                        "conviction": float(best_c_dos.get("conviction", 8.0)),
                        "headline": f"High-conviction upgrade: {sym.split(':')[-1]} → {best_c_prof['symbol'].split(':')[-1]}",
                        "why_plain_english": (
                            f"Even after ₹{comp['immediate_tax_inr']:,.0f} tax and ₹{comp['sell_charges_inr'] + comp['buy_charges_inr']:,.0f} charges, "
                            f"{best_c_prof['symbol'].split(':')[-1]} (~{comp['challenger_3y_cagr']*100:.1f}%/yr est. return) clears your "
                            f"+{cfg.long_term_hurdle_cagr*100:.1f}%/yr long-term hurdle by +₹{comp['net_3y_advantage_inr']:,.0f} over {h_label}."
                        ),
                        "comparison": comp,
                    }
                )
                holding_verdicts.append({"symbol": sym, "verdict": "SWITCH", "reason": f"Challenger cleared {h_key} after-tax hurdle"})
                continue

        # Path 1C: Soft Single-Stock Concentration Trim (ONLY if oversized >35% AND conviction is moderate <8.0)
        if weight > cfg.soft_single_stock_warn_weight and conv < 8.0 and not cliff["near_cliff"]:
            target_val = capital * 0.25
            trim_val = max(0.0, mkt_val - target_val)
            trim_qty = math.floor(trim_val / prof["price"]) if prof["price"] > 0 else 0
            if trim_qty >= 1:
                trim_notional = trim_qty * prof["price"]
                trim_tax = simulate_sale_tax(
                    h.get("lots", []),
                    trim_qty,
                    prof["price"],
                    now_dt,
                    exemption=exemption_rem,
                    config=_tax_cfg(cfg),
                    existing_fy=realized_fy if realized_fy else None,
                )
                trim_fee = trade_charges("sell", trim_notional, quantity=trim_qty)["total"]
                freed_cash_inr += max(0.0, trim_notional - trim_tax - trim_fee)
                actions.append(
                    {
                        "id": f"act-{uuid4().hex[:10]}",
                        "action_type": "TRIM",
                        "priority": 3,
                        "symbol": sym,
                        "company_name": prof.get("company_name", sym),
                        "quantity": trim_qty,
                        "price": prof["price"],
                        "notional_inr": round(trim_notional, 2),
                        "immediate_tax_inr": round(trim_tax, 2),
                        "charges_inr": round(trim_fee, 2),
                        "horizon_key": h_key,
                        "horizon_label": h_label,
                        "horizon_title": h_title,
                        "net_advantage_inr": 0.0,
                        "net_3y_advantage_inr": 0.0,
                        "conviction": conv,
                        "headline": f"Trim oversized {sym.split(':')[-1]} ({weight*100:.0f}% → 25% weight)",
                        "why_plain_english": (
                            f"{sym.split(':')[-1]} grew to {weight*100:.1f}% of your portfolio while conviction moderated to {conv:.1f}/10. "
                            f"Harvesting partial gains redeploys capital without abandoning the core position."
                        ),
                        "comparison": None,
                    }
                )
                holding_verdicts.append({"symbol": sym, "verdict": "TRIM", "reason": "Partial trim of oversized moderate-conviction holding"})
                continue

        # Default Winner Path: HOLD LONG-TERM!
        avoided = full_sell_tax + full_sell_fee * 2.0
        churn_and_tax_saved_inr += avoided
        holding_verdicts.append(
            {
                "symbol": sym,
                "verdict": "HOLD",
                "reason": (
                    f"Compounder (~{cagr*100:.1f}%/yr est. return); "
                    f"holding for {h_label} avoids ₹{avoided:,.0f} in immediate tax & switching friction."
                ),
                "avoided_friction_inr": round(avoided, 2),
            }
        )

    # 2. Deploy Available Cash (Concentrated Best Ideas, < 10 Stocks Preferred, ETFs or Cash Allowed!)
    deployable_cash = available_cash + freed_cash_inr
    min_ticket_inr = max(3500.0, capital * 0.03) if capital > 0 else 3500.0

    if deployable_cash >= min_ticket_inr:
        # Build unified pool of top buy candidates:
        # (a) Under-weight existing `strong` winners (< max_initial_buy_weight)
        # (b) Top unowned stocks & ETFs (especially if active_stock_count < preferred_focus_stocks,
        #     or if an exceptional challenger clears +4% extra CAGR!)
        buy_pool = []
        for h in holdings:
            sym = h["symbol"]
            dos = dossiers.get(sym, {})
            prof = profiles_by_sym.get(sym)
            if not prof or dos.get("thesis_status") != "strong":
                continue
            cur_w = (float(h.get("market_value") or 0) / capital) if capital > 0 else 0.0
            room = max(0.0, cfg.max_initial_buy_weight - cur_w) * max(capital, deployable_cash)
            if room >= min_ticket_inr and float(dos.get("base_3y_cagr", 0)) >= cfg.min_deploy_expected_cagr:
                buy_pool.append(
                    (
                        float(dos.get("base_3y_cagr", 0)) + 0.015,  # Slight familiarity bonus for existing winner
                        prof,
                        dos,
                        room,
                        True,
                    )
                )

        for score_val, c_prof, c_dos in ranked_challengers:
            if c_prof["symbol"] in used_challengers:
                continue
            c_cagr = float(c_dos.get("base_3y_cagr", c_prof["base_3y_cagr"]))
            if c_cagr < cfg.min_deploy_expected_cagr:
                continue
            # If already at/above preferred focus count (e.g. 8 stocks), require +3.5% extra bar to add a new ticker
            if active_stock_count >= cfg.preferred_focus_stocks and c_cagr < (cfg.min_deploy_expected_cagr + 0.035):
                continue
            max_alloc = max(capital, deployable_cash) * cfg.max_initial_buy_weight
            buy_pool.append((score_val, c_prof, c_dos, max_alloc, False))

        buy_pool.sort(key=lambda x: x[0], reverse=True)

        remaining_cash = deployable_cash
        for _, b_prof, b_dos, cap_inr, is_add in buy_pool[:4]:
            if remaining_cash < min_ticket_inr:
                break
            alloc_inr = min(remaining_cash, max(min_ticket_inr, cap_inr))
            comp = compare_hold_vs_switch(
                holding=None,
                cash_amount=alloc_inr,
                incumbent_profile=None,
                incumbent_dossier=None,
                challenger_profile=b_prof,
                challenger_dossier=b_dos,
                tax_summary=tax_summary,
                cfg=cfg,
            )
            if not comp["clears_hurdle"] or comp["buy_quantity"] <= 0:
                continue
            spent = comp["buy_notional_inr"] + comp["buy_charges_inr"]
            remaining_cash = max(0.0, remaining_cash - spent)
            if not is_add:
                active_stock_count += 1
                used_challengers.add(b_prof["symbol"])
            sym_short = b_prof["symbol"].split(":")[-1]
            actions.append(
                {
                    "id": f"act-{uuid4().hex[:10]}",
                    "action_type": "BUY",
                    "priority": 2,
                    "symbol": b_prof["symbol"],
                    "buy_symbol": b_prof["symbol"],
                    "company_name": b_prof["company_name"],
                    "instrument_type": b_prof["instrument_type"],
                    "is_add_to_existing": is_add,
                    "quantity": comp["buy_quantity"],
                    "buy_quantity": comp["buy_quantity"],
                    "price": comp["buy_price"],
                    "buy_price": comp["buy_price"],
                    "notional_inr": comp["buy_notional_inr"],
                    "immediate_tax_inr": 0.0,
                    "charges_inr": comp["buy_charges_inr"],
                    "horizon_key": h_key,
                    "horizon_label": h_label,
                    "horizon_title": h_title,
                    "net_advantage_inr": comp["net_advantage_inr"],
                    "net_3y_advantage_inr": comp["net_3y_advantage_inr"],
                    "conviction": float(b_dos.get("conviction", 8.0)),
                    "headline": (
                        f"{'Add to winner' if is_add else 'Buy high-conviction'} {sym_short} "
                        f"({comp['buy_quantity']} shares · ~₹{comp['buy_notional_inr']:,.0f})"
                    ),
                    "why_plain_english": (
                        f"{b_dos.get('one_line_verdict') or b_prof['company_name']} "
                        f"Deploying idle cash at ~{comp['challenger_3y_cagr']*100:.1f}%/yr expected return "
                        f"adds +₹{comp['net_3y_advantage_inr']:,.0f} estimated after-tax wealth over {h_label} vs cash."
                    ),
                    "comparison": comp,
                }
            )

    actions.sort(key=lambda a: (a.get("priority", 5), -float(a.get("net_3y_advantage_inr") or 0)))

    verdict_banner = (
        "STAY_THE_COURSE"
        if not actions
        else f"{len(actions)}_ACTION{'S' if len(actions) != 1 else ''}_RECOMMENDED"
    )
    return {
        "verdict_code": verdict_banner,
        "horizon_key": h_key,
        "horizon_label": h_label,
        "horizon_title": h_title,
        "actions": actions,
        "holding_verdicts": holding_verdicts,
        "churn_and_tax_saved_inr": round(churn_and_tax_saved_inr, 2),
        "projected_position_count": active_stock_count,
    }
