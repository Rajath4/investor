def drawdown_state(session, policy, curve=None):
    if curve is None:
        from .performance import performance

        curve = performance(session).get("curve", [])
    adjusted = [r["growth_index"] for r in curve if r.get("growth_index") is not None]
    source = "flow_adjusted"
    values = adjusted
    if len(values) < 2:
        values = [r["value"] for r in curve if r.get("value") is not None]
        source = "unadjusted"
    if len(values) < 2:
        governor_state = governor(policy, 0.0)
        return {
            "status": "unavailable",
            "drawdown": None,
            "peak": None,
            "current": None,
            "source": "unavailable",
            "budget": policy["drawdown_budget"],
            "hard_limit": policy["drawdown_hard_limit"],
            "budget_used": None,
            "remaining": None,
            "governor": governor_state,
            "note": "Drawdown requires at least two valuation points.",
        }
    peak = max(values)
    current = values[-1]
    drawdown = max(0.0, 1 - current / peak) if peak > 0 else 0.0
    state = governor(policy, drawdown)
    return {
        "status": "available",
        "drawdown": float(drawdown),
        "peak": float(peak),
        "current": float(current),
        "source": source,
        "budget": policy["drawdown_budget"],
        "hard_limit": policy["drawdown_hard_limit"],
        "budget_used": float(drawdown / policy["drawdown_hard_limit"]),
        "remaining": float(max(0, policy["drawdown_hard_limit"] - drawdown)),
        "governor": state,
        "note": "Drawdown uses flow-adjusted growth indexes when boundary prices allow; otherwise raw portfolio values.",
    }


def governor(policy, drawdown):
    review_at = policy["drawdown_review"]
    reduce_at = policy["drawdown_reduce"]
    hard = policy["drawdown_hard_limit"]
    if drawdown < review_at:
        level = "normal"
        fraction = 0.0
        allow_adds = True
        multiplier = 1.0
        review_required = False
        freeze = False
        reason = "Inside the normal drawdown band."
    elif drawdown < reduce_at:
        level = "review"
        fraction = 0.0
        allow_adds = True
        multiplier = 1.0
        review_required = True
        freeze = False
        reason = "Review theses and liquidity; no automatic de-risking."
    elif drawdown <= hard:
        level = "reduce"
        fraction = 0.25 + 0.25 * (drawdown - reduce_at) / max(hard - reduce_at, 1e-9)
        allow_adds = "high_conviction_only"
        multiplier = 0.75
        review_required = True
        freeze = False
        reason = "Reduce gross exposure and block low-conviction adds."
    else:
        level = "de-risk"
        fraction = 0.50
        allow_adds = False
        multiplier = 0.0
        review_required = True
        freeze = True
        reason = "Mandatory de-risk; freeze new risk and require a written restart plan."
    return {
        "level": level,
        "drawdown": float(drawdown),
        "review_at": review_at,
        "reduce_at": reduce_at,
        "hard_limit": hard,
        "reduce_fraction": float(fraction),
        "allow_adds": allow_adds,
        "new_position_multiplier": multiplier,
        "review_required": review_required,
        "freeze_new_risk": freeze,
        "reason": reason,
    }


GROWTH_HUNTERS = {
    "Growth",
    "Earnings acceleration",
    "Quality",
    "Long-term compounder",
    "Asymmetric",
    "Momentum",
    "Breakout",
    "Sector rotation",
    "ETF opportunity",
    "Value",
}
EVENT_HUNTERS = {"Catalyst", "Turnaround"}


def sleeve_for(candidate, policy):
    explicit = candidate.get("sleeve")
    if explicit in policy["sleeves"]:
        return explicit
    names = {h.get("hunter") for h in candidate.get("hunters", []) if h.get("hunter")}
    if names & EVENT_HUNTERS:
        return "event_special"
    # Check market-cap / segment BEFORE broad growth/momentum hunters so
    # mid/small-cap growth stocks are properly routed to emerging_mid_small.
    if candidate.get("small_cap") or candidate.get("segment") in ("mid", "small"):
        return "emerging_mid_small"
    if names & GROWTH_HUNTERS:
        return "high_growth_leaders"
    return "unclassified"


