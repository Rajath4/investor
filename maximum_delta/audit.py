"""On-demand forensic lineage, time-travel snapshot diffs, and quick-jump search."""

from .config import settings
from .db import latest, record_by_id, records
from .fees import trade_charges
from .portfolio import portfolio
from .tax import annual_summary


def trace_entity(session, entity_type: str, entity_id: str) -> dict:
    """Resolve a unified 3-tab forensic audit payload (Summary, Evidence/Lots, Raw Trail)."""
    et = entity_type.lower()

    if et == "record":
        rec = record_by_id(session, entity_id)
        if not rec:
            raise ValueError("Record not found")
        return {
            "entity_type": "record",
            "id": entity_id,
            "title": f"{rec['kind']} · {rec['key']}",
            "summary": f"Immutable record from {rec['source']} (revision {rec['revision']}).",
            "formula": None,
            "evidence": [],
            "raw_records": [rec],
        }

    if et == "holding":
        sym = entity_id.upper()
        state = portfolio(session)
        h = next((x for x in state["holdings"] if x["symbol"] == sym), None)
        if not h:
            raise ValueError(f"Holding {sym} not found in current ledger")
        price_rec = latest(session, "price", sym)
        ledger_recs = [r for r in records(session, "ledger") if r["data"].get("symbol") == sym]
        pnl = h.get("unrealized_pnl")
        return {
            "entity_type": "holding",
            "id": sym,
            "title": f"{sym} Position",
            "summary": (
                f"{h['quantity']:g} shares held at avg ₹{h['average_price']:,.2f} "
                f"(cost basis ₹{h['cost_basis']:,.2f})."
                + (f" Current price ₹{h['current_price']:,.2f}; unrealized P&L ₹{pnl:,.2f}." if pnl is not None else " Missing live price.")
            ),
            "formula": (
                f"Unrealized P&L = ({h['current_price']:,.2f} × {h['quantity']:g}) − {h['cost_basis']:,.2f} = ₹{pnl:,.2f}"
                if pnl is not None
                else None
            ),
            "evidence": [
                {"kind": "lot", "label": f"Lot {i + 1}", "detail": lot}
                for i, lot in enumerate(h.get("lots", []))
            ],
            "raw_records": ([price_rec] if price_rec else []) + ledger_recs[-15:],
        }

    if et == "decision":
        dec = next((r for r in records(session, "decision") if r["id"] == entity_id), None)
        if not dec:
            raise ValueError("Decision not found")
        d = dec["data"]
        alloc = d.get("allocation") or {}
        approval = latest(session, "approval", entity_id)
        return {
            "entity_type": "decision",
            "id": entity_id,
            "title": f"Portfolio Review · {dec['event_time'][:10]}",
            "summary": alloc.get("reason") or ("Blocked: " + "; ".join(d.get("blockers", []))),
            "formula": (
                f"Optimizer={alloc.get('optimizer', 'legacy')} · Gross={alloc.get('gross_exposure', 0):.1%} · "
                f"Est. Cost=₹{alloc.get('estimated_cost', 0):,.2f} · Est. Tax=₹{alloc.get('estimated_tax', 0):,.2f}"
                if alloc
                else None
            ),
            "evidence": [
                {"kind": "trade", "label": f"{t['side'].upper()} {t['symbol']}", "detail": t}
                for t in alloc.get("trades", [])
            ]
            + [
                {"kind": "approval", "label": f"Response: {approval['data']['action']}", "detail": approval["data"]}
                for _ in ([1] if approval else [])
            ],
            "raw_records": [dec] + ([approval] if approval else []),
            "hashes": d.get("reproducibility"),
        }

    if et == "trade":
        # entity_id format: "<decision_id>:<symbol>" or "<symbol>"
        if ":" in entity_id and not entity_id.startswith(("NSE:", "BSE:")):
            dec_id, sym = entity_id.split(":", 1)
            dec = next((r for r in records(session, "decision") if r["id"] == dec_id), None)
        else:
            dec = latest(session, "decision")
            sym = entity_id
        if not dec:
            raise ValueError("No decision found")
        alloc = dec["data"].get("allocation") or {}
        trade = next((t for t in alloc.get("trades", []) if t["symbol"] == sym), None)
        if not trade:
            raise ValueError(f"Trade for {sym} not found in decision")
        ev_recs = [record_by_id(session, eid) for eid in trade.get("evidence_ids", [])]
        ev_recs = [r for r in ev_recs if r]
        breakdown = trade.get("charge_breakdown") or trade_charges(
            trade["side"], trade["notional"], quantity=trade["quantity"], config=settings
        )
        return {
            "entity_type": "trade",
            "id": entity_id,
            "title": f"{trade['side'].upper()} {trade['quantity']:g} {sym}",
            "summary": trade.get("reason", ""),
            "formula": (
                f"Notional=₹{trade['notional']:,.2f} · Fees=₹{trade['estimated_cost']:,.2f} · "
                f"Tax=₹{trade['estimated_tax']:,.2f} · Net Edge={trade.get('expected_post_tax_edge', 0):.2%}"
            ),
            "evidence": [
                {"kind": "fee_breakdown", "label": "Groww Charge Breakdown", "detail": breakdown},
                {"kind": "bull", "label": "Bull Claims", "detail": trade.get("bull_case", [])},
                {"kind": "bear", "label": "Bear Claims", "detail": trade.get("bear_case", [])},
            ],
            "raw_records": [dec] + ev_recs[:10],
        }

    if et == "tax":
        summary = annual_summary(session, int(entity_id) if entity_id.isdigit() else None)
        r = summary["realized"]
        return {
            "entity_type": "tax",
            "id": summary["financial_year"],
            "title": f"FY {summary['financial_year']} Estimated Tax",
            "summary": (
                f"STCG Net ₹{r['short_term_net_taxable']:,.0f} × {settings.stcg_rate:.1%} + "
                f"Taxable LTCG ₹{r['taxable_ltcg']:,.0f} × {settings.ltcg_rate:.1%} (after ₹{r['exemption_used']:,.0f} exemption)."
            ),
            "formula": (
                f"Tax = (₹{r['short_term_net_taxable']:,.2f}×{settings.stcg_rate} + "
                f"₹{r['taxable_ltcg']:,.2f}×{settings.ltcg_rate}) × (1+{settings.cess_rate}) × (1+{settings.surcharge_rate}) = ₹{r['estimated_tax']:,.2f}"
            ),
            "evidence": [
                {"kind": "realized_slice", "label": f"{t['symbol']} ({t['term']})", "detail": t}
                for t in summary["trades"][:25]
            ],
            "raw_records": [
                {"kind": "assumptions", "data": summary["assumptions"]}
            ],
        }

    if et == "thesis":
        sym = entity_id.upper()
        all_theses = records(session, "thesis", sym)
        if not all_theses:
            raise ValueError(f"No thesis recorded for {sym}")
        latest_t = all_theses[-1]
        return {
            "entity_type": "thesis",
            "id": sym,
            "title": f"{sym} Living Thesis (v{len(all_theses)})",
            "summary": latest_t["data"].get("why_owned", ""),
            "formula": f"Status={latest_t['data'].get('status')} · Versions={len(all_theses)}",
            "evidence": [
                {"kind": "bull_case", "label": "Bull Case", "detail": latest_t["data"].get("bull_case")},
                {"kind": "bear_case", "label": "Bear Case", "detail": latest_t["data"].get("bear_case")},
                {"kind": "breakers", "label": "Thesis Breakers", "detail": latest_t["data"].get("thesis_breakers", [])},
            ],
            "raw_records": all_theses[-5:][::-1],
        }

    if et == "metric":
        key = entity_id.lower()
        from .service import dashboard

        dash = dashboard(session)
        p = dash["portfolio"]
        rb = dash["risk_budget"]
        if key == "capital":
            return {
                "entity_type": "metric",
                "id": key,
                "title": "Total Portfolio Value",
                "summary": f"Cash ₹{p['cash']:,.2f} plus market value of {len(p['holdings'])} holdings.",
                "formula": f"Capital = Cash (₹{p['cash']:,.2f}) + Holdings Value = ₹{p['capital']:,.2f}" if p["capital"] is not None else "Missing market prices",
                "evidence": [{"kind": "holding", "label": h["symbol"], "detail": h} for h in p["holdings"]],
                "raw_records": records(session, "ledger")[-10:],
            }
        if key == "drawdown":
            return {
                "entity_type": "metric",
                "id": key,
                "title": "Drawdown Budget & Governor",
                "summary": rb["governor"]["reason"],
                "formula": (
                    f"Drawdown = 1 − ({rb['current']:.4f} / {rb['peak']:.4f}) = {rb['drawdown']:.2%} (Budget {rb['budget']:.0%}, Hard {rb['hard_limit']:.0%})"
                    if rb.get("drawdown") is not None
                    else "Requires at least 2 valuation points."
                ),
                "evidence": [{"kind": "governor", "label": f"Level: {rb['governor']['level']}", "detail": rb["governor"]}],
                "raw_records": [rb],
            }
        return {
            "entity_type": "metric",
            "id": key,
            "title": f"Metric · {entity_id}",
            "summary": "Computed deterministically from local ledger and market records.",
            "formula": None,
            "evidence": [],
            "raw_records": [dash.get("policy") or {}],
        }

    raise ValueError(f"Unsupported entity_type: {entity_type}")


