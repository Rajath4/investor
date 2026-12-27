"""Unified Decimal-precision FIFO lot, ledger replay, and Indian equity tax engine.

Single source of truth shared by portfolio accounting, tax summaries, allocation,
backtesting, and the on-demand forensic audit drawer.
"""

from datetime import datetime, timezone
from decimal import Decimal
from .config import settings

EPS = Decimal("1e-8")


def dec(value) -> Decimal:
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Amounts must be finite")
    return result


def parse_utc(value) -> datetime:
    if isinstance(value, datetime):
        return (
            value.replace(tzinfo=timezone.utc)
            if value.tzinfo is None
            else value.astimezone(timezone.utc)
        )
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return (
        dt.replace(tzinfo=timezone.utc)
        if dt.tzinfo is None
        else dt.astimezone(timezone.utc)
    )


def anniversary(value: datetime) -> datetime:
    value = parse_utc(value)
    try:
        return value.replace(year=value.year + 1)
    except ValueError:
        return value.replace(year=value.year + 1, day=28)


def financial_year_bounds(year=None, as_of=None):
    as_of = parse_utc(as_of) if as_of else datetime.now(timezone.utc)
    if year is None:
        start_year = as_of.year if as_of.month >= 4 else as_of.year - 1
    elif isinstance(year, str) and "-" in year:
        start_year = int(year.split("-", 1)[0])
    else:
        start_year = int(year)
    start = datetime(start_year, 4, 1, tzinfo=timezone.utc)
    end = datetime(start_year + 1, 4, 1, tzinfo=timezone.utc)
    return start, end, f"{start_year}-{str(start_year + 1)[-2:]}"


def replay_ledger(events, allow_negative_cash=False, fy_start=None, fy_end=None):
    """Exact Decimal FIFO replay producing cash, holdings, lots, and optional FY realized slices."""
    cash = dec(0)
    contributed = dec(0)
    realized = dec(0)
    dividends = dec(0)
    fy_dividends = dec(0)
    fees = dec(0)
    lots: dict[str, list[dict]] = {}
    realized_slices: list[dict] = []

    start_dt = parse_utc(fy_start) if fy_start else None
    end_dt = parse_utc(fy_end) if fy_end else None

    for idx, event in enumerate(events):
        d = event["data"]
        kind = d["type"]
        symbol = d.get("symbol", "")
        ts = parse_utc(event["event_time"])
        if end_dt is not None and ts >= end_dt:
            continue
        amount = dec(d.get("amount", 0))
        fee = dec(d.get("fee", 0))
        quantity = dec(d.get("quantity", 0))
        price = dec(d.get("price", 0))
        if min(amount, fee, quantity, price) < 0:
            raise ValueError("Amounts, prices and quantities cannot be negative")

        in_fy = (start_dt is None or ts >= start_dt) and (end_dt is None or ts < end_dt)

        if kind == "contribution":
            cash += amount
            contributed += amount
        elif kind == "withdrawal":
            cash -= amount
            contributed -= amount
        elif kind == "dividend":
            cash += amount
            dividends += amount
            if in_fy:
                fy_dividends += amount
        elif kind in ("fee", "tax"):
            cash -= amount
            fees += amount
        elif kind == "buy":
            if not symbol or quantity <= 0 or price <= 0:
                raise ValueError("Buy requires symbol, positive quantity and price")
            cash -= quantity * price + fee
            lots.setdefault(symbol, []).append(
                {
                    "lot_id": event.get("id") or event.get("key") or f"{symbol}:{idx}",
                    "reference": event.get("key") or "",
                    "quantity": quantity,
                    "price": price + fee / quantity,
                    "unit_price_raw": price,
                    "buy_fee": fee,
                    "date": event["event_time"],
                }
            )
            fees += fee
        elif kind == "sell":
            if quantity <= 0 or price <= 0:
                raise ValueError("Sell requires positive quantity and price")
            owned = lots.get(symbol, [])
            if sum((x["quantity"] for x in owned), dec(0)) + EPS < quantity:
                raise ValueError("Cannot sell more than held")
            left = quantity
            gross_proceeds = quantity * price
            net_proceeds = gross_proceeds - fee
            cost_total = dec(0)
            for lot in owned:
                used = min(left, lot["quantity"])
                if used <= 0:
                    continue
                lot_cost = used * lot["price"]
                # Exact proportional allocation of sell fee across FIFO tranches.
                lot_proceeds = (
                    net_proceeds * (used * price / gross_proceeds)
                    if gross_proceeds > 0
                    else dec(0)
                )
                lot_gain = lot_proceeds - lot_cost
                long_term = ts > anniversary(parse_utc(lot["date"]))
                cost_total += lot_cost
                lot["quantity"] -= used
                left -= used
                if in_fy:
                    realized_slices.append(
                        {
                            "symbol": symbol,
                            "sale_date": ts.isoformat(),
                            "sale_reference": event.get("key") or "",
                            "sale_record_id": event.get("id") or "",
                            "quantity": float(used),
                            "term": "long" if long_term else "short",
                            "holding_days": max(
                                0, (ts - parse_utc(lot["date"])).days
                            ),
                            "proceeds": float(lot_proceeds),
                            "cost": float(lot_cost),
                            "gain": float(lot_gain),
                            "sell_fee_allocated": float(fee * (used / quantity)),
                            "acquisition_date": lot["date"],
                            "acquisition_price": float(lot["price"]),
                            "source_lot": lot["lot_id"],
                        }
                    )
                if left <= EPS:
                    break
            lots[symbol] = [x for x in owned if x["quantity"] > EPS]
            cash += net_proceeds
            realized += net_proceeds - cost_total
            fees += fee
        elif kind == "split":
            ratio = dec(d.get("ratio", 0))
            if ratio <= 0 or not lots.get(symbol):
                raise ValueError(
                    "Split requires a positive ratio and an existing holding"
                )
            for lot in lots[symbol]:
                lot["quantity"] *= ratio
                lot["price"] /= ratio
        else:
            raise ValueError(f"Unsupported ledger event: {kind}")
        if not allow_negative_cash and cash < 0:
            raise ValueError("Transaction would overdraw cash")

    holdings = []
    for symbol, owned in lots.items():
        active = [x for x in owned if x["quantity"] > EPS]
        q = sum((x["quantity"] for x in active), dec(0))
        if q > 0:
            cost = sum((x["quantity"] * x["price"] for x in active), dec(0))
            holdings.append(
                {
                    "symbol": symbol,
                    "quantity": float(q),
                    "cost_basis": float(cost),
                    "average_price": float(cost / q),
                    "lots": [
                        {
                            "lot_id": x["lot_id"],
                            "reference": x["reference"],
                            "quantity": float(x["quantity"]),
                            "price": float(x["price"]),
                            "date": x["date"],
                        }
                        for x in active
                    ],
                }
            )
    return {
        "cash": float(cash),
        "net_contributions": float(contributed),
        "realized_pnl": float(realized),
        "dividends": float(dividends),
        "fy_dividends": float(fy_dividends),
        "fees": float(fees),
        "holdings": holdings,
        "realized_slices": realized_slices,
    }


