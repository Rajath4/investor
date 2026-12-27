import math
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from .config import settings
from .db import digest
from .expectations import estimate_expected_returns
from .fees import flat_cost, trade_charges
from .lots import anniversary, parse_utc, simulate_sale_tax
from .policy import Policy
from .risk import governor, high_conviction, risk_kernel, sleeve_for


def costs(notional, side, config=settings):
    return flat_cost(notional, side, config)


def tax_for_sale(lots, quantity, price, date, exemption=0, config=settings, existing_fy=None):
    return simulate_sale_tax(
        lots,
        quantity,
        price,
        date,
        exemption=exemption,
        config=config,
        existing_fy=existing_fy,
    )


def switch_advantage(capital, new_return, old_return, sell_tax, config=settings):
    return (
        capital * (new_return - old_return - config.switch_hurdle)
        - sell_tax
        - costs(capital, "sell", config)
        - costs(capital, "buy", config)
    )


def _default_policy():
    data = Policy().model_dump()
    return {**data, "hash": digest(data), "source": "default", "record_id": None}


def _scenario(candidate):
    return next(
        (
            row
            for row in candidate.get("scenarios", [])
            if row.get("horizon_days") == 21 and row.get("status") == "available"
        ),
        None,
    )


def _expected(scenario):
    if not scenario:
        return None
    value = scenario.get("expected_return")
    if value is None:
        value = scenario.get("conservative_return")
    return float(value) if value is not None else None


def _current_weight(symbol, holdings, capital):
    return (holdings.get(symbol, {}).get("market_value") or 0) / capital


def _hold_result(portfolio, rejected, reason, policy, drawdown, risk=None, quarantined=None):
    return {
        "status": "hold",
        "reason": reason,
        "target": [
            dict(symbol=h["symbol"], quantity=h["quantity"], value=h["market_value"])
            for h in portfolio["holdings"]
        ],
        "cash": portfolio["cash"],
        "trades": [],
        "estimated_cost": 0,
        "estimated_tax": 0,
        "rejected": rejected,
        "quarantined": quarantined or [],
        "policy": {k: policy[k] for k in ("version", "drawdown_budget", "drawdown_hard_limit", "hash")},
        "risk_budget": drawdown,
        "risk": risk,
    }


def _lot_tax_rate(lot, price, date, config):
    """Marginal FIFO tax cost per rupee of notional sold from this lot."""
    if price <= 0:
        return 0.0
    gain_per_share = max(0.0, float(price) - float(lot["price"]))
    if gain_per_share <= 0:
        return 0.0
    dt = parse_utc(date)
    is_lt = dt > anniversary(parse_utc(lot["date"]))
    base_rate = float(config.ltcg_rate if is_lt else config.stcg_rate)
    mult = (1.0 + float(config.cess_rate)) * (1.0 + float(config.surcharge_rate))
    return (gain_per_share / float(price)) * base_rate * mult