def etf_overlap_xray(state, candidates):
    """Look-through exposure across direct stocks and ETFs with optional constituent weights."""
    capital = state.get("capital") or 0
    if capital <= 0:
        return {"status": "unavailable", "effective_positions": [], "overlaps": [], "sectors": []}
    by_symbol = {c["symbol"]: c for c in candidates}
    effective: dict[str, dict] = {}
    sectors: dict[str, float] = {}
    for h in state.get("holdings", []):
        val = h.get("market_value") or 0
        if val <= 0:
            continue
        weight = val / capital
        sym = h["symbol"]
        meta = by_symbol.get(sym, {})
        constituents = meta.get("constituents")
        if meta.get("instrument_type") == "etf" and isinstance(constituents, dict) and constituents:
            total_cw = sum(float(v) for v in constituents.values() if float(v) > 0)
            if total_cw > 0:
                for inner, cw in constituents.items():
                    share = weight * (float(cw) / total_cw)
                    entry = effective.setdefault(
                        inner, {"symbol": inner, "weight": 0.0, "sources": []}
                    )
                    entry["weight"] += share
                    entry["sources"].append({"via": sym, "weight": round(share, 6)})
                    inner_sec = by_symbol.get(inner, {}).get("sector") or meta.get("sector") or "Unknown"
                    sectors[inner_sec] = sectors.get(inner_sec, 0.0) + share
                continue
        entry = effective.setdefault(sym, {"symbol": sym, "weight": 0.0, "sources": []})
        entry["weight"] += weight
        entry["sources"].append({"via": "direct", "weight": round(weight, 6)})
        sec = meta.get("sector") or "Unknown"
        sectors[sec] = sectors.get(sec, 0.0) + weight

    positions = sorted(effective.values(), key=lambda x: x["weight"], reverse=True)
    overlaps = [p for p in positions if len(p["sources"]) > 1]
    sector_rows = sorted(
        [{"sector": k, "weight": v} for k, v in sectors.items()],
        key=lambda x: x["weight"],
        reverse=True,
    )
    return {
        "status": "available",
        "effective_positions": positions,
        "overlaps": overlaps,
        "sectors": sector_rows,
    }


def high_conviction(candidate):
    signals = candidate.get("hunters", [])
    if not signals:
        return False
    return max((h.get("score") or 0) for h in signals) >= 0.5


def target_weights(state, target):
    capital = state.get("capital")
    if not capital or capital <= 0:
        return {}
    return {row["symbol"]: row["value"] / capital for row in target}


def concentration(state, target, candidates, policy, governor_state, gross_cap=None):
    capital = state.get("capital")
    if not capital or capital <= 0:
        return {
            "status": "block",
            "checks": [],
            "violations": ["Positive fully valued capital is required"],
            "warnings": [],
        }
    by_symbol = {c["symbol"]: c for c in candidates}
    weights = target_weights(state, target)
    current_weights = {
        h["symbol"]: h["market_value"] / capital
        for h in state.get("holdings", [])
        if h.get("market_value") is not None
    }
    current_gross = sum(current_weights.values())
    gross = sum(weights.values())
    cash = 1 - gross
    checks = []
    violations = []
    warnings = []

    def current_group(group):
        total = {}
        for symbol, weight in current_weights.items():
            candidate = by_symbol.get(symbol, {})
            name = group(candidate)
            if name:
                total[name] = total.get(name, 0.0) + weight
        return total

    def current_small():
        return sum(
            weight
            for symbol, weight in current_weights.items()
            if by_symbol.get(symbol, {}).get("small_cap")
            or by_symbol.get(symbol, {}).get("segment") == "small"
        )

    def check(name, value, limit, kind="max", detail="", current=None):
        status = "allow"
        if kind == "max" and value > limit + 1e-9:
            status = "violation"
        elif kind == "min" and value < limit - 1e-9:
            status = "violation"
        elif kind == "range" and not limit[0] - 1e-9 <= value <= limit[1] + 1e-9:
            status = "violation"
        if (
            status == "violation"
            and current is not None
            and gross <= current_gross + 1e-9
            and value <= current + 1e-9
        ):
            status = "de-risk"
            warnings.append(
                f"{name}: partial de-risk {value:.4f} remains above policy but is below current {current:.4f}."
            )
        elif status == "violation":
            violations.append(f"{name}: {value:.4f} outside policy")
        checks.append({"name": name, "value": float(value), "limit": limit, "status": status, "detail": detail})
        return status

    largest = max(weights.values(), default=0.0)
    current_largest = max(current_weights.values(), default=0.0)
    check("single_name", largest, policy["max_position"], current=current_largest)

    sectors = {}
    themes = {}
    unknown_sector = 0.0
    for symbol, weight in weights.items():
        candidate = by_symbol.get(symbol)
        if not candidate:
            violations.append(f"Unknown target security: {symbol}")
            continue
        sector = candidate.get("sector") or "Unknown"
        if sector == "Unknown":
            unknown_sector += weight
        else:
            sectors[sector] = sectors.get(sector, 0.0) + weight
        theme = candidate.get("theme")
        if theme:
            themes[theme] = themes.get(theme, 0.0) + weight
    current_sectors = current_group(lambda c: c.get("sector") if c.get("sector") not in (None, "Unknown") else None)
    current_themes = current_group(lambda c: c.get("theme"))
    for sector, weight in sectors.items():
        check(f"sector:{sector}", weight, policy["max_sector"], current=current_sectors.get(sector, 0.0))
    for theme, weight in themes.items():
        check(f"theme:{theme}", weight, policy["max_theme"], current=current_themes.get(theme, 0.0))
    if unknown_sector > 1e-9:
        warnings.append(f"Unknown sector weight cannot be capped: {unknown_sector:.4f}")

    small = sum(
        weight
        for symbol, weight in weights.items()
        if by_symbol.get(symbol, {}).get("small_cap")
        or by_symbol.get(symbol, {}).get("segment") == "small"
    )
    check("small_cap", small, policy["max_small_cap"], current=current_small())

    count = len([w for w in weights.values() if w > 1e-9])
    current_count = len([w for w in current_weights.values() if w > 1e-9])
    check("position_count_max", count, policy["max_positions"], current=current_count)
    if count < policy["min_positions"]:
        warnings.append(
            f"Only {count} positions; policy target is {policy['min_positions']}-{policy['max_positions']} when eligible candidates exist."
        )

    if gross < policy["equity_min"] - 1e-9:
        warnings.append(
            f"Equity {gross:.4f} is below the {policy['equity_min']:.2f} minimum because eligible opportunities are limited."
        )
    else:
        check("cash_range", cash, (1 - policy["equity_max"], 1 - policy["equity_min"]), "range")
    if gross_cap is not None:
        check("governor_gross", gross, gross_cap, current=current_gross)

    for symbol, weight in weights.items():
        candidate = by_symbol.get(symbol)
        if not candidate:
            continue
        if not candidate.get("eligible") or candidate.get("stale"):
            violations.append(f"{symbol}: stale or ineligible data")
        if (
            candidate.get("instrument_type")
            and candidate["instrument_type"] not in policy["allowed_assets"]
        ):
            violations.append(f"{symbol}: asset class not allowed")
        elif not candidate.get("instrument_type"):
            warnings.append(f"{symbol}: instrument type is unavailable")

    return {
        "status": "block" if violations else "allow",
        "checks": checks,
        "violations": violations,
        "warnings": warnings,
        "weights": weights,
        "cash": cash,
        "gross": gross,
    }