def apply_indian_equity_offsets(
    stcg: Decimal,
    stcl: Decimal,
    ltcg: Decimal,
    ltcl: Decimal,
    exemption_remaining: Decimal,
    config=settings,
) -> dict:
    """Apply Indian equity STCL/LTCL set-off order and annual LTCG exemption."""
    stcg_net = stcg
    stcl_left = stcl
    off_st = min(stcg_net, stcl_left)
    stcg_net -= off_st
    stcl_left -= off_st

    ltcg_net = ltcg
    ltcl_left = ltcl
    off_st_lt = min(ltcg_net, stcl_left)
    ltcg_net -= off_st_lt
    stcl_left -= off_st_lt

    off_lt = min(ltcg_net, ltcl_left)
    ltcg_net -= off_lt
    ltcl_left -= off_lt

    exemption_used = min(exemption_remaining, ltcg_net)
    taxable_ltcg = max(dec(0), ltcg_net - exemption_used)
    mult = (dec(1) + dec(config.cess_rate)) * (dec(1) + dec(config.surcharge_rate))
    stcg_tax = stcg_net * dec(config.stcg_rate) * mult
    ltcg_tax = taxable_ltcg * dec(config.ltcg_rate) * mult
    total_tax = stcg_tax + ltcg_tax
    return {
        "short_term_gains": float(stcg),
        "short_term_losses": float(stcl),
        "long_term_gains": float(ltcg),
        "long_term_losses": float(ltcl),
        "short_term_net_taxable": float(stcg_net),
        "long_term_net_taxable": float(ltcg_net),
        "short_term_loss_carry_forward": float(stcl_left),
        "long_term_loss_carry_forward": float(ltcl_left),
        "exemption_used": float(exemption_used),
        "exemption_remaining_after": float(max(dec(0), exemption_remaining - exemption_used)),
        "taxable_ltcg": float(taxable_ltcg),
        "stcg_tax": float(stcg_tax),
        "ltcg_tax": float(ltcg_tax),
        "estimated_tax": float(total_tax),
    }


