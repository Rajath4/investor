"""Interactive Tool-Augmented Gemini Personal Investment Advisor Chat.

Automatically runs exact deterministic tax/switch/lot calculations on any symbols
mentioned in the user's question and feeds verified facts into Gemini Flash for
a crystal-clear, conversational, numbers-backed answer.
"""

import json
import re
from pydantic import BaseModel, Field

from ..db import append, latest, records, stamp
from ..portfolio import portfolio
from ..tax import annual_summary
from .committee import call_gemini_json
from .quant_brain import scan_universe
from .settings_store import get_advisor_settings, horizon_spec
from .switch_engine import compare_hold_vs_switch


class AdvisorChatResponseSchema(BaseModel):
    answer_markdown: str
    key_takeaways: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)


def ask_personal_advisor(
    session,
    question: str,
    *,
    model_override: str | None = None,
    thinking_level_override: str | None = None,
    transport=None,
) -> dict:
    """Answer any portfolio, tax, stock, ETF, or hold-vs-switch question with exact calculations."""
    cfg = get_advisor_settings(session)
    state = portfolio(session)
    scanned = scan_universe(session)
    by_sym = {p["symbol"]: p for p in scanned}
    tax_sum = annual_summary(session)
    latest_rev = latest(session, "advisor_review", "portfolio")

    q_upper = question.upper()
    matched_symbols: list[str] = []
    for sym, prof in by_sym.items():
        short = prof["trading_symbol"].upper()
        name_u = prof["company_name"].upper()
        if (
            re.search(r"(?<![A-Z0-9])" + re.escape(short) + r"(?![A-Z0-9])", q_upper)
            or sym.upper() in q_upper
            or (len(name_u) >= 5 and name_u.split()[0] in q_upper and len(name_u.split()[0]) >= 5)
        ):
            matched_symbols.append(sym)

    holdings_map = {h["symbol"]: h for h in state["holdings"]}
    dossiers_map = {}
    for sym in set(matched_symbols) | set(holdings_map.keys()):
        lt = latest(session, "living_thesis", sym)
        if lt:
            dossiers_map[sym] = lt["data"]

    # Deterministic on-the-fly tool calculations when symbols are mentioned!
    computed_simulations = []
    held_mentioned = [s for s in matched_symbols if s in holdings_map]
    unheld_mentioned = [s for s in matched_symbols if s not in holdings_map and s in by_sym]

    if held_mentioned and unheld_mentioned:
        # User asked something like "Should I sell ABC to buy XYZ?" -> Run exact 3Y After-Tax Switch!
        h_sym = held_mentioned[0]
        c_sym = unheld_mentioned[0]
        computed_simulations.append(
            compare_hold_vs_switch(
                holding=holdings_map[h_sym],
                incumbent_profile=by_sym.get(h_sym),
                incumbent_dossier=dossiers_map.get(h_sym),
                challenger_profile=by_sym[c_sym],
                challenger_dossier=dossiers_map.get(c_sym) or by_sym[c_sym],
                tax_summary=tax_sum,
                cfg=cfg,
            )
        )
    elif unheld_mentioned and state["cash"] > 1000:
        c_sym = unheld_mentioned[0]
        computed_simulations.append(
            compare_hold_vs_switch(
                holding=None,
                cash_amount=min(state["cash"], max(state["capital"] or state["cash"], 1) * cfg.max_initial_buy_weight),
                incumbent_profile=None,
                incumbent_dossier=None,
                challenger_profile=by_sym[c_sym],
                challenger_dossier=dossiers_map.get(c_sym) or by_sym[c_sym],
                tax_summary=tax_sum,
                cfg=cfg,
            )
        )
    elif len(holdings_map) > 0 and unheld_mentioned:
        # Compare unheld stock against user's lowest-conviction holding automatically!
        weakest_h = min(
            state["holdings"],
            key=lambda h: float((dossiers_map.get(h["symbol"]) or {}).get("base_3y_cagr", 0.12)),
        )
        c_sym = unheld_mentioned[0]
        computed_simulations.append(
            compare_hold_vs_switch(
                holding=weakest_h,
                incumbent_profile=by_sym.get(weakest_h["symbol"]),
                incumbent_dossier=dossiers_map.get(weakest_h["symbol"]),
                challenger_profile=by_sym[c_sym],
                challenger_dossier=dossiers_map.get(c_sym) or by_sym[c_sym],
                tax_summary=tax_sum,
                cfg=cfg,
            )
        )

    matched_dossiers = [
        {
            "symbol": s,
            "is_held": s in holdings_map,
            "holding": holdings_map.get(s),
            "profile": {
                k: by_sym[s].get(k)
                for k in ("company_name", "sector", "instrument_type", "price", "lenses", "reverse_dcf", "forensic", "base_3y_cagr")
            }
            if s in by_sym
            else None,
            "living_thesis": dossiers_map.get(s),
            "recent_evidence": [
                {"date": e["event_time"][:10], "claim": e["data"].get("claim"), "source": e["source"]}
                for e in records(session, "evidence", s)[-4:]
            ],
        }
        for s in matched_symbols[:5]
    ]

    spec = horizon_spec(cfg)
    context_payload = {
        "user_question": question,
        "active_investment_horizon": spec["label"],
        "active_investment_horizon_key": spec["key"],
        "portfolio_summary": {
            "capital_inr": state["capital"],
            "cash_inr": state["cash"],
            "holdings": [
                {
                    "symbol": h["symbol"],
                    "quantity": h["quantity"],
                    "avg_price": round(h["average_price"], 2),
                    "current_price": h.get("current_price"),
                    "market_value_inr": h.get("market_value"),
                    "unrealized_pnl_inr": h.get("unrealized_pnl"),
                    "thesis_status": (dossiers_map.get(h["symbol"]) or {}).get("thesis_status"),
                    "expected_3y_cagr": (dossiers_map.get(h["symbol"]) or {}).get("base_3y_cagr"),
                    "verdict": (dossiers_map.get(h["symbol"]) or {}).get("one_line_verdict"),
                }
                for h in state["holdings"]
            ],
        },
        "fy_tax_context": {
            "financial_year": tax_sum.get("financial_year"),
            "realized": tax_sum.get("realized"),
            "upcoming_ltcg_lots": tax_sum.get("upcoming_ltcg", [])[:5],
            "harvest_candidates": tax_sum.get("harvest_candidates", [])[:5],
        },
        "latest_review_headline": (
            {
                "verdict": latest_rev["data"].get("verdict_code"),
                "cio_letter": (latest_rev["data"].get("cio") or {}).get("executive_letter"),
                "actions": [
                    {"type": a.get("action_type"), "headline": a.get("headline"), "why": a.get("why_plain_english")}
                    for a in latest_rev["data"].get("actions", [])
                ],
            }
            if latest_rev
            else None
        ),
        "top_market_opportunities": [
            {
                "symbol": p["symbol"],
                "name": p["company_name"],
                "type": p["instrument_type"],
                "lens": p["primary_lens"],
                "price": p["price"],
                "base_3y_cagr": p["base_3y_cagr"],
                "reverse_dcf": p["reverse_dcf"]["label"],
            }
            for p in scanned[:10]
        ],
        "matched_stock_details": matched_dossiers,
        "exact_after_tax_simulations": computed_simulations,
    }

    system_prompt = (
        "You are the user's personal high-conviction Indian equity investment advisor.\n"
        f"Active investment calculation window: {spec['label']} ({spec['key']}).\n"
        f"Mandate: Maximize after-tax wealth over the user's chosen {spec['label']} window, prefer < 10 focused positions, "
        "avoid unnecessary churn and STCG tax leakage when holding gives comparable returns, and freely consider "
        "NSE equities, ETFs (Gold/Silver/Nasdaq/Index), or tactical cash.\n"
        "Always ground every rupee, tax figure, and CAGR in the supplied JSON facts & `exact_after_tax_simulations`. "
        "Be direct, insightful, and easy to understand — give a clear recommendation first, then the exact reasoning and numbers.\n"
        "Return strict JSON matching this schema:\n"
        + json.dumps(AdvisorChatResponseSchema.model_json_schema())
    )

    chosen_model = model_override or cfg.gemini_fast_model
    chosen_thinking = thinking_level_override or cfg.gemini_thinking_level
    raw_json, meta = call_gemini_json(
        session,
        preferred_model=chosen_model,
        task_label="AdvisorChat",
        target_key="chat",
        system_prompt=system_prompt,
        user_payload=context_payload,
        cfg=cfg,
        thinking_level=chosen_thinking,
        transport=transport,
    )

    if raw_json:
        try:
            parsed = AdvisorChatResponseSchema.model_validate(raw_json)
            used_model = meta.get("model", chosen_model)
            used_thinking = meta.get("thinking_level", chosen_thinking)
            out = {
                "answer": parsed.answer_markdown,
                "key_takeaways": parsed.key_takeaways,
                "follow_up_questions": parsed.follow_up_questions,
                "simulations": computed_simulations,
                "matched_symbols": matched_symbols,
                "model_used": used_model,
                "requested_model": meta.get("requested_model", chosen_model),
                "fallback_used": bool(meta.get("fallback_used", False)),
                "fallback_reason": meta.get("fallback_reason"),
                "thinking_level": used_thinking,
                "mode": f"gemini ({used_model})",
                "cost_inr": round(float(meta.get("cost_usd") or 0.0) * cfg.usd_to_inr, 3),
                "timestamp": stamp(),
            }
            append(session, "advisor_chat", "turn", {"question": question, **out}, source="Gemini Advisor Chat")
            return out
        except Exception:
            pass

    # Deterministic smart fallback if Gemini key is absent or offline
    lines = []
    if computed_simulations:
        sim = computed_simulations[0]
        h_title = sim.get("horizon_title", "3-Year")
        h_key = sim.get("horizon_key", "3Y")
        lines.append(
            f"**{h_title} After-Tax Comparison ({sim['incumbent_symbol']} → {sim['challenger_symbol']}):** "
            f"Immediate friction is ₹{sim['total_friction_inr']:,.0f} (Tax ₹{sim['immediate_tax_inr']:,.0f} + Charges ₹{sim['sell_charges_inr'] + sim['buy_charges_inr']:,.0f}). "
            f"Projected {h_key} after-tax wealth: Hold = ₹{sim['terminal_hold_after_tax_inr']:,.0f} vs Switch = ₹{sim['terminal_switch_after_tax_inr']:,.0f} "
            f"({'Clears' if sim['clears_hurdle'] else 'Does NOT clear'} your long-term hurdle)."
        )
    elif matched_dossiers:
        for md in matched_dossiers:
            prof = md.get("profile") or {}
            th = md.get("living_thesis") or {}
            lines.append(
                f"**{md['symbol']} ({prof.get('company_name', '')})**: ₹{prof.get('price', 0):,.2f} · "
                f"Thesis: {(th.get('thesis_status') or 'tracked').upper()} · "
                f"Est. 3Y CAGR: {(th.get('base_3y_cagr') or prof.get('base_3y_cagr') or 0)*100:.1f}%/yr · "
                f"{(prof.get('reverse_dcf') or {}).get('summary', '')}"
            )
    elif latest_rev:
        lines.append((latest_rev["data"].get("cio") or {}).get("executive_letter") or "Latest review is available on the Action Desk.")
    else:
        lines.append(
            f"Portfolio holds {len(state['holdings'])} position(s) and ₹{state['cash']:,.0f} cash. "
            "Sync Groww or run an Advisor Review on the Action Desk to generate full recommendations."
        )

    fallback_out = {
        "answer": "\n\n".join(lines),
        "key_takeaways": [],
        "follow_up_questions": [
            "Which of my holdings has the strongest 3-year compounding outlook?",
            "Are any of my profitable lots close to turning LTCG?",
            "What are the top 3 stocks or ETFs on the radar right now?",
        ],
        "simulations": computed_simulations,
        "matched_symbols": matched_symbols,
        "fallback_used": False,
        "mode": "deterministic_local",
        "cost_inr": 0.0,
        "timestamp": stamp(),
    }
    append(session, "advisor_chat", "turn", {"question": question, **fallback_out}, source="Local Advisor Fallback")
    return fallback_out