def snapshot_diff(session, from_id: str, to_id: str) -> dict:
    """Compare two decisions side by side: holdings, cash, trades, policy, and signals."""
    all_decisions = records(session, "decision")
    by_id = {d["id"]: d for d in all_decisions}
    a = by_id.get(from_id)
    b = by_id.get(to_id)
    if not a or not b:
        raise ValueError("One or both decision IDs were not found")

    def h_map(dec):
        return {
            h["symbol"]: h
            for h in (dec["data"].get("portfolio_before") or {}).get("holdings", [])
        }

    ha, hb = h_map(a), h_map(b)
    holding_changes = []
    for sym in sorted(ha.keys() | hb.keys()):
        qa = ha.get(sym, {}).get("quantity", 0)
        qb = hb.get(sym, {}).get("quantity", 0)
        va = ha.get(sym, {}).get("market_value") or 0
        vb = hb.get(sym, {}).get("market_value") or 0
        if qa != qb or abs(va - vb) > 0.01:
            holding_changes.append(
                {
                    "symbol": sym,
                    "qty_from": qa,
                    "qty_to": qb,
                    "qty_delta": qb - qa,
                    "value_from": va,
                    "value_to": vb,
                    "value_delta": vb - va,
                }
            )

    cash_a = (a["data"].get("portfolio_before") or {}).get("cash", 0)
    cash_b = (b["data"].get("portfolio_before") or {}).get("cash", 0)
    cap_a = (a["data"].get("portfolio_before") or {}).get("capital") or 0
    cap_b = (b["data"].get("portfolio_before") or {}).get("capital") or 0
    return {
        "from": {"id": a["id"], "event_time": a["event_time"], "status": a["data"]["status"]},
        "to": {"id": b["id"], "event_time": b["event_time"], "status": b["data"]["status"]},
        "cash_delta": cash_b - cash_a,
        "capital_delta": cap_b - cap_a,
        "policy_changed": (
            (a["data"].get("reproducibility") or {}).get("policy_hash")
            != (b["data"].get("reproducibility") or {}).get("policy_hash")
        ),
        "data_changed": (
            (a["data"].get("reproducibility") or {}).get("data_hash")
            != (b["data"].get("reproducibility") or {}).get("data_hash")
        ),
        "holding_changes": holding_changes,
    }