def _solve_tax_tranche_milp(
    eligible,
    holdings,
    capital,
    date,
    config,
    policy,
    governor_state,
    mu,
    uncertainty,
    vols,
    lower,
    upper,
    current,
    gross_cap,
    effective_min,
    buy_rate,
    sell_rate,
):
    """Solve tax-tranche linearized portfolio allocation with SciPy HiGHS MILP.

    Each FIFO lot is an explicit sell tranche variable so STCG/LTCG boundaries
    are exact linear costs with zero SLSQP gradient kinks.
    """
    n = len(eligible)
    # Build ordered FIFO lot descriptors per symbol.
    lot_entries = []  # (sym_idx, max_weight, marginal_tax_rate)
    sym_lots: dict[int, list[int]] = {i: [] for i in range(n)}
    for i, row in enumerate(eligible):
        sym = row["candidate"]["symbol"]
        price = float(row["candidate"]["features"]["price"])
        if sym in holdings:
            for lot in holdings[sym].get("lots", []):
                max_w = float(lot["quantity"]) * price / capital
                if max_w > 1e-12:
                    idx = len(lot_entries)
                    lot_entries.append((i, max_w, _lot_tax_rate(lot, price, date, config)))
                    sym_lots[i].append(idx)

    m = len(lot_entries)
    # Variables: [buy_0..n-1, sell_lot_0..m-1, slack_sleeve_pos_s, slack_sleeve_neg_s, cash_dev_pos, cash_dev_neg]
    # Weight w[i] = current[i] + buy[i] - sum(sell_lot[k] for k in sym_lots[i])
    sleeve_names = [s for s in policy["sleeves"] if s != "cash"]
    ns = len(sleeve_names)
    off_buy = 0
    off_sell = n
    off_spos = n + m
    off_sneg = n + m + ns
    off_cpos = n + m + 2 * ns
    off_cneg = n + m + 2 * ns + 1
    total_vars = n + m + 2 * ns + 2

    hurdle = float(policy.get("switch_hurdle", 0.02)) / 2.0
    risk_av = float(policy.get("risk_aversion", 0.05))
    unc_pen = float(policy.get("uncertainty_penalty", 0.10))
    sleeve_pen = float(policy.get("sleeve_penalty", 0.05))
    cash_pen = float(policy.get("cash_penalty", 0.20))

    # Linearized diagonal volatility penalty aligned to 21-day variance scale.
    diag_var = (vols * math.sqrt(21 / 252)) ** 2
    risk_unit = risk_av * diag_var

    # Minimize c^T x (negative utility).
    c = np.zeros(total_vars, dtype=float)
    for i in range(n):
        # Buying adds w[i]
        c[off_buy + i] = -(mu[i] - risk_unit[i] - unc_pen * uncertainty[i]) + buy_rate + hurdle
    for k, (i, _, tax_rate) in enumerate(lot_entries):
        # Selling reduces w[i]
        c[off_sell + k] = (mu[i] - risk_unit[i] - unc_pen * uncertainty[i]) + sell_rate + hurdle + tax_rate
    for s_idx in range(ns):
        c[off_spos + s_idx] = sleeve_pen
        c[off_sneg + s_idx] = sleeve_pen
    c[off_cpos] = cash_pen
    c[off_cneg] = cash_pen

    lb = np.zeros(total_vars, dtype=float)
    ub = np.full(total_vars, np.inf, dtype=float)
    for i in range(n):
        ub[off_buy + i] = max(0.0, float(upper[i] - current[i]))
    for k, (i, max_w, _) in enumerate(lot_entries):
        ub[off_sell + k] = min(float(max_w), max(0.0, float(current[i] - lower[i])))

    rows_A = []
    rows_lb = []
    rows_ub = []

    def add_row(coeffs: dict[int, float], rlb: float, rub: float):
        vec = np.zeros(total_vars, dtype=float)
        for col, val in coeffs.items():
            vec[col] += val
        rows_A.append(vec)
        rows_lb.append(rlb)
        rows_ub.append(rub)

    # Per-symbol weight bounds: lower[i] <= current[i] + buy[i] - sum(sell_lot) <= upper[i]
    for i in range(n):
        coeffs = {off_buy + i: 1.0}
        for k in sym_lots[i]:
            coeffs[off_sell + k] = -1.0
        add_row(coeffs, float(lower[i] - current[i]), float(upper[i] - current[i]))

    # FIFO ordering nuance: prefer older lots naturally by keeping lower tax / earlier lot tie-breaker
    for i in range(n):
        for pos, k in enumerate(sym_lots[i]):
            c[off_sell + k] += pos * 1e-7

    # Gross exposure bounds: effective_min <= sum(w[i]) <= gross_cap
    curr_gross = float(current.sum())
    g_coeffs = {off_buy + i: 1.0 for i in range(n)}
    for k in range(m):
        g_coeffs[off_sell + k] = -1.0
    add_row(g_coeffs, float(effective_min - curr_gross), float(gross_cap - curr_gross))

    # Turnover limit: sum(buy) + sum(sell_lot) <= max_turnover
    t_coeffs = {off_buy + i: 1.0 for i in range(n)}
    for k in range(m):
        t_coeffs[off_sell + k] = 1.0
    add_row(t_coeffs, 0.0, float(policy["max_turnover"]))

    # Cash target deviation: cash - cash_target = cpos - cneg => (1 - sum(w)) - target = cpos - cneg
    c_coeffs = {off_buy + i: -1.0 for i in range(n)}
    for k in range(m):
        c_coeffs[off_sell + k] = 1.0
    c_coeffs[off_cpos] = -1.0
    c_coeffs[off_cneg] = 1.0
    cash_rhs = float(policy["cash_target"]) - (1.0 - curr_gross)
    add_row(c_coeffs, cash_rhs, cash_rhs)

    # Sector, theme, small-cap limits
    sectors: dict[str, list[int]] = {}
    themes: dict[str, list[int]] = {}
    small: list[int] = []
    sleeve_groups: dict[str, list[int]] = {}
    for i, row in enumerate(eligible):
        sector = row["candidate"].get("sector") or "Unknown"
        if sector != "Unknown":
            sectors.setdefault(sector, []).append(i)
        theme = row["candidate"].get("theme")
        if theme:
            themes.setdefault(theme, []).append(i)
        if row["candidate"].get("small_cap") or row["candidate"].get("segment") in ("small",):
            small.append(i)
        if row["sleeve"] in policy["sleeves"] and row["sleeve"] != "cash":
            sleeve_groups.setdefault(row["sleeve"], []).append(i)

    def add_group_cap(indices, limit):
        curr_g = float(sum(current[i] for i in indices))
        # Allow partial de-risk if current exceeds limit
        eff_limit = max(limit, min(curr_g, limit)) if curr_g <= limit else curr_g
        coeffs = {}
        for i in indices:
            coeffs[off_buy + i] = 1.0
            for k in sym_lots[i]:
                coeffs[off_sell + k] = -1.0
        add_row(coeffs, -np.inf, float(eff_limit - curr_g))

    for idxs in sectors.values():
        add_group_cap(idxs, float(policy["max_sector"]))
    for idxs in themes.values():
        add_group_cap(idxs, float(policy["max_theme"]))
    if small:
        add_group_cap(small, float(policy["max_small_cap"]))

    # Sleeve caps & soft target tracking
    for s_idx, s_name in enumerate(sleeve_names):
        idxs = sleeve_groups.get(s_name, [])
        if idxs:
            add_group_cap(idxs, float(policy["sleeves"][s_name]["max"]))
        curr_s = float(sum(current[i] for i in idxs))
        coeffs = {}
        for i in idxs:
            coeffs[off_buy + i] = 1.0
            for k in sym_lots[i]:
                coeffs[off_sell + k] = -1.0
        coeffs[off_spos + s_idx] = -1.0
        coeffs[off_sneg + s_idx] = 1.0
        rhs = float(policy["sleeves"][s_name]["target"]) - curr_s
        add_row(coeffs, rhs, rhs)

    res = milp(
        c=c,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(np.vstack(rows_A), rows_lb, rows_ub),
    )
    if not res.success or res.x is None:
        return None
    w = np.array(current, dtype=float)
    for i in range(n):
        w[i] += res.x[off_buy + i]
    for k, (i, _, _) in enumerate(lot_entries):
        w[i] -= res.x[off_sell + k]
    return np.clip(w, lower, upper)