def simulate_sale_tax(
    lots,
    quantity,
    price,
    sell_date,
    exemption: float = 0.0,
    config=settings,
    existing_fy: dict | None = None,
) -> float:
    """Exact Decimal FIFO tax for selling `quantity` shares of a security."""
    qty = dec(quantity)
    if qty <= 0:
        return 0.0
    sell_price = dec(price)
    dt = parse_utc(sell_date)
    stcg = dec((existing_fy or {}).get("short_term_gains", 0))
    stcl = dec((existing_fy or {}).get("short_term_losses", 0))
    ltcg = dec((existing_fy or {}).get("long_term_gains", 0))
    ltcl = dec((existing_fy or {}).get("long_term_losses", 0))
    rem = qty
    new_stcg = dec(0)
    new_ltcg = dec(0)
    for lot in lots:
        used = min(rem, dec(lot["quantity"]))
        if used <= 0:
            continue
        gain = (sell_price - dec(lot["price"])) * used
        is_lt = dt > anniversary(parse_utc(lot["date"]))
        if existing_fy is None:
            # Incremental standalone conservative mode (no loss cross-offset unless FY passed).
            if gain > 0:
                if is_lt:
                    new_ltcg += gain
                else:
                    new_stcg += gain
        else:
            if is_lt:
                if gain >= 0:
                    ltcg += gain
                else:
                    ltcl += -gain
            else:
                if gain >= 0:
                    stcg += gain
                else:
                    stcl += -gain
        rem -= used
        if rem <= EPS:
            break
    if rem > EPS:
        raise ValueError("Insufficient tax lots")
    if existing_fy is None:
        return apply_indian_equity_offsets(
            new_stcg, dec(0), new_ltcg, dec(0), dec(exemption), config
        )["estimated_tax"]
    before = apply_indian_equity_offsets(
        dec(existing_fy.get("short_term_gains", 0)),
        dec(existing_fy.get("short_term_losses", 0)),
        dec(existing_fy.get("long_term_gains", 0)),
        dec(existing_fy.get("long_term_losses", 0)),
        dec(exemption),
        config,
    )["estimated_tax"]
    after = apply_indian_equity_offsets(stcg, stcl, ltcg, ltcl, dec(exemption), config)[
        "estimated_tax"
    ]
    return max(0.0, after - before)


def lot_countdown(open_lots: list[dict], as_of=None, config=settings) -> dict:
    """Identify lots approaching LTCG (365-day cliff) and tax-loss harvesting candidates."""
    today = parse_utc(as_of) if as_of else datetime.now(timezone.utc)
    mult = float((dec(1) + dec(config.cess_rate)) * (dec(1) + dec(config.surcharge_rate)))
    upcoming_ltcg = []
    harvest_candidates = []
    for lot in open_lots:
        acq = parse_utc(lot["acquisition_date"])
        anniv = anniversary(acq)
        days_to_ltcg = max(0, (anniv - today).days)
        gain = float(lot.get("unrealized_gain", 0))
        is_long = today > anniv
        stcg_tax = max(0.0, gain) * float(config.stcg_rate) * mult
        ltcg_tax = max(0.0, gain) * float(config.ltcg_rate) * mult
        savings_if_wait = max(0.0, stcg_tax - ltcg_tax) if not is_long and gain > 0 else 0.0
        enriched = {
            **lot,
            "ltcg_date": anniv.isoformat(),
            "days_to_ltcg": days_to_ltcg,
            "tax_if_sold_today": stcg_tax if not is_long else ltcg_tax,
            "tax_savings_if_wait": savings_if_wait,
        }
        if not is_long and gain > 0 and days_to_ltcg <= 60:
            upcoming_ltcg.append(enriched)
        if gain < 0:
            harvest_candidates.append(
                {
                    **enriched,
                    "tax_shield_estimate": (
                        -gain * float(config.ltcg_rate if is_long else config.stcg_rate) * mult
                    ),
                }
            )
    upcoming_ltcg.sort(key=lambda x: x["days_to_ltcg"])
    harvest_candidates.sort(key=lambda x: x["unrealized_gain"])
    return {
        "upcoming_ltcg": upcoming_ltcg,
        "harvest_candidates": harvest_candidates,
    }