def quick_search(session, query: str, limit: int = 15) -> list[dict]:
    """Power the global ⌘K quick jump palette across securities, decisions, and documents."""
    q = (query or "").strip().lower()
    if not q:
        return []
    hits = []
    for inst in records(session, "instrument"):
        d = inst["data"]
        hay = f"{inst['key']} {d.get('company_name', '')} {d.get('sector', '')} {d.get('isin', '')}".lower()
        if q in hay:
            hits.append(
                {
                    "type": "security",
                    "id": inst["key"],
                    "title": f"{inst['key']} — {d.get('company_name', '')}",
                    "subtitle": d.get("sector", "Equity"),
                    "href": f"/securities/{inst['key']}",
                }
            )
    for dec in reversed(records(session, "decision")[-30:]):
        label = f"Decision {dec['event_time'][:10]} ({dec['data']['status']})"
        if q in label.lower() or q in dec["id"].lower():
            hits.append(
                {
                    "type": "decision",
                    "id": dec["id"],
                    "title": label,
                    "subtitle": dec["id"][:12],
                    "href": f"/journal?focus={dec['id']}",
                }
            )
    for doc in reversed(records(session, "document")[-30:]):
        title = doc["data"].get("title", doc["key"])
        if q in title.lower() or q in doc["key"].lower():
            hits.append(
                {
                    "type": "document",
                    "id": doc["id"],
                    "title": title,
                    "subtitle": f"Document · {doc['key']}",
                    "href": f"/securities/{doc['key']}",
                }
            )
    return hits[:limit]