def risk_kernel(
    state,
    allocation,
    candidates,
    policy,
    drawdown,
    volatility=None,
    turnover=None,
    gross_cap=None,
):
    governor_state = drawdown.get("governor", governor(policy, drawdown.get("drawdown") or 0))
    report = concentration(
        state,
        allocation.get("target", []),
        candidates,
        policy,
        governor_state,
        gross_cap=gross_cap,
    )
    by_symbol = {c["symbol"]: c for c in candidates}
    violations = list(report["violations"])
    warnings = list(report["warnings"])

    if volatility is not None:
        if volatility > policy["volatility_ceiling"] + 1e-9:
            violations.append(
                f"Portfolio volatility {volatility:.4f} exceeds {policy['volatility_ceiling']:.4f}"
            )
        elif volatility < policy["volatility_floor"] - 1e-9:
            warnings.append(
                f"Portfolio volatility {volatility:.4f} is below the {policy['volatility_floor']:.4f} aggressive band."
            )
    if turnover is not None and turnover > policy["max_turnover"] + 1e-9:
        violations.append(
            f"Turnover {turnover:.4f} exceeds {policy['max_turnover']:.4f}"
        )

    buys = [t for t in allocation.get("trades", []) if t.get("side") == "buy"]
    if governor_state["freeze_new_risk"] and buys:
        violations.append("New risk is frozen above the hard drawdown limit")
    if governor_state["allow_adds"] == "high_conviction_only":
        for trade in buys:
            candidate = by_symbol.get(trade["symbol"], {})
            if not high_conviction(candidate):
                violations.append(
                    f"{trade['symbol']}: low-conviction add blocked in the reduce band"
                )

    for trade in allocation.get("trades", []):
        candidate = by_symbol.get(trade["symbol"])
        if not candidate:
            violations.append(f"Unknown traded security: {trade['symbol']}")
            continue
        capacity = (
            candidate.get("features", {}).get("average_traded_value", 0)
            * policy["max_participation"]
        )
        if trade.get("notional", 0) > capacity + 1e-6:
            violations.append(
                f"{trade['symbol']}: order {trade.get('notional', 0):.0f} exceeds liquidity capacity {capacity:.0f}"
            )

    return {
        "status": "block" if violations else "allow",
        "checks": report["checks"],
        "violations": violations,
        "warnings": warnings,
        "weights": report["weights"],
        "cash": report["cash"],
        "gross": report["gross"],
        "volatility": volatility,
        "turnover": turnover,
        "governor": governor_state,
        "policy_hash": policy.get("hash"),
    }
