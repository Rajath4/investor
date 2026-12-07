from datetime import datetime
import math
import numpy as np
from scipy.optimize import minimize
from .config import settings


def costs(notional, side, config=settings):
    bps = (
        config.buy_cost_bps if side == "buy" else config.sell_cost_bps
    ) + config.slippage_bps
    return notional * bps / 10000


def tax_for_sale(lots, quantity, price, date, exemption=0, config=settings):
    tax = 0.0
    remaining = quantity
    allowance = exemption
    for lot in lots:
        used = min(remaining, lot["quantity"])
        gain = max(0, (price - lot["price"]) * used)
        bought = datetime.fromisoformat(lot["date"])
        # More than 12 calendar months, including leap-year acquisitions.
        try:
            anniversary = bought.replace(year=bought.year + 1)
        except ValueError:
            anniversary = bought.replace(year=bought.year + 1, day=28)
        if date > anniversary:
            exempt = min(allowance, gain)
            allowance -= exempt
            tax += (gain - exempt) * config.ltcg_rate
        else:
            tax += gain * config.stcg_rate
        remaining -= used
        if remaining <= 1e-8:
            break
    if remaining > 1e-8:
        raise ValueError("Insufficient tax lots")
    return tax * (1 + config.cess_rate) * (1 + config.surcharge_rate)


def switch_advantage(capital, new_return, old_return, sell_tax, config=settings):
    return (
        capital * (new_return - old_return - config.switch_hurdle)
        - sell_tax
        - costs(capital, "sell", config)
        - costs(capital, "buy", config)
    )