def allocate(portfolio, candidates, evidence, date, config=settings, policy=None, drawdown=None):
    policy = policy or _default_policy()
    drawdown = drawdown or {
        "status": "unavailable",
        "drawdown": None,
        "peak": None,
        "current": None,
        "source": "unavailable",
        "budget": policy["drawdown_budget"],
        "hard_limit": policy["drawdown_hard_limit"],
        "budget_used": None,
        "remaining": None,
        "governor": governor(policy, 0.0),
        "note": "Drawdown requires at least two valuation points.",
    }
    governor_state = drawdown.get("governor") or governor(policy, drawdown.get("drawdown") or 0)
    capital = portfolio["capital"]
    if capital is None or capital <= 0:
        raise ValueError("Positive, fully valued capital is required")
    holdings = {x["symbol"]: x for x in portfolio["holdings"]}

    # Multi-horizon expected returns (falls back gracefully to 21d scenario).
    exp_map = estimate_expected_returns(candidates)

    eligible = []
    rejected = []
    quarantined = []
    for candidate in candidates:
        sym = candidate["symbol"]
        scenario = _scenario(candidate)
        exp_item = exp_map.get(sym)
        expected = exp_item["expected_21d"] if exp_item else _expected(scenario)
        sourced = [
            row
            for row in evidence
            if row["key"] == sym
            and row.get("data", {}).get("reliability", 0) >= 0.7
        ]
        if (
            candidate.get("eligible")
            and not candidate.get("stale")
            and (candidate.get("hunters") or sym in holdings)
            and (scenario or exp_item)
            and expected is not None
            and sourced
        ):
            eligible.append(
                {
                    "candidate": candidate,
                    "scenario": scenario or {"horizon_days": 21, "expected_return": expected, "uncertainty": exp_item["uncertainty"]},
                    "expected": expected,
                    "expected_meta": exp_item,
                    "uncertainty": float((scenario or {}).get("uncertainty") or (exp_item or {}).get("uncertainty") or 0),
                    "sleeve": sleeve_for(candidate, policy),
                    "conviction": high_conviction(candidate),
                    "current": _current_weight(sym, holdings, capital),
                }
            )
        else:
            reason = "Requires fresh liquid prices, a hunter signal, sufficient history and traceable evidence."
            if sym in holdings:
                quarantined.append({"symbol": sym, "reason": reason})
            else:
                rejected.append({"symbol": sym, "reason": reason})

    # Quarantine any held position missing from eligible (never paralyze healthy cash/names).
    eligible_symbols = {row["candidate"]["symbol"] for row in eligible}
    quarantined_symbols = {q["symbol"] for q in quarantined}
    for sym in holdings:
        if sym not in eligible_symbols and sym not in quarantined_symbols:
            reason = "Incomplete evidence or return history; position quarantined (no adds allowed)."
            quarantined.append({"symbol": sym, "reason": reason})
            quarantined_symbols.add(sym)

    locked_value = sum(
        float(holdings[s].get("market_value") or 0.0) for s in quarantined_symbols if s in holdings
    )
    locked_weight = locked_value / capital

    if not eligible:
        result = _hold_result(
            portfolio,
            rejected,
            "No opportunity clears the evidence threshold. BUY: NONE."
            if not quarantined
            else "All holdings are quarantined and no new opportunity clears the evidence threshold.",
            policy,
            drawdown,
            quarantined=quarantined,
        )
        result["status"] = "hold" if quarantined else "cash"
        return result

    held = [row for row in eligible if row["candidate"]["symbol"] in holdings]
    new = [row for row in eligible if row["candidate"]["symbol"] not in holdings]
    new.sort(
        key=lambda row: (
            row["expected"],
            max(
                ((h.get("score") or 0) for h in row["candidate"].get("hunters", [])),
                default=0,
            ),
        ),
        reverse=True,
    )
    if governor_state["allow_adds"] is False:
        allowed_new = []
    elif governor_state["allow_adds"] == "high_conviction_only":
        allowed_new = [row for row in new if row["conviction"]]
    else:
        allowed_new = new
    selected = list(held)
    slots = max(0, policy["max_positions"] - len(selected) - len(quarantined))
    chosen = set()
    for name, sleeve in policy["sleeves"].items():
        if name == "cash" or sleeve["target"] <= 0 or slots <= 0:
            continue
        if any(row["sleeve"] == name for row in selected):
            continue
        best = next((row for row in allowed_new if row["sleeve"] == name), None)
        if best is not None:
            selected.append(best)
            chosen.add(best["candidate"]["symbol"])
            slots -= 1
    for row in allowed_new:
        if slots <= 0:
            break
        if row["candidate"]["symbol"] in chosen:
            continue
        selected.append(row)
        chosen.add(row["candidate"]["symbol"])
        slots -= 1
    for row in new:
        if row["candidate"]["symbol"] not in chosen:
            rejected.append(
                {
                    "symbol": row["candidate"]["symbol"],
                    "reason": (
                        "New risk is frozen by the drawdown governor."
                        if governor_state["allow_adds"] is False
                        else "Outside the position budget or low-conviction in the reduce band."
                    ),
                }
            )
    selected_symbols = {row["candidate"]["symbol"] for row in selected}
    eligible = [row for row in eligible if row["candidate"]["symbol"] in selected_symbols]
    if not eligible:
        return _hold_result(portfolio, rejected, "No selectable candidates.", policy, drawdown, quarantined=quarantined)

    current = np.array([row["current"] for row in eligible], dtype=float)
    mu = np.array([row["expected"] for row in eligible], dtype=float)
    uncertainty = np.array([row["uncertainty"] for row in eligible], dtype=float)
    sleeves = [row["sleeve"] for row in eligible]
    symbols = [row["candidate"]["symbol"] for row in eligible]
    prices = np.array([row["candidate"]["features"]["price"] for row in eligible], dtype=float)
    adv = np.array([row["candidate"]["features"].get("average_traded_value", 0) for row in eligible], dtype=float)
    vols = np.array(
        [
            row["candidate"]["features"].get("volatility")
            if row["candidate"]["features"].get("volatility") is not None
            else policy["target_volatility"]
            for row in eligible
        ],
        dtype=float,
    )
    sigma = vols * np.sqrt(21 / 252)
    cov = 0.5 * np.outer(sigma, sigma) + 0.5 * np.diag(sigma**2)
    covariance_model = "shared-market proxy"
    histories = [row["candidate"].get("return_history", {}) for row in eligible]
    common = sorted(set.intersection(*(set(h) for h in histories))) if histories else []
    if len(common) >= 20:
        aligned = np.array([[h[t] for h in histories] for t in common], dtype=float)
        empirical = np.atleast_2d(np.cov(aligned, rowvar=False, ddof=1)) * 21
        if np.isfinite(empirical).all():
            cov = 0.8 * empirical + 0.2 * np.diag(np.diag(empirical))
            covariance_model = f"aligned empirical covariance, {len(common)} sessions, 20% diagonal shrinkage"

    buy_rate = costs(1, "buy", config)
    sell_rate = costs(1, "sell", config)
    risk_av = float(policy.get("risk_aversion", 0.05))
    unc_pen = float(policy.get("uncertainty_penalty", 0.10))
    sleeve_pen = float(policy.get("sleeve_penalty", 0.05))
    cash_pen = float(policy.get("cash_penalty", 0.20))

    def friction(weights):
        tax = 0.0
        for i, row in enumerate(eligible):
            symbol = symbols[i]
            quantity = max(0, current[i] - weights[i]) * capital / prices[i]
            if quantity > 1e-8 and symbol in holdings:
                quantity = min(quantity, holdings[symbol]["quantity"])
                tax += tax_for_sale(
                    holdings[symbol]["lots"],
                    quantity,
                    prices[i],
                    date,
                    config=config,
                )
        return float(
            np.maximum(weights - current, 0).sum() * buy_rate
            + np.maximum(current - weights, 0).sum() * sell_rate
            + tax / capital
        )

    def sleeve_weights(weights):
        cash_w = max(0.0, 1 - locked_weight - float(weights.sum()))
        result = {"cash": cash_w}
        for i, name in enumerate(sleeves):
            if name in policy["sleeves"] and name != "cash":
                result[name] = result.get(name, 0.0) + float(weights[i])
        return result

    def utility(weights):
        risk_val = float(weights @ cov @ weights)
        turnover_val = float(np.abs(weights - current).sum())
        sw = sleeve_weights(weights)
        sp = sum(
            (sw.get(name, 0.0) - target["target"]) ** 2
            for name, target in policy["sleeves"].items()
        )
        cp = (sw["cash"] - policy["cash_target"]) ** 2
        up = float(np.dot(weights, uncertainty))
        return float(
            np.dot(mu, weights)
            - risk_av * risk_val
            - unc_pen * up
            - friction(weights)
            - policy["switch_hurdle"] * turnover_val / 2
            - sleeve_pen * sp
            - cash_pen * cp
        )

    capacity = adv * policy["max_participation"] / capital
    cap = policy["max_position"]
    lower = np.zeros(len(eligible))
    upper = np.zeros(len(eligible))
    forced = False
    # When enough eligible names exist, enforce diversification toward policy min_positions
    # using a soft target cap (when a name isn't already held above it).
    div_cap = cap
    if len(eligible) >= policy["min_positions"]:
        # Ensure we can still reach equity_max across all eligible names.
        div_cap = min(cap, max(policy["min_position"] + 0.02, policy["equity_max"] / policy["min_positions"]))
        if div_cap * len(eligible) < policy["equity_min"]:
            div_cap = cap
    for i, row in enumerate(eligible):
        if current[i] > cap + 1e-9:
            best = max(cap, current[i] - capacity[i])
            lower[i] = upper[i] = best
            forced = True
            continue
        lower[i] = max(0.0, current[i] - capacity[i])
        eff_name_cap = max(current[i], div_cap) if current[i] > 0 else div_cap
        upper[i] = min(cap, eff_name_cap, current[i] + capacity[i])
        if governor_state["allow_adds"] is False:
            if current[i] <= 1e-9:
                upper[i] = 0.0
            else:
                upper[i] = min(upper[i], current[i])
        elif governor_state["allow_adds"] == "high_conviction_only" and not row["conviction"]:
            if current[i] <= 1e-9:
                upper[i] = 0.0
            else:
                upper[i] = min(upper[i], current[i])
        if current[i] <= 1e-9 and governor_state["new_position_multiplier"] < 1:
            upper[i] = min(upper[i], cap * governor_state["new_position_multiplier"])
        if upper[i] < lower[i]:
            upper[i] = lower[i]

    governor_requires = governor_state["level"] in ("reduce", "de-risk")
    current_gross = float(current.sum()) + locked_weight
    if governor_state["level"] == "reduce" and current_gross > 0:
        total_gross_cap = max(0.35, current_gross * (1 - governor_state["reduce_fraction"]))
    elif governor_state["level"] == "de-risk" and current_gross > 0:
        total_gross_cap = max(0.25, current_gross * 0.5)
    else:
        total_gross_cap = policy["equity_max"]
    total_gross_cap = min(total_gross_cap, policy["equity_max"])
    gross_cap = max(0.0, total_gross_cap - locked_weight)
    max_achievable = float(upper.sum())
    effective_min = min(max(0.0, policy["equity_min"] - locked_weight), max_achievable, gross_cap)
    if governor_state["level"] != "normal":
        effective_min = min(effective_min, float(current.sum()))

    # Solve linearized FIFO tax-tranche MILP (HiGHS) — no SLSQP kinks!
    candidate_weights = _solve_tax_tranche_milp(
        eligible,
        holdings,
        capital,
        date,
        config,
        policy,
        governor_state,
        mu,
        uncertainty,
        vols,
        lower,
        upper,
        current,
        gross_cap,
        effective_min,
        buy_rate,
        sell_rate,
    )
    optimizer_name = "highs-tax-tranche-milp"
    if candidate_weights is None:
        fallback = np.clip(current, lower, upper)
        if fallback.sum() > gross_cap and fallback.sum() > 0:
            fallback *= gross_cap / fallback.sum()
        weights = fallback if (forced or governor_requires) else current
        optimizer_name = "fallback-clipped"
    elif not forced and not governor_requires and utility(candidate_weights) <= utility(current) + 1e-9:
        weights = current
        optimizer_name = "hold-current"
    else:
        weights = candidate_weights

    quantities = {}
    for i, symbol in enumerate(symbols):
        desired = math.floor(max(0, weights[i]) * capital / prices[i])
        oldq = holdings.get(symbol, {}).get("quantity", 0)
        capacity_q = math.floor(adv[i] * policy["max_participation"] / prices[i])
        quantities[symbol] = max(oldq - capacity_q, min(oldq + capacity_q, desired))
        if abs(weights[i] - current[i]) < 1e-5:
            quantities[symbol] = oldq
        value = quantities[symbol] * prices[i]
        if oldq == 0 and value / capital < policy["min_position"]:
            quantities[symbol] = 0

    cash = portfolio["cash"]
    trades = []
    total_cost = total_tax = 0.0
    for side in ("sell", "buy"):
        for i, row in enumerate(eligible):
            symbol, price = symbols[i], prices[i]
            old = holdings.get(symbol, {})
            change = quantities[symbol] - old.get("quantity", 0)
            if (side == "sell" and change >= 0) or (side == "buy" and change <= 0):
                continue
            quantity = abs(change)
            if side == "buy":
                quantity = min(quantity, math.floor(cash / (price * (1 + buy_rate))))
                quantities[symbol] = old.get("quantity", 0) + quantity
            if quantity <= 0:
                continue
            notional = quantity * price
            fee = costs(notional, side, config)
            breakdown = trade_charges(side, notional, quantity=quantity, adv=float(adv[i]), config=config)
            tax = (
                tax_for_sale(old["lots"], quantity, price, date, config=config)
                if side == "sell"
                else 0
            )
            cash += notional - fee - tax if side == "sell" else -notional - fee
            total_cost += fee
            total_tax += tax
            edge = row["expected"] - (tax + fee) / max(notional, 1)
            trades.append(
                dict(
                    symbol=symbol,
                    side=side,
                    quantity=quantity,
                    price=price,
                    notional=notional,
                    estimated_cost=fee,
                    charge_breakdown=breakdown,
                    estimated_tax=tax,
                    expected_post_tax_edge=edge,
                    expected_return_method=(row.get("expected_meta") or {}).get("method", "21d-scenario"),
                    reason="Aggressive growth allocation maximizes expected post-tax return inside the risk budget.",
                    evidence_ids=[e["id"] for e in evidence if e["key"] == symbol],
                )
            )
    if cash < -0.01:
        raise ValueError("Allocation violated cash constraint")

    rounded = np.array(
        [quantities[symbol] * prices[i] / capital for i, symbol in enumerate(symbols)]
    )
    if trades and not forced and not governor_requires and utility(rounded) <= utility(current) + 1e-9:
        return _hold_result(
            portfolio,
            rejected,
            "Rounded trades do not clear exact FIFO taxes, costs and uncertainty hurdle.",
            policy,
            drawdown,
            quarantined=quarantined,
        )

    gross = float(rounded.sum()) + locked_weight
    volatility = float(np.sqrt(max(0.0, rounded @ cov @ rounded) * 252 / 21))
    turnover = float(np.abs(rounded - current).sum())
    sleeve_actual = {"cash": max(0.0, 1 - gross)}
    for i, name in enumerate(sleeves):
        if name in policy["sleeves"] and name != "cash":
            sleeve_actual[name] = sleeve_actual.get(name, 0.0) + float(rounded[i])
    target = [
        dict(
            symbol=symbol,
            quantity=quantities[symbol],
            value=quantities[symbol] * prices[i],
        )
        for i, symbol in enumerate(symbols)
        if quantities[symbol] > 0
    ]
    # Preserve quarantined holdings unchanged in target list.
    for sym in quarantined_symbols:
        if sym in holdings:
            h = holdings[sym]
            target.append(
                dict(
                    symbol=sym,
                    quantity=h["quantity"],
                    value=h["market_value"],
                    quarantined=True,
                )
            )

    result = dict(
        status="proposed" if trades else "hold",
        reason="Aggressive growth allocation; human review required. Historical returns are not calibrated forecasts.",
        optimizer=optimizer_name,
        covariance_model=covariance_model,
        policy={
            "version": policy["version"],
            "drawdown_budget": policy["drawdown_budget"],
            "drawdown_hard_limit": policy["drawdown_hard_limit"],
            "hash": policy["hash"],
        },
        risk_budget=drawdown,
        target=target,
        cash=max(cash, 0),
        trades=trades,
        estimated_cost=total_cost,
        estimated_tax=total_tax,
        expected_return=float(np.dot(mu, rounded)),
        expected_volatility=volatility,
        turnover=turnover,
        gross_exposure=gross,
        positions=len(target),
        sleeves={
            name: {
                "target": sleeve["target"],
                "min": sleeve["min"],
                "max": sleeve["max"],
                "actual": sleeve_actual.get(name, 0.0),
            }
            for name, sleeve in policy["sleeves"].items()
        },
        rejected=rejected,
        quarantined=quarantined,
        do_nothing={
            "expected_return": float(np.dot(mu, current)),
            "gross_exposure": float(current.sum()) + locked_weight,
            "turnover": 0.0,
        },
        binding_constraints=[
            name
            for name, checked in (
                ("governor_gross", gross >= total_gross_cap - 1e-6),
                ("volatility", volatility >= policy["target_volatility"] - 1e-6),
                ("single_name", max(rounded, default=0) >= policy["max_position"] - 1e-6),
            )
            if checked
        ],
    )
    risk_candidates = [row["candidate"] for row in eligible]
    for q_sym in quarantined_symbols:
        c_row = next((c for c in candidates if c["symbol"] == q_sym), None)
        if c_row:
            risk_candidates.append(c_row)
    result["risk"] = risk_kernel(
        portfolio,
        result,
        risk_candidates,
        policy,
        drawdown,
        volatility=volatility,
        turnover=turnover,
        gross_cap=total_gross_cap,
    )
    if quarantined:
        result["risk"]["warnings"].append(
            f"Quarantined {len(quarantined)} incomplete holding(s): {', '.join(sorted(quarantined_symbols))}"
        )
    if result["risk"]["status"] == "block":
        # If the only violations stem from quarantined holdings we didn't trade, preserve warning instead of blocking.
        non_q_violations = [
            v
            for v in result["risk"]["violations"]
            if not any(
                v.startswith(f"{qs}:") or v == f"Unknown target security: {qs}"
                for qs in quarantined_symbols
            )
        ]
        if non_q_violations:
            result["status"] = "blocked"
            result["target"] = [
                dict(symbol=h["symbol"], quantity=h["quantity"], value=h["market_value"])
                for h in portfolio["holdings"]
            ]
            result["cash"] = portfolio["cash"]
            result["trades"] = []
            result["estimated_cost"] = 0
            result["estimated_tax"] = 0
            result["turnover"] = 0
            result["gross_exposure"] = float(current.sum()) + locked_weight
            result["positions"] = len(result["target"])
            result["reason"] = "Risk kernel blocked the allocation: " + "; ".join(non_q_violations)
    return result
