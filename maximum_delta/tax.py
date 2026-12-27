import csv
from io import StringIO
from .config import settings
from .db import now, records, stamp
from .lots import (
    anniversary,
    apply_indian_equity_offsets,
    dec,
    financial_year_bounds,
    lot_countdown,
    parse_utc,
    replay_ledger,
)
from .portfolio import portfolio


def annual_summary(session, year=None, as_of=None):
    as_of_dt = parse_utc(as_of) if as_of else now()
    start, end, label = financial_year_bounds(year, as_of_dt)
    # Use min(as_of, end) consistently for BOTH realized and unrealized views
    # so past-year summaries never mix FY realized gains with today's open lots.
    effective_cutoff = min(as_of_dt, end)
    events = records(session, "ledger", cutoff=stamp(effective_cutoff))
    replayed = replay_ledger(events, fy_start=start, fy_end=end)
    realized = replayed["realized_slices"]
    dividends = replayed["fy_dividends"]

    stcg = sum((dec(r["gain"]) for r in realized if r["term"] == "short" and r["gain"] > 0), dec(0))
    stcl = sum((dec(-r["gain"]) for r in realized if r["term"] == "short" and r["gain"] < 0), dec(0))
    ltcg = sum((dec(r["gain"]) for r in realized if r["term"] == "long" and r["gain"] > 0), dec(0))
    ltcl = sum((dec(-r["gain"]) for r in realized if r["term"] == "long" and r["gain"] < 0), dec(0))

    offsets = apply_indian_equity_offsets(
        stcg, stcl, ltcg, ltcl, dec(settings.ltcg_exemption_remaining), settings
    )

    state = portfolio(session, stamp(effective_cutoff))
    unrealized = {
        "short": {"gain": 0.0, "proceeds": 0.0, "cost": 0.0},
        "long": {"gain": 0.0, "proceeds": 0.0, "cost": 0.0},
    }
    open_lots = []
    for holding in state["holdings"]:
        price = holding.get("current_price")
        if price is None:
            continue
        for lot in holding["lots"]:
            acq_date = parse_utc(lot["date"])
            gain = (price - lot["price"]) * lot["quantity"]
            term = "long" if effective_cutoff > anniversary(acq_date) else "short"
            unrealized[term]["gain"] += gain
            unrealized[term]["proceeds"] += price * lot["quantity"]
            unrealized[term]["cost"] += lot["price"] * lot["quantity"]
            open_lots.append(
                {
                    "symbol": holding["symbol"],
                    "lot_id": lot.get("lot_id"),
                    "quantity": lot["quantity"],
                    "acquisition_date": lot["date"],
                    "acquisition_price": lot["price"],
                    "current_price": price,
                    "unrealized_gain": gain,
                    "term": term,
                }
            )

    countdown = lot_countdown(open_lots, as_of=effective_cutoff, config=settings)
    return {
        "financial_year": label,
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "as_of": effective_cutoff.isoformat(),
        "realized": {
            **offsets,
            "proceeds": sum(r["proceeds"] for r in realized),
            "cost": sum(r["cost"] for r in realized),
            "net_gain": sum(r["gain"] for r in realized),
        },
        "unrealized": unrealized,
        "dividends": dividends,
        "trades": realized,
        "open_lots": open_lots,
        "upcoming_ltcg": countdown["upcoming_ltcg"],
        "harvest_candidates": countdown["harvest_candidates"],
        "assumptions": {
            "method": "FIFO (Decimal)",
            "long_term_rule": "held for more than 12 calendar months",
            "stcg_rate": settings.stcg_rate,
            "ltcg_rate": settings.ltcg_rate,
            "cess_rate": settings.cess_rate,
            "surcharge_rate": settings.surcharge_rate,
            "exemption_remaining_configured": settings.ltcg_exemption_remaining,
            "note": "Estimate only; does not file a return, model every surcharge cap, dividend tax, grandfathering or advance tax.",
        },
    }


def export_csv(summary: dict) -> str:
    """CA-ready CSV export containing every realized FIFO lot slice and open lot."""
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "section",
            "symbol",
            "term",
            "quantity",
            "acquisition_date",
            "acquisition_price",
            "sale_date",
            "proceeds",
            "cost",
            "gain",
            "sell_fee_allocated",
            "source_lot",
        ]
    )
    for r in summary.get("trades", []):
        writer.writerow(
            [
                "realized",
                r["symbol"],
                r["term"],
                r["quantity"],
                r["acquisition_date"],
                f"{r['acquisition_price']:.4f}",
                r["sale_date"],
                f"{r['proceeds']:.2f}",
                f"{r['cost']:.2f}",
                f"{r['gain']:.2f}",
                f"{r.get('sell_fee_allocated', 0):.2f}",
                r.get("source_lot", ""),
            ]
        )
    for lot in summary.get("open_lots", []):
        writer.writerow(
            [
                "open_lot",
                lot["symbol"],
                lot["term"],
                lot["quantity"],
                lot["acquisition_date"],
                f"{lot['acquisition_price']:.4f}",
                "",
                f"{lot['current_price'] * lot['quantity']:.2f}",
                f"{lot['acquisition_price'] * lot['quantity']:.2f}",
                f"{lot['unrealized_gain']:.2f}",
                "",
                lot.get("lot_id", ""),
            ]
        )
    return buf.getvalue()
