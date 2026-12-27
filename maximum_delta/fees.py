"""Itemized Groww equity delivery fee model with flat-bps fallback.

Defaults reflect typical Indian equity delivery charges (user-editable in Settings).
This is an estimate for decision support, not a broker contract note.
"""

from decimal import Decimal
from .config import settings


def _d(value) -> Decimal:
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Fee inputs must be finite")
    return result


def impact_bps(notional: float, adv: float | None = None, base_slippage_bps: float | None = None) -> float:
    base = settings.slippage_bps if base_slippage_bps is None else base_slippage_bps
    if not adv or adv <= 0 or notional <= 0:
        return float(base)
    participation = min(1.0, notional / adv)
    # Square-root market impact approximation adds modest bps for larger orders.
    return float(base) + 50.0 * (participation ** 0.5)


def trade_charges(
    side: str,
    notional: float,
    quantity: float = 0,
    adv: float | None = None,
    config=settings,
    dp_applies: bool = True,
) -> dict:
    """Return itemized Groww delivery charges + estimated slippage."""
    if side not in ("buy", "sell"):
        raise ValueError("side must be 'buy' or 'sell'")
    value = max(_d(0), _d(notional))
    if value == 0:
        return {
            "side": side,
            "notional": 0.0,
            "model": getattr(config, "fee_model", "groww_delivery"),
            "brokerage": 0.0,
            "stt": 0.0,
            "stamp_duty": 0.0,
            "exchange_charge": 0.0,
            "sebi_fee": 0.0,
            "dp_charge": 0.0,
            "gst": 0.0,
            "statutory_total": 0.0,
            "slippage": 0.0,
            "total": 0.0,
        }

    model = getattr(config, "fee_model", "groww_delivery")
    slip_bps = impact_bps(float(value), adv, getattr(config, "slippage_bps", 10))
    slippage = value * _d(slip_bps) / _d(10000)

    if model == "flat_bps":
        rate = _d(config.buy_cost_bps if side == "buy" else config.sell_cost_bps)
        stat_total = value * rate / _d(10000)
        return {
            "side": side,
            "notional": float(value),
            "model": "flat_bps",
            "brokerage": float(stat_total),
            "stt": 0.0,
            "stamp_duty": 0.0,
            "exchange_charge": 0.0,
            "sebi_fee": 0.0,
            "dp_charge": 0.0,
            "gst": 0.0,
            "statutory_total": float(stat_total),
            "slippage": float(slippage),
            "total": float(stat_total + slippage),
        }

    brokerage_rate = _d(getattr(config, "brokerage_rate", 0.001))
    brokerage_cap = _d(getattr(config, "brokerage_cap_inr", 20.0))
    brokerage = min(brokerage_cap, value * brokerage_rate)
    stt = value * _d(getattr(config, "stt_rate", 0.001))
    stamp_duty = value * _d(getattr(config, "stamp_duty_buy_rate", 0.00015)) if side == "buy" else _d(0)
    exchange_charge = value * _d(getattr(config, "exchange_charge_rate", 0.0000297))
    sebi_fee = value * _d(getattr(config, "sebi_fee_rate", 0.000001))
    dp_charge = (
        _d(getattr(config, "dp_charge_per_sell_isin", 16.5))
        if side == "sell" and dp_applies
        else _d(0)
    )
    gst_rate = _d(getattr(config, "gst_rate", 0.18))
    gst = (brokerage + exchange_charge + sebi_fee + dp_charge) * gst_rate
    statutory = brokerage + stt + stamp_duty + exchange_charge + sebi_fee + dp_charge + gst
    total = statutory + slippage
    return {
        "side": side,
        "notional": float(value),
        "model": "groww_delivery",
        "brokerage": float(brokerage),
        "stt": float(stt),
        "stamp_duty": float(stamp_duty),
        "exchange_charge": float(exchange_charge),
        "sebi_fee": float(sebi_fee),
        "dp_charge": float(dp_charge),
        "gst": float(gst),
        "statutory_total": float(statutory),
        "slippage": float(slippage),
        "slippage_bps": float(slip_bps),
        "total": float(total),
    }


def flat_cost(notional: float, side: str, config=settings) -> float:
    """Compatibility helper matching legacy allocation.costs(notional, side)."""
    bps = (config.buy_cost_bps if side == "buy" else config.sell_cost_bps) + config.slippage_bps
    return float(notional * bps / 10000)