def allocate(portfolio, candidates, evidence, date, config=settings):
    capital = portfolio["capital"]
    if capital is None or capital <= 0:
        raise ValueError("Positive, fully valued capital is required")
    holdings = {x["symbol"]: x for x in portfolio["holdings"]}
    eligible = []
    rejected = []
    for candidate in candidates:
        scenario = next(
            (
                x
                for x in candidate["scenarios"]
                if x["horizon_days"] == 21 and x["status"] == "available"
            ),
            None,
        )
        sourced = [
            x
            for x in evidence
            if x["key"] == candidate["symbol"]
            and x["data"].get("reliability", 0) >= 0.7
        ]
        if (
            candidate["eligible"]
            and (candidate["hunters"] or candidate["symbol"] in holdings)
            and scenario
            and sourced
        ):
            eligible.append((candidate, scenario))
        else:
            rejected.append(
                {
                    "symbol": candidate["symbol"],
                    "reason": "Requires fresh liquid prices, a hunter signal, sufficient history and traceable evidence.",
                }
            )
    # Do not liquidate holdings just because their research is incomplete.
    eligible_names = {c["symbol"] for c, _ in eligible}
    if any(key not in eligible_names for key in holdings):
        return {
            "status": "hold",
            "reason": "Incomplete evidence or return history for an incumbent; no switching can be justified.",
            "target": [
                {
                    "symbol": h["symbol"],
                    "quantity": h["quantity"],
                    "value": h["market_value"],
                }
                for h in holdings.values()
            ],
            "cash": portfolio["cash"],
            "trades": [],
            "estimated_cost": 0,
            "estimated_tax": 0,
            "rejected": rejected,
        }
    if not eligible:
        return {
            "status": "cash",
            "reason": "No opportunity clears the evidence threshold. BUY: NONE.",
            "target": [],
            "cash": portfolio["cash"],
            "trades": [],
            "estimated_cost": 0,
            "estimated_tax": 0,
            "rejected": rejected,
        }
    current = np.array(
        [
            holdings.get(c["symbol"], {}).get("market_value", 0) / capital
            for c, _ in eligible
        ]
    )
    mu = np.array([s["conservative_return"] for _, s in eligible])
    # Empirical volatility penalty. Conservative shared-market covariance avoids assuming independence.
    sigma = np.array(
        [
            c["features"]["volatility"]
            if c["features"].get("volatility") is not None
            else 1
            for c, _ in eligible
        ]
    ) * np.sqrt(21 / 252)
    cov = 0.5 * np.outer(sigma, sigma) + 0.5 * np.diag(sigma**2)
    covariance_model = "shared-market proxy"
    histories = [c.get("return_history", {}) for c, _ in eligible]
    common = sorted(set.intersection(*(set(h) for h in histories))) if histories else []
    if len(common) >= 20:
        aligned = np.array([[h[t] for h in histories] for t in common], dtype=float)
        empirical = np.atleast_2d(np.cov(aligned, rowvar=False, ddof=1)) * 21
        if np.isfinite(empirical).all():
            cov = 0.8 * empirical + 0.2 * np.diag(np.diag(empirical))
            covariance_model = f"aligned empirical covariance, {len(common)} sessions, 20% diagonal shrinkage"
    buy_rate = costs(1, "buy", config)
    sell_rate = costs(1, "sell", config)

    def friction(w):
        tax = 0.0
        for i, (c, _) in enumerate(eligible):
            symbol = c["symbol"]
            quantity = max(0, current[i] - w[i]) * capital / c["features"]["price"]
            if quantity > 1e-8 and symbol in holdings:
                quantity = min(quantity, holdings[symbol]["quantity"])
                tax += tax_for_sale(
                    holdings[symbol]["lots"],
                    quantity,
                    c["features"]["price"],
                    date,
                    config=config,
                )
        return float(
            np.maximum(w - current, 0).sum() * buy_rate
            + np.maximum(current - w, 0).sum() * sell_rate
            + tax / capital
        )

    def utility(w):
        return float(
            np.dot(mu, w)
            - 0.5 * w @ cov @ w
            - friction(w)
            - config.switch_hurdle * np.abs(w - current).sum() / 2
        )

    bounds = [
        (
            max(
                0,
                current[i]
                - c["features"]["average_traded_value"]
                * config.max_participation
                / capital,
            ),
            min(
                1,
                max(
                    current[i],
                    c["features"]["average_traded_value"]
                    * config.max_participation
                    / capital,
                ),
            ),
        )
        for i, (c, _) in enumerate(eligible)
    ]
    fit = minimize(
        lambda w: -utility(w),
        current,
        method="SLSQP",
        bounds=bounds,
        constraints=[{"type": "ineq", "fun": lambda w: 1 - w.sum() - friction(w)}],
        options={"ftol": 1e-10, "maxiter": 500},
    )
    if not fit.success or utility(fit.x) <= utility(current) + 1e-7:
        weights = current
    else:
        weights = fit.x
    quantities = {}
    for i, (c, _) in enumerate(eligible):
        symbol = c["symbol"]
        quantities[symbol] = math.floor(
            max(0, weights[i]) * capital / c["features"]["price"]
        )
        oldq = holdings.get(symbol, {}).get("quantity", 0)
        capacity = math.floor(
            c["features"]["average_traded_value"]
            * config.max_participation
            / c["features"]["price"]
        )
        quantities[symbol] = max(
            oldq - capacity, min(oldq + capacity, quantities[symbol])
        )
        # Exact hold wins ties; avoid fractional liquidation caused by rounding.
        if abs(weights[i] - current[i]) < 1e-5:
            quantities[symbol] = oldq
    cash = portfolio["cash"]
    trades = []
    total_cost = total_tax = 0.0
    for side in ("sell", "buy"):
        for c, scenario in eligible:
            symbol, price = c["symbol"], c["features"]["price"]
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
            tax = (
                tax_for_sale(old["lots"], quantity, price, date, config=config)
                if side == "sell"
                else 0
            )
            cash += notional - fee - tax if side == "sell" else -notional - fee
            total_cost += fee
            total_tax += tax
            trades.append(
                dict(
                    symbol=symbol,
                    side=side,
                    quantity=quantity,
                    price=price,
                    notional=notional,
                    estimated_cost=fee,
                    estimated_tax=tax,
                    reason="Conservative 21-session growth objective clears estimated friction and switching hurdle.",
                    evidence_ids=[e["id"] for e in evidence if e["key"] == symbol],
                )
            )
    if cash < -0.01:
        raise ValueError("Allocation violated cash constraint")
    rounded = np.array(
        [
            quantities[c["symbol"]] * c["features"]["price"] / capital
            for c, _ in eligible
        ]
    )
    # Optimization is continuous; actual FIFO tax and integer rounding must still beat holding.
    if trades and utility(rounded) <= utility(current) + 1e-7:
        return dict(
            status="hold",
            reason="Rounded trades do not clear exact FIFO taxes, costs and uncertainty hurdle.",
            target=[
                dict(
                    symbol=h["symbol"], quantity=h["quantity"], value=h["market_value"]
                )
                for h in holdings.values()
            ],
            cash=portfolio["cash"],
            trades=[],
            estimated_cost=0,
            estimated_tax=0,
            rejected=rejected,
            covariance_model=covariance_model,
        )
    return dict(
        status="proposed" if trades else "hold",
        reason="Conservative historical allocation; human review required. Historical returns are not calibrated forecasts.",
        covariance_model=covariance_model,
        target=[
            dict(
                symbol=c["symbol"],
                quantity=quantities[c["symbol"]],
                value=quantities[c["symbol"]] * c["features"]["price"],
            )
            for c, _ in eligible
            if quantities[c["symbol"]] > 0
        ],
        cash=max(cash, 0),
        trades=trades,
        estimated_cost=total_cost,
        estimated_tax=total_tax,
        rejected=rejected,
    )
