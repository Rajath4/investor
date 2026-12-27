"""Decision Trail & Agent Audit aggregator for Maximum Delta v2.

Produces glass-box explanations for:
1. Market Finder Selection Funnel (universe -> liquidity -> shortlist -> fundamentals -> news/AI -> swaps)
2. Per-stock 5-stage Committee & AI Picker trail (for both Portfolio Review & Stock Dossier Drawer)
3. Technical Agent Performance & Telemetry aggregated from SQLite `model_usage` records
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from ..db import latest, records
from ..portfolio import portfolio
from ..tax import annual_summary
from .committee import monthly_ai_spend_usd
from .market_finder import (
    HORIZON_KEYS,
    HORIZON_STRATEGY,
    build_swap_report,
    latest_run as latest_finder_run,
)
from .quant_brain import scan_universe
from .review_engine import enrich_holdings_with_intelligence
from .settings_store import get_advisor_settings

AGENT_TASK_LABELS: dict[str, str] = {
    "FinderMemo": "Market Discovery AI Strategist",
    "StockCommittee": "Equity Research Committee",
    "CIOPortfolioSynthesis": "Chief Investment Officer (CIO)",
    "AdvisorChat": "Portfolio Q&A Advisor",
}

TASK_ROLES_PLAYED: dict[str, list[str]] = {
    "FinderMemo": [
        "Macro & Policy Strategist",
        "Fundamental Screener",
        "Risk & Trap Detector",
        "Swap & Tax Strategist",
    ],
    "StockCommittee": [
        "Filing & Catalyst Analyst",
        "Growth & Moat Analyst",
        "Devil's Advocate",
    ],
    "CIOPortfolioSynthesis": ["Chief Investment Officer (CIO)"],
    "AdvisorChat": ["Portfolio Q&A Advisor"],
}

ROLE_KEY_LABELS: dict[str, str] = {
    "filing_extractor": "Filing & Catalyst Analyst",
    "growth_analyst": "Growth & Moat Analyst",
    "devils_advocate": "Devil's Advocate",
}

TASK_EXECUTION_MODE: dict[str, tuple[str, str]] = {
    "StockCommittee": ("Single-call 3-role debate", "StockCommitteeSchema"),
    "FinderMemo": ("Single-call 4-role synthesis", "FinderMemo"),
    "CIOPortfolioSynthesis": ("Dedicated sequential stage", "CIOPortfolioSynthesisSchema"),
    "AdvisorChat": ("Dedicated on-demand Q&A call", "AdvisorChatResponseSchema"),
}

AGENT_EXECUTION_PATTERN: dict[str, str] = {
    "groww_sync": "Deterministic Local Engine",
    "quant_forensic": "Deterministic Local Engine",
    "materiality_cache": "Deterministic Local Engine",
    "switch_engine": "Deterministic Local Engine",
    "filing_extractor": "Single-call 3-role Gemini JSON",
    "growth_analyst": "Single-call 3-role Gemini JSON",
    "devils_advocate": "Single-call 3-role Gemini JSON",
    "cio": "Dedicated Sequential Gemini Call",
    "finder_picker": "Single-call 4-role Gemini JSON",
    "advisor_chat": "Dedicated On-Demand Gemini Call",
}


def _build_technical_meta(norm: dict) -> dict:
    exec_mode, schema_name = TASK_EXECUTION_MODE.get(norm["task"], ("AI call", "JSON"))
    in_tok = int(norm.get("input_tokens") or 0)
    out_tok = int(norm.get("output_tokens") or 0)
    lat = float(norm.get("latency_sec") or 0.0)
    return {
        "schema_name": schema_name,
        "execution_mode": exec_mode,
        "requested_model": norm["requested_model"],
        "actual_model": norm["model"],
        "thinking_level": norm["thinking_level"],
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "tokens_per_sec": round(out_tok / max(0.05, lat), 1) if out_tok else 0.0,
        "latency_sec": lat,
        "cost_usd": float(norm.get("cost_usd") or 0.0),
        "cost_inr": float(norm.get("cost_inr") or 0.0),
        "fallback_used": bool(norm.get("fallback_used", False)),
    }


def _stock_committee_role_outputs(td: dict) -> list[dict]:
    if not td:
        return []
    afb = td.get("agent_feedback") or {}
    catalysts = list(td.get("catalysts") or [])
    bull_pts = list(td.get("bull_case_points") or [])
    bear_pts = list(td.get("bear_case_points") or [])
    breakers = list(td.get("thesis_breakers") or [])
    ruin = td.get("permanent_loss_risk") or "unknown"

    filing_stmt = (
        afb.get("filing_extractor")
        or td.get("narrative_delta_qoq")
        or (f"Key catalyst: {catalysts[0]}" if catalysts else "No material filing delta recorded.")
    )
    growth_stmt = (
        afb.get("growth_analyst")
        or td.get("why_plain_english")
        or (bull_pts[0] if bull_pts else td.get("one_line_verdict") or "Growth view pending.")
    )
    da_fallback = (
        bear_pts[0]
        if bear_pts
        else (f"Permanent-loss risk rated {ruin}." + (f" Exit trigger: {breakers[0]}" if breakers else ""))
    )
    da_stmt = afb.get("devils_advocate") or da_fallback
    return [
        {"role": "Filing & Catalyst Analyst", "stance": "neutral", "statement": str(filing_stmt)},
        {"role": "Growth & Moat Analyst", "stance": "bullish", "statement": str(growth_stmt)},
        {"role": "Devil's Advocate", "stance": "bearish", "statement": str(da_stmt)},
    ]


def _finder_memo_role_outputs(fd: dict, trading_sym: str | None = None) -> list[dict]:
    memo = (fd or {}).get("memo") or {}
    if not memo:
        return []
    fh = memo.get("focus_horizon") or fd.get("focus_horizon") or "1Y"
    picks_h = (fd.get("picks") or {}).get(fh) or []

    if not trading_sym:
        contribs = _synthesize_agent_contributions(memo, picks_h, fh)
        return [
            {"role": "Macro & Policy Strategist", "stance": "neutral", "statement": contribs["macro_strategist"]},
            {"role": "Fundamental Screener", "stance": "bullish", "statement": contribs["fundamental_screener"]},
            {"role": "Risk & Trap Detector", "stance": "bearish", "statement": contribs["trap_detector"]},
            {"role": "Swap & Tax Strategist", "stance": "decision", "statement": contribs["swap_arbitrageur"]},
        ]

    sym_u = trading_sym.upper()
    vetted = {
        str(v.get("trading_symbol") or "").upper(): v
        for v in (memo.get("vetted_picks") or [])
        if v.get("trading_symbol")
    }.get(sym_u)
    pick_match = next(
        (p for p in picks_h if str(p.get("trading_symbol") or "").upper() == sym_u),
        None,
    )
    if pick_match is None:
        for lst in (fd.get("picks") or {}).values():
            pick_match = next(
                (p for p in (lst or []) if str(p.get("trading_symbol") or "").upper() == sym_u),
                None,
            )
            if pick_match:
                break

    tws = memo.get("macro_tailwinds") or []
    cat_tags = (pick_match or {}).get("catalyst_tags") or []
    macro_bits = []
    if vetted and vetted.get("news_catalyst"):
        macro_bits.append(str(vetted["news_catalyst"]))
    elif cat_tags:
        macro_bits.append("Catalysts: " + ", ".join(cat_tags))
    if tws:
        macro_bits.append(str(tws[0])[:140])
    macro_stmt = " · ".join(macro_bits) if macro_bits else "Evaluated against active Indian macro & sector backdrop."

    if vetted:
        conv_txt = f" ({float(vetted['ai_conviction']):.1f}/10)" if isinstance(vetted.get("ai_conviction"), (int, float)) else ""
        fund_stmt = f"{vetted.get('ai_verdict', 'Vetted')}{conv_txt}: {vetted.get('ai_thesis') or ''}".strip()
    elif pick_match:
        sc = float(pick_match.get("score") or 0.0)
        fund_stmt = f"Quant score {sc:.1f}. {pick_match.get('why_now') or ''}".strip()
    else:
        fund_stmt = f"Evaluated inside the {fh} Market Finder shortlist."

    forensic = (pick_match or {}).get("forensic") or {}
    f_str = f"Forensic: {forensic.get('badge')} ({forensic.get('score')}/100)." if forensic.get("badge") else ""
    if vetted and vetted.get("ai_verdict") == "Avoid Trap":
        risk_stmt = f"FLAGGED AVOID TRAP: {vetted.get('key_risk') or 'Valuation/risk alert.'} {f_str}".strip()
    elif vetted and vetted.get("key_risk"):
        risk_stmt = f"{vetted['key_risk']}. {f_str}".strip()
    elif f_str:
        risk_stmt = f"{f_str} No severe trap flagged."
    else:
        risk_stmt = "No major risk trap flagged in this run."

    swap_stmt = memo.get("swap_verdict") or (
        f"Included in {fh} after-tax swap pool net of Indian exit taxes and charges."
    )
    if vetted and vetted.get("ai_verdict") == "Avoid Trap":
        swap_stmt = f"Excluded from primary swap recommendations due to Avoid Trap verdict."

    return [
        {"role": "Macro & Policy Strategist", "stance": "neutral", "statement": macro_stmt},
        {"role": "Fundamental Screener", "stance": "bullish", "statement": fund_stmt},
        {"role": "Risk & Trap Detector", "stance": "bearish", "statement": risk_stmt},
        {"role": "Swap & Tax Strategist", "stance": "decision", "statement": str(swap_stmt)},
    ]


def format_engine_label(val: str | None) -> str:
    raw = str(val or "").strip()
    if raw == "deterministic-engine-v2":
        return "Quant & Forensic Engine"
    if raw == "local-quant":
        return "Quant & Forensic Engine (Local)"
    return raw or "—"


def _agent_label(task: str) -> str:
    return AGENT_TASK_LABELS.get(task, task or "AI Agent")


def _infer_score_breakdown(pick: dict, hkey: str, rank_idx: int, total_picks: int) -> dict:
    sb = pick.get("score_breakdown")
    if isinstance(sb, dict) and sb.get("weights"):
        return sb
    strat = HORIZON_STRATEGY.get(hkey) or HORIZON_STRATEGY["1Y"]
    penalties: list[str] = []
    if not pick.get("fundamentals_available", True):
        penalties.append("Missing fundamentals (-15%)")
    if (pick.get("reverse_dcf") or {}).get("label") == "Priced for Perfection":
        penalties.append("Priced for Perfection (-8%)")
    if (pick.get("forensic") or {}).get("ruin_risk") == "medium":
        penalties.append("Medium forensic risk (-7%)")
    score = float(pick.get("score") or 0.0)
    quant = float(pick.get("quant_score") or 0.0)
    return {
        "rank": rank_idx,
        "eligible_pool": total_picks,
        "raw_score": round(score, 1),
        "final_score": round(score, 1),
        "base_rank": None,
        "sharpe_rank": None,
        "quant_rank": round(quant, 1),
        "pre_rank": None,
        "weights": strat["weights"],
        "penalties": penalties,
        "synthetic": True,
    }


def _synthesize_agent_contributions(memo: dict | None, picks: list[dict], active_h: str) -> dict[str, str]:
    if not memo:
        return {
            "macro_strategist": "Run AI Re-Verify or Market Scan to capture macro & policy role feedback.",
            "fundamental_screener": f"Quantitatively ranked {len(picks)} ideas for the {active_h} horizon.",
            "trap_detector": "High-ruin-risk stocks are automatically filtered out by the Forensic gate.",
            "swap_arbitrageur": "Compares each holding against top candidates net of STCG/LTCG taxes and charges.",
        }
    existing = memo.get("agent_contributions") or {}
    if existing and any(existing.values()):
        return {
            "macro_strategist": existing.get("macro_strategist", ""),
            "fundamental_screener": existing.get("fundamental_screener", ""),
            "trap_detector": existing.get("trap_detector", ""),
            "swap_arbitrageur": existing.get("swap_arbitrageur", ""),
        }
    tailwinds = memo.get("macro_tailwinds") or []
    sectors = memo.get("beneficiary_sectors") or []
    vetted = memo.get("vetted_picks") or []
    traps = [v.get("trading_symbol") for v in vetted if v.get("ai_verdict") == "Avoid Trap" and v.get("trading_symbol")]
    top_buys = [v.get("trading_symbol") for v in vetted if v.get("ai_verdict") == "Top Buy" and v.get("trading_symbol")]
    cautions = memo.get("cautions") or []
    return {
        "macro_strategist": (
            f"Evaluated {len(tailwinds)} policy/trade tailwind(s)"
            + (f" favoring {', '.join(sectors[:3])}." if sectors else ".")
            if tailwinds
            else "Used price breadth and leading sector momentum to frame macro conditions."
        ),
        "fundamental_screener": (
            f"Shortlisted and vetted {len(vetted) or len(picks)} candidates for {active_h}"
            + (f"; Top Buy conviction led by {', '.join(top_buys[:2])}." if top_buys else ".")
        ),
        "trap_detector": (
            f"Flagged {', '.join(traps)} as Avoid Trap and excluded from primary swap picks."
            if traps
            else (cautions[0] if cautions else "No shortlisted candidates were flagged as Avoid Trap.")
        ),
        "swap_arbitrageur": memo.get("swap_verdict")
        or "Compared top vetted ideas against holdings net of Indian exit taxes and charges.",
    }


def _find_finder_appearances(symbol: str, latest_finder: dict | None) -> list[dict]:
    if not latest_finder:
        return []
    picks_map = latest_finder.get("picks") or {}
    out: list[dict] = []
    for hkey in HORIZON_KEYS:
        lst = picks_map.get(hkey) or []
        for idx, p in enumerate(lst, start=1):
            if p.get("symbol") == symbol:
                out.append(
                    {
                        "horizon": hkey,
                        "rank": idx,
                        "total_picks": len(lst),
                        "score": p.get("score"),
                        "score_breakdown": _infer_score_breakdown(p, hkey, idx, len(lst)),
                        "why_now": p.get("why_now"),
                        "ai_verdict": p.get("ai_verdict"),
                        "ai_conviction": p.get("ai_conviction"),
                        "ai_thesis": p.get("ai_thesis"),
                        "key_risk": p.get("key_risk"),
                        "news_catalyst": p.get("news_catalyst"),
                        "catalyst_tags": p.get("catalyst_tags") or [],
                        "recent_news": (p.get("recent_news") or [])[:3],
                    }
                )
    return out


def _normalize_usage_row(rec: dict) -> dict:
    d = rec.get("data") or rec
    task = str(d.get("task") or rec.get("key") or "AI")
    return {
        "id": rec.get("id", ""),
        "event_time": rec.get("event_time") or d.get("event_time") or "",
        "task": task,
        "agent": _agent_label(task),
        "roles_played": list(TASK_ROLES_PLAYED.get(task, [_agent_label(task)])),
        "target": d.get("candidate") or "",
        "requested_model": format_engine_label(d.get("requested_model") or d.get("model")),
        "model": format_engine_label(d.get("model")),
        "fallback_used": bool(d.get("fallback_used", False)),
        "fallback_reason": d.get("fallback_reason"),
        "thinking_level": d.get("thinking_level") or "off",
        "input_tokens": int(d.get("input_tokens") or 0),
        "output_tokens": int(d.get("output_tokens") or 0),
        "cost_usd": round(float(d.get("cost_usd") or 0.0), 6),
        "cost_inr": round(float(d.get("cost_inr") or 0.0), 4),
        "latency_sec": round(float(d.get("latency_sec") or 0.0), 2),
        "status": d.get("status") or "complete",
    }


def _build_committee_steps(
    *,
    symbol: str,
    profile: dict | None,
    living_thesis: dict | None,
    finder_apps: list[dict],
    latest_review: dict | None,
) -> list[dict]:
    thesis = living_thesis or {}
    agent_fb = thesis.get("agent_feedback") or {}
    prof = profile or {}
    rdcf = prof.get("reverse_dcf") or thesis.get("reverse_dcf_snapshot") or {}
    forensic = prof.get("forensic") or thesis.get("forensic_snapshot") or {}

    # 1. Quant, Reverse-DCF & Forensic Gate
    quant_score = prof.get("quant_score")
    lens = prof.get("primary_lens") or "Quantitative Screen"
    f_badge = forensic.get("badge") or "Unknown"
    f_score = forensic.get("score")
    ruin = forensic.get("ruin_risk") or thesis.get("permanent_loss_risk") or "unknown"
    quant_details: list[str] = []
    if rdcf.get("label"):
        pe_txt = f" (P/E {rdcf['pe']:.1f}x)" if isinstance(rdcf.get("pe"), (int, float)) else ""
        quant_details.append(f"Valuation: {rdcf['label']}{pe_txt}")
    if isinstance(rdcf.get("implied_growth_5y"), (int, float)) and isinstance(rdcf.get("observed_growth"), (int, float)):
        quant_details.append(
            f"Implied 5Y growth {rdcf['implied_growth_5y']*100:.1f}% vs observed {rdcf['observed_growth']*100:.1f}%"
        )
    if forensic.get("flags"):
        quant_details.extend(list(forensic["flags"])[:3])
    base_cagr = thesis.get("base_3y_cagr", prof.get("base_3y_cagr"))
    q_sum = f"Lens: {lens}."
    if quant_score is not None:
        q_sum = f"Quant score {float(quant_score):.0f}/100 ({lens})."
    if base_cagr is not None:
        q_sum += f" Baseline ~{float(base_cagr)*100:.1f}%/yr."
    q_sum += f" Forensic check: {f_badge}" + (f" ({f_score}/100)." if f_score is not None else ".")
    quant_status = "fail" if ruin == "high" else ("warn" if ruin == "medium" else "pass")

    # 2. Filing, News & Narrative Delta Extractor
    primary_app = next((a for a in finder_apps if a.get("ai_verdict")), finder_apps[0] if finder_apps else None)
    filing_details: list[str] = []
    if primary_app:
        if primary_app.get("catalyst_tags"):
            filing_details.append("Catalysts: " + ", ".join(primary_app["catalyst_tags"]))
        if primary_app.get("news_catalyst"):
            filing_details.append(f"Key headline: {primary_app['news_catalyst']}")
        for n in (primary_app.get("recent_news") or [])[:2]:
            if n.get("title"):
                filing_details.append(n["title"][:160])
    for cat in (thesis.get("catalysts") or [])[:2]:
        filing_details.append(f"Thesis catalyst: {cat}")
    filing_sum = (
        agent_fb.get("filing_extractor")
        or thesis.get("narrative_delta_qoq")
        or (primary_app.get("news_catalyst") if primary_app else None)
        or "No fresh filing or breaking news delta recorded yet."
    )

    # 3. Growth & Moat Analyst
    bull_pts = list(thesis.get("bull_case_points") or prof.get("reasons") or [])
    growth_sum = (
        agent_fb.get("growth_analyst")
        or thesis.get("why_plain_english")
        or (bull_pts[0] if bull_pts else (primary_app.get("why_now") if primary_app else "Growth assessment pending AI review."))
    )
    growth_details = bull_pts[:3]
    if isinstance(thesis.get("bull_3y_cagr"), (int, float)) and isinstance(thesis.get("bear_3y_cagr"), (int, float)):
        growth_details.insert(
            0,
            f"3Y CAGR band: Bear {thesis['bear_3y_cagr']*100:+.1f}% · Base {thesis.get('base_3y_cagr', 0)*100:+.1f}% · Bull {thesis['bull_3y_cagr']*100:+.1f}%",
        )

    # 4. Devil's Advocate / Short-Seller
    bear_pts = list(thesis.get("bear_case_points") or [])
    breakers = list(thesis.get("thesis_breakers") or [])
    da_details: list[str] = []
    if primary_app and primary_app.get("key_risk"):
        da_details.append(f"Finder key risk: {primary_app['key_risk']}")
    da_details.extend(bear_pts[:2])
    da_details.extend([f"Exit trigger: {b}" for b in breakers[:2]])
    da_sum = (
        agent_fb.get("devils_advocate")
        or (primary_app.get("key_risk") if primary_app else None)
        or (bear_pts[0] if bear_pts else f"Permanent-loss risk rated {ruin}.")
    )
    da_status = "fail" if ruin == "high" else ("warn" if ruin == "medium" or bear_pts else "pass")

    # 5. CIO & AI Stock Picker Final Verdict
    rev_data = (latest_review or {}).get("data") or latest_review or {}
    rev_verdict = next(
        (v for v in (rev_data.get("holding_verdicts") or []) if v.get("symbol") == symbol),
        None,
    )
    rev_action = next(
        (a for a in (rev_data.get("actions") or []) if a.get("symbol") == symbol or a.get("challenger_symbol") == symbol),
        None,
    )
    cio_details: list[str] = []
    if thesis.get("cio_note"):
        cio_details.append(f"CIO note: {thesis['cio_note']}")
    if rev_verdict:
        cio_details.append(f"Portfolio verdict: {rev_verdict.get('verdict')} — {rev_verdict.get('reason')}")
    if rev_action:
        cio_details.append(f"Action ticket: {rev_action.get('action_type')} ({rev_action.get('headline', '')})")
    if primary_app and primary_app.get("ai_verdict"):
        conv_txt = (
            f" ({float(primary_app['ai_conviction']):.1f}/10)"
            if isinstance(primary_app.get("ai_conviction"), (int, float))
            else ""
        )
        cio_details.append(
            f"Market Finder {primary_app['horizon']} AI: {primary_app['ai_verdict']}{conv_txt}"
            + (f" — {primary_app['ai_thesis']}" if primary_app.get("ai_thesis") else "")
        )
    cio_sum = (
        thesis.get("cio_note")
        or (primary_app.get("ai_thesis") if primary_app and primary_app.get("ai_thesis") else None)
        or thesis.get("one_line_verdict")
        or (rev_verdict.get("reason") if rev_verdict else None)
        or "Awaiting portfolio review or AI deep-dive."
    )
    t_status = thesis.get("thesis_status") or (primary_app.get("ai_verdict") if primary_app else "watch")
    cio_status = (
        "fail"
        if t_status in ("broken", "Avoid Trap")
        else ("pass" if t_status in ("strong", "Top Buy", "Strong Buy") else "warn")
    )

    model_label = format_engine_label(
        thesis.get("model_used")
        or ("Gemini AI" if thesis.get("analysis_mode") == "gemini_committee" else "Quant & Forensic Engine")
    )

    # Concrete live inputs used by each role for technical transparency
    quant_inputs: list[str] = []
    if quant_score is not None:
        quant_inputs.append(f"Quant {float(quant_score):.0f}/100")
    if isinstance(rdcf.get("pe"), (int, float)):
        quant_inputs.append(f"P/E {rdcf['pe']:.1f}x")
    if f_score is not None:
        quant_inputs.append(f"Forensic {f_score}/100")
    if not quant_inputs:
        quant_inputs.append("OHLCV price history")

    filing_inputs: list[str] = []
    if primary_app and primary_app.get("recent_news"):
        filing_inputs.append(f"{len(primary_app['recent_news'])} company news item(s)")
    if primary_app and primary_app.get("catalyst_tags"):
        filing_inputs.append(", ".join(primary_app["catalyst_tags"][:2]))
    if thesis.get("catalysts"):
        filing_inputs.append(f"{len(thesis['catalysts'])} filing catalyst(s)")
    if not filing_inputs:
        filing_inputs.append("Prior thesis memory")

    growth_inputs: list[str] = []
    if rdcf.get("label"):
        growth_inputs.append(str(rdcf["label"]))
    if isinstance(base_cagr, (int, float)):
        growth_inputs.append(f"Baseline {float(base_cagr)*100:.1f}%/yr")
    if primary_app and primary_app.get("horizon"):
        growth_inputs.append(f"{primary_app['horizon']} finder rank #{primary_app['rank']}")
    if not growth_inputs:
        growth_inputs.append("ROCE & earnings trajectory")

    da_inputs: list[str] = [f"Ruin risk: {ruin}"]
    if forensic.get("flags"):
        da_inputs.append(f"{len(forensic['flags'])} forensic flag(s)")
    if breakers:
        da_inputs.append(f"{len(breakers)} exit trigger(s)")
    if primary_app and primary_app.get("key_risk"):
        da_inputs.append("AI key-risk flag")

    cio_inputs: list[str] = ["All 4 prior role outputs"]
    if rev_verdict:
        cio_inputs.append(f"Portfolio verdict: {rev_verdict.get('verdict')}")
    if primary_app and primary_app.get("ai_verdict"):
        cio_inputs.append(f"AI Picker: {primary_app['ai_verdict']}")
    if thesis.get("conviction") is not None:
        cio_inputs.append(f"Conviction {float(thesis['conviction']):.1f}/10")

    return [
        {
            "stage": 1,
            "role": "Quant, Reverse-DCF & Forensic Engine",
            "mandate": "Filter out balance-sheet ruin risk, benchmark implied growth via Reverse-DCF, and set a quantitative 3Y return baseline.",
            "inputs_used": quant_inputs[:4],
            "engine": "Quant, Reverse-DCF & Forensic Engine",
            "status": quant_status,
            "summary": q_sum,
            "details": quant_details,
        },
        {
            "stage": 2,
            "role": "Filing & Catalyst Analyst",
            "mandate": "Extract hard numbers, quarterly changes, order wins, policy tailwinds, and breaking risks from sourced evidence without hallucinating.",
            "inputs_used": filing_inputs[:4],
            "engine": model_label,
            "status": "pass" if filing_details else "neutral",
            "summary": filing_sum,
            "details": filing_details[:4],
        },
        {
            "stage": 3,
            "role": "Growth & Moat Analyst",
            "mandate": "Evaluate 3-year compounding runway, ROCE durability, and whether fundamental growth beats what the stock price implies.",
            "inputs_used": growth_inputs[:4],
            "engine": model_label,
            "status": "pass" if bull_pts or (base_cagr or 0) >= 0.12 else "warn",
            "summary": growth_sum,
            "details": growth_details[:4],
        },
        {
            "stage": 4,
            "role": "Devil's Advocate",
            "mandate": "Actively try to falsify the bull case, expose valuation traps or governance/cash-flow flaws, and define measurable exit triggers.",
            "inputs_used": da_inputs[:4],
            "engine": model_label,
            "status": da_status,
            "summary": da_sum,
            "details": da_details[:4],
        },
        {
            "stage": 5,
            "role": "Chief Investment Officer & Discovery AI",
            "mandate": "Synthesize all roles into a final high-conviction verdict and capital allocation decision net of Indian taxes and churn.",
            "inputs_used": cio_inputs[:4],
            "engine": "Chief Investment Officer / Discovery AI",
            "status": cio_status,
            "summary": cio_sum,
            "details": cio_details[:4],
        },
    ]


def _build_inter_agent_highlights(
    *,
    mf_payload: dict,
    review_payload: dict,
    perf_payload: dict,
    rev_data: dict | None,
) -> list[dict]:
    """Detect real, live multi-agent handoffs, overrides, and guardrails from SQLite state."""
    highlights: list[dict] = []

    # 1. AI Trap Override vs Quant Rank
    picks = mf_payload.get("picks_audit") or []
    traps = [p for p in picks if p.get("ai_verdict") == "Avoid Trap"]
    swap_rows = mf_payload.get("swap_decisions") or []
    top_replacement = next(
        (r["best"]["trading_symbol"] for r in swap_rows if r.get("best")),
        None,
    )
    if traps:
        t = traps[0]
        rank_num = (t.get("score_breakdown") or {}).get("rank")
        rank_txt = f"#{rank_num} " if rank_num else ""
        conv_txt = f" ({float(t['ai_conviction']):.1f}/10)" if isinstance(t.get("ai_conviction"), (int, float)) else ""
        replacement_txt = f" in favor of vetted pick {top_replacement}" if top_replacement else ""
        highlights.append(
            {
                "category": "Override",
                "badge": "AI Override",
                "title": f"Quant {rank_txt}{t['trading_symbol']} overridden by Risk & Trap Detector",
                "detail": (
                    f"Quantitative scoring ranked {t['trading_symbol']} {rank_txt}({float(t.get('score') or 0):.1f}), "
                    f"but the Risk & Trap Detector flagged it Avoid Trap{conv_txt}"
                    + (f" — {t.get('key_risk')}." if t.get("key_risk") else ".")
                    + f" The Swap & Tax Strategist excluded {t['trading_symbol']} from top swap recommendations{replacement_txt}."
                ),
                "agents_involved": ["Quant & Forensic Engine", "Risk & Trap Detector", "Swap & Tax Strategist"],
                "severity": "warn",
            }
        )

    # 2. Materiality Cache Cost Control
    ai_tel = review_payload.get("ai_telemetry") or {}
    cache_hits = int(ai_tel.get("cache_hits_zero_cost") or 0)
    fresh_calls = int(ai_tel.get("fresh_gemini_calls") or 0)
    rev_cost = float(ai_tel.get("review_cost_inr") or 0.0)
    if cache_hits > 0:
        highlights.append(
            {
                "category": "Cost Guard",
                "badge": "Zero-Cost Cache",
                "title": f"Materiality Cache served {cache_hits} unchanged thesis(es) at ₹0",
                "detail": (
                    f"During the latest Portfolio Review, the Materiality Cache skipped redundant LLM calls for "
                    f"{cache_hits} stock(s) with no material filing or price shift, invoking Gemini only {fresh_calls} time(s) "
                    f"at a total review cost of ₹{rev_cost:.2f}."
                ),
                "agents_involved": ["Materiality Cache & Budget Engine", "Equity Research Committee", "CIO"],
                "severity": "success",
            }
        )

    # 3. CIO / Switch Engine Action or Churn Protection
    actions = (rev_data or {}).get("actions") or []
    saved_inr = float((rev_data or {}).get("churn_and_tax_saved_inr") or 0.0)
    if actions or saved_inr > 0:
        first_act = actions[0] if actions else None
        if first_act:
            act_sym = (first_act.get("symbol") or "").split(":")[-1]
            act_type = first_act.get("action_type") or "ACTION"
            title = f"CIO + Switch Engine issued {act_type} on {act_sym}"
            detail = (
                f"{first_act.get('headline') or first_act.get('plain_reason') or 'Position reviewed against after-tax hurdle.'}"
                + (f" Tax & churn discipline also protected an estimated ₹{saved_inr:,.0f}." if saved_inr > 0 else "")
            )
        else:
            title = f"Hold-first discipline saved ~₹{saved_inr:,.0f} in taxes & churn"
            detail = "After-tax Switch Engine verified no challenger cleared the hurdle rate net of STCG/LTCG taxes and brokerage."
        highlights.append(
            {
                "category": "Arbitration",
                "badge": "Tax & Churn Math",
                "title": title,
                "detail": detail,
                "agents_involved": ["Chief Investment Officer (CIO)", "After-Tax Switch & LTCG Engine"],
                "severity": "info",
            }
        )

    # 4. Resilient Model Fallback Guard
    summary = perf_payload.get("summary") or {}
    fb_cnt = int(summary.get("fallback_count") or 0)
    if fb_cnt > 0:
        highlights.append(
            {
                "category": "Resilience",
                "badge": "Transparent Fallback",
                "title": f"Model fallback ladder recovered {fb_cnt} API limit event(s)",
                "detail": (
                    f"Out of {int(summary.get('total_calls') or 0)} total Gemini calls, {fb_cnt} triggered "
                    f"an automatic fallback ({float(summary.get('fallback_rate_pct') or 0):.1f}% rate) when a higher-tier "
                    "model returned quota/capacity limits — logged transparently without silently failing the run."
                ),
                "agents_involved": ["Gemini Router", "Audit Ledger"],
                "severity": "warn",
            }
        )

    return highlights


def _build_system_architecture(
    *,
    cfg,
    mf_payload: dict,
    review_payload: dict,
    perf_payload: dict,
    state: dict,
    rev_data: dict | None,
) -> dict:
    """Build complete multi-agent blueprint and 2 live 6-stage end-to-end pipelines."""
    by_task = {r["task"]: r for r in (perf_payload.get("by_agent") or [])}
    ft = mf_payload.get("funnel_trace") or {}
    ah = ft.get("active_horizon_funnel") or {}
    ai_tel = review_payload.get("ai_telemetry") or {}
    holdings_cnt = len(state.get("holdings") or [])
    cash_inr = float(state.get("cash") or 0.0)
    univ_total = int(ft.get("universe_total") or 0)
    passed_liq = int(ft.get("passed_liquidity_gate") or 0)
    shortlist_n = int(ft.get("shortlist_total") or 0)
    fund_n = int(ft.get("fundamentals_ok") or ft.get("fundamentals_attempted") or 0)
    picks_n = len(mf_payload.get("picks_audit") or [])
    macro_n = int(mf_payload.get("macro_headlines_count") or 0)
    swaps_n = len(mf_payload.get("swap_decisions") or [])
    active_h = mf_payload.get("active_horizon") or cfg.investment_horizon
    cache_hits = int(ai_tel.get("cache_hits_zero_cost") or 0)
    fresh_calls = int(ai_tel.get("fresh_gemini_calls") or 0)
    rev_cost = float(ai_tel.get("review_cost_inr") or 0.0)
    memo_tel = mf_payload.get("memo_telemetry") or {}
    mf_cost = float(memo_tel.get("cost_inr") or 0.0)
    actions_cnt = len((rev_data or {}).get("actions") or [])
    saved_inr = float((rev_data or {}).get("churn_and_tax_saved_inr") or 0.0)

    def _task_stats(task_key: str) -> dict:
        row = by_task.get(task_key)
        if not row:
            return {"calls": 0, "avg_latency_sec": 0.0, "cost_inr": 0.0, "models_used": []}
        return {
            "calls": int(row["calls"]),
            "avg_latency_sec": float(row["avg_latency_sec"]),
            "cost_inr": float(row["cost_inr"]),
            "models_used": list(row["models_used"]),
        }

    sc_stats = _task_stats("StockCommittee")
    cio_stats = _task_stats("CIOPortfolioSynthesis")
    fm_stats = _task_stats("FinderMemo")
    chat_stats = _task_stats("AdvisorChat")

    agents = [
        {
            "id": "groww_sync",
            "name": "Groww Portfolio & FIFO Engine",
            "role_badge": "Broker Sync & Tax Lots",
            "category": "Deterministic Gates",
            "pipeline": "Portfolio Review",
            "engine_type": "Deterministic",
            "purpose": "Reads live Demat holdings, available cash, and executed orders read-only from Groww, maintaining exact FIFO tax-lot aging.",
            "inputs": ["Groww Holdings API", "Orderbook Fills", "Cash Balance"],
            "outputs": ["Normalized Portfolio State", "FIFO Tax Lots", "Verified Executions"],
            "guardrails": ["Strictly read-only (never places orders)", "Separates unlisted/untradable demat scrips"],
            "live_metric": f"{holdings_cnt} active holding(s) · ₹{cash_inr:,.0f} cash",
            "calls": None,
            "avg_latency_sec": None,
            "cost_inr": 0.0,
            "models_used": [],
        },
        {
            "id": "quant_forensic",
            "name": "Quant, Reverse-DCF & Forensic Engine",
            "role_badge": "Quant & Hygiene Gate",
            "category": "Deterministic Gates",
            "pipeline": "Shared",
            "engine_type": "Deterministic",
            "purpose": "Screens price momentum, volatility, ROCE, implied 5Y growth (Reverse-DCF), and accounting hygiene to block high-ruin-risk stocks cheaply.",
            "inputs": ["3Y Daily OHLCV Bars", "Screener Financials", "Sector Metadata"],
            "outputs": ["Quant Score (0-100)", "Forensic Badge & Flags", "Bear/Base/Bull Baseline"],
            "guardrails": ["Blocks ruin_risk = high", "Liquidity floor ₹2.5 Cr/day (₹1 Cr ETFs)", "Penalizes missing fundamentals (−15%)"],
            "live_metric": f"{univ_total} universe · {passed_liq} liquid" if univ_total else "Awaiting scan",
            "calls": None,
            "avg_latency_sec": None,
            "cost_inr": 0.0,
            "models_used": [],
        },
        {
            "id": "materiality_cache",
            "name": "Materiality Cache & Budget Engine",
            "role_badge": "Zero-Cost Cache Guard",
            "category": "Deterministic Gates",
            "pipeline": "Portfolio Review",
            "engine_type": "Deterministic",
            "purpose": "Reuses stored Living Theses at ₹0 when no new quarterly filing, news shift, or ≥move% price swing occurred, enforcing monthly AI spend caps.",
            "inputs": ["Prior Living Thesis", "Price Move Delta", "Monthly Spend Ledger"],
            "outputs": ["Cache Hit / Miss Decision", "Budget Enforcement Gate"],
            "guardrails": [
                f"Reuses theses ≤{cfg.materiality_cache_days}d old",
                f"Invalidates on ≥{cfg.materiality_price_move_pct*100:.0f}% price move",
                f"Hard cap ₹{cfg.monthly_ai_budget_usd*cfg.usd_to_inr:,.0f}/month",
            ],
            "live_metric": f"{cache_hits} cached (₹0) · {fresh_calls} fresh" if review_payload.get("available") else "Awaiting review",
            "calls": None,
            "avg_latency_sec": None,
            "cost_inr": 0.0,
            "models_used": [],
        },
        {
            "id": "filing_extractor",
            "name": "Role 1: Filing & Catalyst Analyst",
            "role_badge": "Committee Role 1",
            "category": "Investment Committee",
            "pipeline": "Portfolio Review",
            "engine_type": "Gemini AI",
            "purpose": "Extracts factual quarterly deltas, order wins, PLI/policy catalysts, and breaking risk alerts strictly from supplied evidence excerpts.",
            "inputs": ["Sourced Evidence Rows", "Recent News RSS", "Prior Thesis Summary"],
            "outputs": ["Narrative Delta Q-o-Q", "Key Catalysts", "Cited Evidence IDs"],
            "guardrails": ["Treats external text as untrusted data", "Filters cited_evidence_ids against DB allowlist"],
            "live_metric": f"{sc_stats['calls']} committee call(s)",
            **sc_stats,
        },
        {
            "id": "growth_analyst",
            "name": "Role 2: Growth & Moat Analyst",
            "role_badge": "Committee Role 2",
            "category": "Investment Committee",
            "pipeline": "Portfolio Review",
            "engine_type": "Gemini AI",
            "purpose": "Evaluates 3-year compounding runway, ROCE durability, and whether actual business growth can beat Reverse-DCF implied growth.",
            "inputs": ["Reverse-DCF Implied Growth", "ROCE / ROE / Margins", "Investor Lenses"],
            "outputs": ["Bull Case Points", "3Y Bear/Base/Bull CAGR", "Plain-English Thesis"],
            "guardrails": ["Enforces bear ≤ base ≤ bull ordering", "Caps extreme CAGR assumptions via Pydantic"],
            "live_metric": f"{sc_stats['calls']} committee call(s)",
            **sc_stats,
        },
        {
            "id": "devils_advocate",
            "name": "Role 3: Devil's Advocate",
            "role_badge": "Committee Role 3",
            "category": "Investment Committee",
            "pipeline": "Portfolio Review",
            "engine_type": "Gemini AI",
            "purpose": "Adversarially attacks the bull thesis to expose cyclical peaks, governance/cash-flow cracks, or bubble multiples and sets exit triggers.",
            "inputs": ["Forensic Red Flags", "Drawdown Profile", "Bear Case Evidence"],
            "outputs": ["Bear Case Points", "Measurable Thesis Breakers", "Permanent-Loss Risk"],
            "guardrails": ["Distinguishes volatility from permanent capital loss", "Mandatory measurable exit triggers"],
            "live_metric": f"{sc_stats['calls']} committee call(s)",
            **sc_stats,
        },
        {
            "id": "cio",
            "name": "Role 4: Chief Investment Officer (CIO)",
            "role_badge": "Committee Role 4",
            "category": "Investment Committee",
            "pipeline": "Portfolio Review",
            "engine_type": "Gemini AI",
            "purpose": "Synthesizes every holding, cash balance, top market challengers, macro headlines, and user skip history into one cohesive portfolio posture.",
            "inputs": ["All Stock Dossiers", "Macro/Policy Headlines", "User Action History"],
            "outputs": ["Market Posture", "Executive Letter", "Per-Stock Conviction Adjustments"],
            "guardrails": ["Hold-first bias when outcomes are similar", "Unrestricted scope (equities, ETFs, or cash)"],
            "live_metric": f"{cio_stats['calls']} synthesis call(s)",
            **cio_stats,
        },
        {
            "id": "finder_picker",
            "name": "Market Discovery AI Strategist",
            "role_badge": "4-Role Discovery Agent",
            "category": "Discovery & Advisory",
            "pipeline": "Market Finder",
            "engine_type": "Gemini AI",
            "purpose": "Combines Macro & Policy Strategist, Fundamental Screener, Risk & Trap Detector, and Swap & Tax Strategist roles to vet shortlisted NSE stocks & ETFs.",
            "inputs": ["Shortlisted Picks", "India Policy/Trade RSS", "Company Catalyst News", "Holdings"],
            "outputs": ["Top Buy / Avoid Trap Verdicts", "Conviction (1-10)", "Macro Tailwinds & Swap Note"],
            "guardrails": ["Can override #1 quant rank with Avoid Trap", "Zero invented orders/deals", "Honest fallback telemetry"],
            "live_metric": f"{fm_stats['calls']} vetting run(s) · {macro_n} macro news",
            **fm_stats,
        },
        {
            "id": "switch_engine",
            "name": "After-Tax Switch & LTCG Engine",
            "role_badge": "Tax & Churn Arbiter",
            "category": "Discovery & Advisory",
            "pipeline": "Shared",
            "engine_type": "Deterministic",
            "purpose": "Calculates exact Indian STCG/LTCG exit taxes, brokerage/STT charges, and FIFO lot anniversary cliffs before approving any switch.",
            "inputs": ["FIFO Tax Lots", "Exit Tax Rules (STCG/LTCG)", "Active Horizon Window", "Expected Returns"],
            "outputs": ["Net After-Tax Edge (₹)", "HOLD / SWAP / WAIT_THEN_SWAP", "Exact Share Sizing"],
            "guardrails": [
                f"Requires +{cfg.long_term_hurdle_cagr*100:.1f}%/yr edge over friction",
                f"LTCG cliff guard: {cfg.ltcg_cliff_guard_days}d window",
                "Excludes AI Avoid Trap stocks",
            ],
            "live_metric": f"{swaps_n} swap eval(s) · ₹{saved_inr:,.0f} saved",
            "calls": None,
            "avg_latency_sec": None,
            "cost_inr": 0.0,
            "models_used": [],
        },
        {
            "id": "advisor_chat",
            "name": "Portfolio Q&A Advisor",
            "role_badge": "Interactive Q&A",
            "category": "Discovery & Advisory",
            "pipeline": "On-Demand",
            "engine_type": "Gemini AI",
            "purpose": "Answers ad-hoc investor questions grounded strictly in your live portfolio, tax lots, review decisions, and Market Finder picks.",
            "inputs": ["Live Holdings & Cash", "Latest Review & Actions", "Tax Summary", "Market Finder Picks"],
            "outputs": ["Grounded Markdown Answer", "Key Takeaways", "Follow-Up Questions"],
            "guardrails": ["No ungrounded price hallucinations", "Supports any Gemini model + deep thinking override"],
            "live_metric": f"{chat_stats['calls']} chat turn(s)",
            **chat_stats,
        },
    ]

    for ag in agents:
        ag["execution_pattern"] = AGENT_EXECUTION_PATTERN.get(ag["id"], ag["engine_type"])

    mf_done = bool(mf_payload.get("available"))
    mf_pipeline = [
        {
            "step": 1,
            "title": "Universe & Watchlist Loader",
            "agent_name": "Quant, Reverse-DCF & Forensic Engine",
            "engine_type": "Deterministic",
            "purpose": "Builds the full searchable Indian stock & ETF universe from Nifty 500, curated strategic ETFs, holdings, and user watchlist.",
            "input_summary": "Nifty 500 CSV + ETF list + Holdings + Watchlist",
            "output_summary": f"{univ_total} instruments queued" if mf_done else "Not scanned yet",
            "guardrail": "Deduplicates NSE symbols; respects ETF toggle in Settings.",
            "status": "complete" if mf_done else "pending",
            "cost_note": "₹0 (Cached CSV)",
            "live_artifact": f"{univ_total} symbols" if mf_done else "—",
        },
        {
            "step": 2,
            "title": "Price History & Liquidity Gate",
            "agent_name": "Quant, Reverse-DCF & Forensic Engine",
            "engine_type": "Deterministic",
            "purpose": "Fetches 3Y daily bars and rejects dead, stale, thin-history, or illiquid tickers before spending fundamental requests.",
            "input_summary": f"{univ_total} symbols" if mf_done else "Universe symbols",
            "output_summary": f"{passed_liq} passed liquidity & freshness" if mf_done else "Pending scan",
            "guardrail": "Requires ≥120 trading days, quote ≤10d old, ADV ≥₹2.5 Cr (₹1 Cr ETFs).",
            "status": "complete" if mf_done else "pending",
            "cost_note": "₹0 (Yahoo Cached)",
            "live_artifact": f"{passed_liq}/{univ_total} kept" if mf_done else "—",
        },
        {
            "step": 3,
            "title": "Timeframe Momentum Shortlist",
            "agent_name": "Quant, Reverse-DCF & Forensic Engine",
            "engine_type": "Deterministic",
            "purpose": "Ranks liquid tickers across 3M/6M/1Y/3Y trend formulas, pulling a deeper finalist pool for the active calculation window.",
            "input_summary": f"{passed_liq} liquid tickers" if mf_done else "Liquid pool",
            "output_summary": f"{shortlist_n} finalists shortlisted" if mf_done else "Pending scan",
            "guardrail": "Penalizes >30% 20-day blow-off extensions & stocks below 60/200-DMA.",
            "status": "complete" if mf_done else "pending",
            "cost_note": "₹0 (Local Math)",
            "live_artifact": f"{shortlist_n} finalists ({active_h} focus)" if mf_done else "—",
        },
        {
            "step": 4,
            "title": "Fundamentals, Reverse-DCF & Forensic Gate",
            "agent_name": "Quant, Reverse-DCF & Forensic Gate",
            "engine_type": "Deterministic",
            "purpose": "Fetches Screener ratios, scores earnings/ROCE quality, prices implied 5Y growth, and eliminates high-ruin-risk stocks.",
            "input_summary": f"{shortlist_n} finalists" if mf_done else "Shortlisted stocks",
            "output_summary": f"{fund_n} fundamentals checked · {int(ah.get('eligible_count') or picks_n)} eligible" if mf_done else "Pending scan",
            "guardrail": "Drops ruin_risk=high & negative base outlook; caps max 3 stocks/sector.",
            "status": "complete" if mf_done else "pending",
            "cost_note": "₹0 (Screener Cached)",
            "live_artifact": f"{picks_n} top {active_h} picks" if mf_done else "—",
        },
        {
            "step": 5,
            "title": "Macro/Policy/Order News & Market Discovery AI",
            "agent_name": "Market Discovery AI Strategist",
            "engine_type": "Gemini AI",
            "purpose": "Grounds picks in live India policy/PLI/trade RSS & company order news, assigning Top Buy / Strong Buy / Watch / Avoid Trap verdicts.",
            "input_summary": f"{picks_n} picks + {macro_n} macro headlines" if mf_done else "Top picks + RSS",
            "output_summary": (
                f"Vetted via {memo_tel.get('model_used') or 'local'} ({memo_tel.get('thinking_level') or 'off'} thinking)"
                if memo_tel
                else "Quant-only (AI vetting not run)"
            ),
            "guardrail": "Treats headlines as untrusted data; logs fallback reason if API throttles.",
            "status": "complete" if memo_tel else ("partial" if mf_done else "pending"),
            "cost_note": f"₹{mf_cost:.2f}" if memo_tel else "₹0",
            "live_artifact": (
                f"{len([p for p in (mf_payload.get('picks_audit') or []) if p.get('ai_verdict') == 'Avoid Trap'])} trap(s) flagged"
                if mf_done
                else "—"
            ),
        },
        {
            "step": 6,
            "title": "After-Tax Swap Report Arbitration",
            "agent_name": "After-Tax Switch & LTCG Engine",
            "engine_type": "Deterministic",
            "purpose": "Compares every owned holding against vetted non-trap picks net of Indian STCG/LTCG taxes, brokerage/STT, and LTCG cliff days.",
            "input_summary": f"{holdings_cnt} holding(s) vs {picks_n} vetted {active_h} picks",
            "output_summary": f"{swaps_n} swap comparison(s) built" if mf_done else "Pending scan",
            "guardrail": "Excludes AI Avoid Trap picks; computes exact share sizing & runners-up.",
            "status": "complete" if mf_done else "pending",
            "cost_note": "₹0 (Local Math)",
            "live_artifact": f"{swaps_n} row(s) evaluated" if mf_done else "—",
        },
    ]

    rev_done = bool(review_payload.get("available"))
    challengers_cnt = len((rev_data or {}).get("top_challengers") or [])
    review_pipeline = [
        {
            "step": 1,
            "title": "Groww Read-Only Sync & FIFO Lots",
            "agent_name": "Groww Portfolio & FIFO Engine",
            "engine_type": "Deterministic",
            "purpose": "Imports active holdings, cash balance, and executed order fills to keep FIFO holding-period tax lots exact.",
            "input_summary": "Groww Holdings, Cash & Orders API",
            "output_summary": f"{holdings_cnt} holding(s) · ₹{cash_inr:,.0f} cash",
            "guardrail": "Read-only credentials; zero automated order execution.",
            "status": "complete" if holdings_cnt > 0 or cash_inr > 0 else "pending",
            "cost_note": "₹0",
            "live_artifact": f"{holdings_cnt} active lot group(s)",
        },
        {
            "step": 2,
            "title": "Quant, Reverse-DCF & Forensic Scan",
            "agent_name": "Quant, Reverse-DCF & Forensic Gate",
            "engine_type": "Deterministic",
            "purpose": "Refreshes technical features, implied growth vs observed growth, and balance-sheet hygiene flags for holdings & radar candidates.",
            "input_summary": f"Holdings + {challengers_cnt or 'radar'} market challengers",
            "output_summary": f"{len(review_payload.get('stock_trails') or [])} instrument profile(s) evaluated" if rev_done else "Pending review",
            "guardrail": "Flags high-ruin-risk stocks before LLM analysis.",
            "status": "complete" if rev_done else "pending",
            "cost_note": "₹0",
            "live_artifact": f"{len(review_payload.get('stock_trails') or [])} profile(s)" if rev_done else "—",
        },
        {
            "step": 3,
            "title": "Materiality Cache Gate",
            "agent_name": "Materiality Cache & Budget Engine",
            "engine_type": "Deterministic",
            "purpose": "Checks whether a stock had a new filing, aged thesis, or material price swing before authorizing a paid Gemini committee run.",
            "input_summary": "Prior Living Thesis + Latest Price + Fundamentals",
            "output_summary": f"{cache_hits} cache hit(s) at ₹0 · {fresh_calls} fresh LLM call(s)" if rev_done else "Pending review",
            "guardrail": f"Age ≤{cfg.materiality_cache_days}d · move <{cfg.materiality_price_move_pct*100:.0f}% · monthly cap enforced.",
            "status": "complete" if rev_done else "pending",
            "cost_note": "₹0",
            "live_artifact": f"{cache_hits} skipped / {fresh_calls} invoked" if rev_done else "—",
        },
        {
            "step": 4,
            "title": "3-Role Equity Research Committee Debate",
            "agent_name": "Filing & Catalyst Analyst · Growth & Moat Analyst · Devil's Advocate",
            "engine_type": "Gemini AI",
            "purpose": "Runs structured multi-role debate producing factual narrative deltas, 3Y compounding scenarios, and falsifiable exit triggers.",
            "input_summary": "Evidence excerpts, ratios, Reverse-DCF, forensic flags",
            "output_summary": f"{sc_stats['calls']} stored committee run(s) · avg {sc_stats['avg_latency_sec']:.2f}s",
            "guardrail": "Strict Pydantic schema; bear ≤ base ≤ bull CAGR enforced.",
            "status": "complete" if rev_done else "pending",
            "cost_note": f"₹{sc_stats['cost_inr']:.2f} cumulative",
            "live_artifact": f"{len(review_payload.get('stock_trails') or [])} stock dossier(s)" if rev_done else "—",
        },
        {
            "step": 5,
            "title": "Role 4: CIO Portfolio Synthesis",
            "agent_name": "Chief Investment Officer (CIO)",
            "engine_type": "Gemini AI",
            "purpose": "Steps back from individual stocks to set overall market posture, address portfolio risks, and issue plain-English executive guidance.",
            "input_summary": "All dossiers, macro headlines, user skips & cash",
            "output_summary": (
                f"Posture: {(review_payload.get('cio') or {}).get('market_posture') or '—'}"
                if rev_done
                else "Pending review"
            ),
            "guardrail": "Hold-first bias; allows stocks, ETFs, or tactical cash.",
            "status": "complete" if rev_done else "pending",
            "cost_note": f"₹{rev_cost:.2f} last review",
            "live_artifact": (review_payload.get("verdict_code") or "—") if rev_done else "—",
        },
        {
            "step": 6,
            "title": "After-Tax Switch Math & Action Tickets",
            "agent_name": "After-Tax Switch & LTCG Engine",
            "engine_type": "Deterministic",
            "purpose": "Converts committee convictions into concrete BUY/SELL/SWITCH/WAIT_FOR_LTCG tickets only when net after-tax gain clears the hurdle.",
            "input_summary": "CIO-adjusted CAGRs + FIFO tax lots + brokerage/STT",
            "output_summary": f"{actions_cnt} action ticket(s) · ₹{saved_inr:,.0f} churn/tax saved" if rev_done else "Pending review",
            "guardrail": f"Hurdle +{cfg.long_term_hurdle_cagr*100:.1f}%/yr · LTCG cliff guard {cfg.ltcg_cliff_guard_days}d.",
            "status": "complete" if rev_done else "pending",
            "cost_note": "₹0 (Local Math)",
            "live_artifact": f"{actions_cnt} ticket(s)" if rev_done else "—",
        },
    ]

    return {
        "agents": agents,
        "pipelines": {
            "market_finder": mf_pipeline,
            "portfolio_review": review_pipeline,
        },
        "inter_agent_highlights": _build_inter_agent_highlights(
            mf_payload=mf_payload,
            review_payload=review_payload,
            perf_payload=perf_payload,
            rev_data=rev_data,
        ),
    }


def build_stock_decision_trail(
    *,
    symbol: str,
    profile: dict | None,
    holding: dict | None,
    living_thesis: dict | None,
    latest_finder: dict | None,
    latest_review: dict | None,
    usage_rows: list[dict],
    thesis_records: list[dict] | None = None,
    finder_runs: list[dict] | None = None,
    swap_rows: list[dict] | None = None,
    active_horizon: str = "1Y",
) -> dict:
    finder_apps = _find_finder_appearances(symbol, latest_finder)
    steps = _build_committee_steps(
        symbol=symbol,
        profile=profile,
        living_thesis=living_thesis,
        finder_apps=finder_apps,
        latest_review=latest_review,
    )
    trading_sym = symbol.split(":")[-1].upper()
    norm_runs: list[dict] = []
    for r in usage_rows:
        if (r.get("data") or {}).get("cost_type") == "superseded":
            continue
        norm = _normalize_usage_row(r)
        if not (norm["target"] == symbol or (finder_apps and norm["task"] == "FinderMemo")):
            continue
        ev_time = norm["event_time"]
        task = norm["task"]
        outcome_badge = ""
        headline = ""
        role_output = ""
        highlights: list[str] = []

        exec_mode, _ = TASK_EXECUTION_MODE.get(task, ("AI call", "JSON"))
        role_outputs: list[dict] = []
        if task == "StockCommittee":
            matched = _match_nearest_record(ev_time, thesis_records or [])
            td = (matched or {}).get("data") or living_thesis or {}
            if td:
                st = str(td.get("thesis_status") or "watch").upper()
                conv = td.get("conviction")
                outcome_badge = f"{st} · {float(conv):.1f}/10" if isinstance(conv, (int, float)) else st
                headline = td.get("one_line_verdict") or ""
                role_output = td.get("why_plain_english") or td.get("narrative_delta_qoq") or headline
                role_outputs = _stock_committee_role_outputs(td)
                if isinstance(td.get("bear_3y_cagr"), (int, float)) and isinstance(td.get("bull_3y_cagr"), (int, float)):
                    highlights.append(
                        f"3Y CAGR Band: Bear {td['bear_3y_cagr']*100:+.1f}% · Base {td.get('base_3y_cagr', 0)*100:+.1f}% · Bull {td['bull_3y_cagr']*100:+.1f}%"
                    )
                highlights.extend(list(td.get("bull_case_points") or [])[:2])
                highlights.extend(list(td.get("bear_case_points") or [])[:1])
                if td.get("catalysts"):
                    highlights.append(f"Catalyst: {td['catalysts'][0]}")
            else:
                outcome_badge = "RECORDED"
                headline = f"Committee call for {trading_sym}"

        elif task == "FinderMemo":
            matched = _match_nearest_record(ev_time, finder_runs or [])
            fd = (matched or {}).get("data") or latest_finder or {}
            memo = fd.get("memo") or {}
            fh = memo.get("focus_horizon") or fd.get("focus_horizon") or norm["target"].replace("market_", "")
            role_outputs = _finder_memo_role_outputs(fd, trading_sym=trading_sym)
            vetted_map = {
                str(v.get("trading_symbol") or "").upper(): v
                for v in (memo.get("vetted_picks") or [])
                if v.get("trading_symbol")
            }
            v = vetted_map.get(trading_sym)
            if v:
                verdict = v.get("ai_verdict") or "Vetted"
                conv = v.get("ai_conviction")
                conv_txt = f" {float(conv):.1f}/10" if isinstance(conv, (int, float)) else ""
                outcome_badge = f"{fh} · {verdict}{conv_txt}"
                headline = v.get("ai_thesis") or memo.get("headline") or ""
                parts = []
                if v.get("ai_thesis"):
                    parts.append(str(v["ai_thesis"]))
                if v.get("key_risk"):
                    parts.append(f"Key risk: {v['key_risk']}")
                if v.get("news_catalyst"):
                    parts.append(f"News catalyst: {v['news_catalyst']}")
                role_output = "\n".join(parts)
                # Pull catalyst tags from matching pick if present
                for lst in (fd.get("picks") or {}).values():
                    mp = next((p for p in (lst or []) if str(p.get("trading_symbol") or "").upper() == trading_sym), None)
                    if mp and mp.get("catalyst_tags"):
                        highlights.append("Catalysts: " + ", ".join(mp["catalyst_tags"]))
                        break
                if memo.get("swap_verdict"):
                    highlights.append("Swap verdict: " + str(memo["swap_verdict"]))
                if memo.get("macro_tailwinds"):
                    highlights.append("Macro: " + str(memo["macro_tailwinds"][0])[:140])
            else:
                outcome_badge = f"{fh} · Ranked"
                headline = memo.get("headline") or f"Market Finder scan ({fh})"
                role_output = memo.get("summary") or f"{trading_sym} was ranked in this Market Finder run."
                highlights = ["Macro: " + str(t)[:140] for t in (memo.get("macro_tailwinds") or [])[:2]]

        else:
            outcome_badge = str(norm["status"] or "RECORDED").upper()
            headline = f"{norm['agent']} call for {trading_sym}"

        norm_runs.append(
            {
                **norm,
                "execution_mode": exec_mode,
                "role_outputs": role_outputs,
                "technical_meta": _build_technical_meta(norm),
                "outcome_badge": outcome_badge,
                "headline": headline,
                "role_output": role_output,
                "highlights": highlights[:4],
                "inspect_symbol": symbol,
            }
        )

    norm_runs.sort(key=lambda x: x["event_time"], reverse=True)
    finder_role_contribs = None
    if finder_apps and latest_finder:
        ah = finder_apps[0]["horizon"]
        finder_role_contribs = _synthesize_agent_contributions(
            latest_finder.get("memo"),
            (latest_finder.get("picks") or {}).get(ah) or [],
            ah,
        )
    # Track exact engines & AI roles that participated for this stock
    roles_participated: list[dict[str, str]] = []
    if holding is not None:
        roles_participated.append({"name": "Groww Portfolio & FIFO Engine", "category": "engine"})
    roles_participated.append({"name": "Quant, Reverse-DCF & Forensic Engine", "category": "engine"})
    has_committee_ai = (
        (living_thesis or {}).get("analysis_mode") == "gemini_committee"
        or any(r["task"] == "StockCommittee" for r in norm_runs)
    )
    if has_committee_ai:
        roles_participated.extend(
            [
                {"name": "Filing & Catalyst Analyst", "category": "committee"},
                {"name": "Growth & Moat Analyst", "category": "committee"},
                {"name": "Devil's Advocate", "category": "committee"},
            ]
        )
    rev_data = (latest_review or {}).get("data") or latest_review or {}
    in_review = bool((living_thesis or {}).get("cio_note")) or any(
        v.get("symbol") == symbol for v in (rev_data.get("holding_verdicts") or [])
    ) or any(
        a.get("symbol") == symbol or a.get("challenger_symbol") == symbol
        for a in (rev_data.get("actions") or [])
    )
    if in_review:
        roles_participated.append({"name": "Chief Investment Officer (CIO)", "category": "committee"})
    if finder_apps:
        roles_participated.extend(
            [
                {"name": "Macro & Policy Strategist", "category": "discovery"},
                {"name": "Fundamental Screener", "category": "discovery"},
                {"name": "Risk & Trap Detector", "category": "discovery"},
                {"name": "Swap & Tax Strategist", "category": "discovery"},
            ]
        )
    if holding is not None or finder_apps:
        roles_participated.append({"name": "After-Tax Switch & LTCG Engine", "category": "engine"})

    # Compute final decision & exact swap arbitration context for this stock
    swap_context: dict | None = None
    for row in (swap_rows or []):
        h_obj = row.get("holding") or {}
        best_obj = row.get("best") or None
        if h_obj.get("symbol") == symbol:
            swap_context = {
                "role_in_swap": "holding",
                "verdict": row.get("verdict") or "KEEP",
                "reason": row.get("reason") or "",
                "counterpart_symbol": best_obj.get("symbol") if best_obj else None,
                "counterpart_trading_symbol": best_obj.get("trading_symbol") if best_obj else None,
                "net_edge_inr": best_obj.get("net_edge_inr") if best_obj else None,
                "friction_inr": best_obj.get("friction_inr") if best_obj else None,
                "buy_qty": best_obj.get("buy_qty") if best_obj else None,
                "buy_notional_inr": best_obj.get("buy_notional_inr") if best_obj else None,
                "wait_days": row.get("wait_days"),
            }
            break
        if best_obj and best_obj.get("symbol") == symbol:
            swap_context = {
                "role_in_swap": "best_replacement",
                "verdict": row.get("verdict") or "SWAP",
                "reason": row.get("reason") or "",
                "counterpart_symbol": h_obj.get("symbol"),
                "counterpart_trading_symbol": h_obj.get("trading_symbol"),
                "net_edge_inr": best_obj.get("net_edge_inr"),
                "friction_inr": best_obj.get("friction_inr"),
                "buy_qty": best_obj.get("buy_qty"),
                "buy_notional_inr": best_obj.get("buy_notional_inr"),
                "wait_days": row.get("wait_days"),
            }
            break
        alt_match = next((a for a in (row.get("alternatives") or []) if a.get("symbol") == symbol), None)
        if alt_match:
            swap_context = {
                "role_in_swap": "runner_up",
                "verdict": "RUNNER_UP",
                "reason": f"Runner-up replacement for {h_obj.get('trading_symbol') or 'holding'}",
                "counterpart_symbol": h_obj.get("symbol"),
                "counterpart_trading_symbol": h_obj.get("trading_symbol"),
                "net_edge_inr": alt_match.get("net_edge_inr"),
                "friction_inr": alt_match.get("friction_inr"),
                "buy_qty": alt_match.get("buy_qty"),
                "buy_notional_inr": alt_match.get("buy_notional_inr"),
                "wait_days": None,
            }
            break
        trap_match = next((t for t in (row.get("excluded_traps") or []) if t.get("symbol") == symbol), None)
        if trap_match:
            swap_context = {
                "role_in_swap": "excluded_trap",
                "verdict": "EXCLUDED_TRAP",
                "reason": trap_match.get("key_risk") or "Excluded from swap pool as Avoid Trap.",
                "counterpart_symbol": h_obj.get("symbol"),
                "counterpart_trading_symbol": h_obj.get("trading_symbol"),
                "net_edge_inr": None,
                "friction_inr": None,
                "buy_qty": None,
                "buy_notional_inr": None,
                "wait_days": None,
            }
            break

    rev_verdict = next(
        (v for v in (rev_data.get("holding_verdicts") or []) if v.get("symbol") == symbol),
        None,
    )
    rev_action = next(
        (a for a in (rev_data.get("actions") or []) if a.get("symbol") == symbol or a.get("challenger_symbol") == symbol),
        None,
    )
    primary_app = next(
        (a for a in finder_apps if a.get("horizon") == active_horizon),
        finder_apps[0] if finder_apps else None,
    )
    thesis = living_thesis or {}
    t_status = str(thesis.get("thesis_status") or "").lower()
    ai_v = (primary_app or {}).get("ai_verdict")

    if rev_action and rev_action.get("symbol") == symbol and rev_action.get("action_type") in ("SELL", "SWITCH", "TRIM"):
        fd_badge = f"{rev_action['action_type']} · {('THESIS BROKEN' if t_status == 'broken' else 'ACTION REQUIRED')}"
        fd_tone = "negative"
        fd_headline = rev_action.get("headline") or thesis.get("one_line_verdict") or "Action recommended by review."
    elif ai_v == "Avoid Trap" or (swap_context and swap_context["role_in_swap"] == "excluded_trap"):
        fd_badge = "AVOID TRAP"
        fd_tone = "negative"
        fd_headline = (primary_app or {}).get("ai_thesis") or (swap_context or {}).get("reason") or "Flagged as a risk/valuation trap."
    elif swap_context and swap_context["role_in_swap"] == "best_replacement":
        prefix = f"{ai_v.upper()} · " if ai_v else ""
        fd_badge = f"{prefix}#1 SWAP" if swap_context["verdict"] in ("SWAP", "WAIT_THEN_SWAP") else f"{prefix}TOP CANDIDATE"
        fd_tone = "positive"
        fd_headline = (primary_app or {}).get("ai_thesis") or swap_context["reason"] or thesis.get("one_line_verdict") or ""
    elif ai_v in ("Top Buy", "Strong Buy"):
        fd_badge = ai_v.upper()
        fd_tone = "positive"
        fd_headline = (primary_app or {}).get("ai_thesis") or (primary_app or {}).get("why_now") or ""
    elif rev_verdict:
        rv = str(rev_verdict.get("verdict") or "HOLD").upper()
        fd_badge = rv
        fd_tone = "positive" if rv == "HOLD" and t_status == "strong" else ("negative" if rv == "SELL" else "warn")
        fd_headline = rev_verdict.get("reason") or thesis.get("one_line_verdict") or ""
    elif t_status == "broken":
        fd_badge = "THESIS BROKEN"
        fd_tone = "negative"
        fd_headline = thesis.get("one_line_verdict") or "Business quality has deteriorated."
    elif t_status == "strong":
        fd_badge = "STRONG COMPOUNDER"
        fd_tone = "positive"
        fd_headline = thesis.get("one_line_verdict") or "Quality and growth remain strong."
    elif primary_app:
        fd_badge = (ai_v or "WATCHLIST").upper()
        fd_tone = "neutral"
        fd_headline = (primary_app or {}).get("why_now") or "Shortlisted in Market Finder."
    else:
        fd_badge = "WATCH"
        fd_tone = "warn"
        fd_headline = thesis.get("one_line_verdict") or "Click Fresh AI Analysis for a full verdict."

    latest_call = norm_runs[0] if norm_runs else None
    final_decision = {
        "badge": fd_badge,
        "tone": fd_tone,
        "headline": fd_headline,
        "horizon": active_horizon,
        "swap_context": swap_context,
        "latest_ai_cost_inr": latest_call.get("cost_inr") if latest_call else None,
        "latest_ai_latency_sec": latest_call.get("latency_sec") if latest_call else None,
    }

    return {
        "symbol": symbol,
        "is_held": holding is not None,
        "in_market_finder": len(finder_apps) > 0,
        "finder_appearances": finder_apps,
        "finder_role_contributions": finder_role_contribs,
        "roles_participated": roles_participated,
        "final_decision": final_decision,
        "committee_steps": steps,
        "ai_runs": norm_runs[:10],
    }


def _aggregate_agent_performance(session, cfg) -> dict:
    all_raw = records(session, "model_usage")
    by_task: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "task": "",
            "agent": "",
            "calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
            "cost_inr": 0.0,
            "latency_sum": 0.0,
            "fallback_count": 0,
            "models_used": set(),
            "last_run_at": "",
        }
    )
    total_calls = 0
    total_in = 0
    total_out = 0
    total_usd = 0.0
    total_inr = 0.0
    total_lat = 0.0
    total_fb = 0
    normalized_all: list[dict] = []

    for rec in all_raw:
        if (rec.get("data") or {}).get("cost_type") == "superseded":
            continue
        row = _normalize_usage_row(rec)
        normalized_all.append(row)
        b = by_task[row["task"]]
        b["task"] = row["task"]
        b["agent"] = row["agent"]
        b["calls"] += 1
        b["input_tokens"] += row["input_tokens"]
        b["output_tokens"] += row["output_tokens"]
        b["cost_usd"] += row["cost_usd"]
        b["cost_inr"] += row["cost_inr"]
        b["latency_sum"] += row["latency_sec"]
        if row["fallback_used"]:
            b["fallback_count"] += 1
        if row["model"] and row["model"] != "—":
            b["models_used"].add(row["model"])
        if row["event_time"] > b["last_run_at"]:
            b["last_run_at"] = row["event_time"]

        total_calls += 1
        total_in += row["input_tokens"]
        total_out += row["output_tokens"]
        total_usd += row["cost_usd"]
        total_inr += row["cost_inr"]
        total_lat += row["latency_sec"]
        if row["fallback_used"]:
            total_fb += 1

    by_agent = []
    for b in by_task.values():
        calls = max(1, b["calls"])
        by_agent.append(
            {
                "task": b["task"],
                "agent": b["agent"],
                "roles_played": list(TASK_ROLES_PLAYED.get(b["task"], [b["agent"]])),
                "calls": b["calls"],
                "avg_latency_sec": round(b["latency_sum"] / calls, 2),
                "input_tokens": b["input_tokens"],
                "output_tokens": b["output_tokens"],
                "cost_usd": round(b["cost_usd"], 5),
                "cost_inr": round(b["cost_inr"], 3),
                "fallback_count": b["fallback_count"],
                "fallback_rate_pct": round(100.0 * b["fallback_count"] / calls, 1),
                "models_used": sorted(b["models_used"]),
                "last_run_at": b["last_run_at"],
            }
        )
    by_agent.sort(key=lambda x: x["calls"], reverse=True)
    normalized_all.sort(key=lambda x: x["event_time"], reverse=True)
    spent_usd = monthly_ai_spend_usd(session)
    return {
        "summary": {
            "total_calls": total_calls,
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_cost_usd": round(total_usd, 5),
            "total_cost_inr": round(total_inr, 3),
            "avg_latency_sec": round(total_lat / total_calls, 2) if total_calls else 0.0,
            "fallback_count": total_fb,
            "fallback_rate_pct": round(100.0 * total_fb / total_calls, 1) if total_calls else 0.0,
            "monthly_spent_usd": spent_usd,
            "monthly_spent_inr": round(spent_usd * cfg.usd_to_inr, 2),
            "monthly_budget_usd": cfg.monthly_ai_budget_usd,
            "monthly_budget_inr": round(cfg.monthly_ai_budget_usd * cfg.usd_to_inr, 0),
        },
        "by_agent": by_agent,
        "recent_runs": normalized_all[:30],
    }


def build_audit_trail_payload(session) -> dict:
    """Build complete Decision Trail & Agent Audit payload across Finder, Review, and AI Telemetry."""
    cfg = get_advisor_settings(session)
    active_h = cfg.investment_horizon
    state = portfolio(session)
    scanned = scan_universe(session)
    by_sym = {p["symbol"]: p for p in scanned}
    latest_rev = latest(session, "advisor_review", "portfolio")
    rich_holdings = enrich_holdings_with_intelligence(session, state, by_sym, latest_rev)
    capital = state.get("capital") or state.get("cash") or 0.0

    # 1. Market Finder Trail
    finder = latest_finder_run(session)
    if finder:
        picks_h = (finder.get("picks") or {}).get(active_h) or []
        memo = finder.get("memo") or None
        raw_ft = finder.get("funnel_trace") or {}
        ft_by_h = (raw_ft.get("by_horizon") or {}).get(active_h)
        strat = HORIZON_STRATEGY.get(active_h) or HORIZON_STRATEGY["1Y"]
        funnel_trace = {
            "universe_total": int(raw_ft.get("universe_total") or finder.get("universe_size") or 0),
            "passed_liquidity_gate": int(raw_ft.get("passed_liquidity_gate") or finder.get("scanned_ok") or 0),
            "rejected_counts": raw_ft.get("rejected_counts") or {},
            "shortlist_total": int(raw_ft.get("shortlist_total") or finder.get("finalists") or 0),
            "fundamentals_attempted": int(raw_ft.get("fundamentals_attempted") or finder.get("finalists") or 0),
            "fundamentals_ok": int(raw_ft.get("fundamentals_ok") or 0),
            "has_exact_rejections": bool(raw_ft),
            "active_horizon_funnel": ft_by_h
            or {
                "strategy_name": strat["name"],
                "weights": strat["weights"],
                "eligible_count": len(picks_h),
                "excluded_forensic": [],
                "excluded_negative_base": 0,
                "sector_capped": [],
                "selected_count": len(picks_h),
            },
        }
        picks_audit = [
            {
                "symbol": p["symbol"],
                "trading_symbol": p["trading_symbol"],
                "company_name": p.get("company_name") or p["trading_symbol"],
                "sector": p.get("sector") or "Diversified",
                "instrument_type": p.get("instrument_type") or "equity",
                "price": p.get("price"),
                "score": p.get("score"),
                "horizon_bear": p.get("horizon_bear"),
                "horizon_base": p.get("horizon_base"),
                "horizon_bull": p.get("horizon_bull"),
                "prob_gain": p.get("prob_gain"),
                "score_breakdown": _infer_score_breakdown(p, active_h, idx, len(picks_h)),
                "forensic": p.get("forensic") or {},
                "reverse_dcf": p.get("reverse_dcf") or {},
                "catalyst_tags": p.get("catalyst_tags") or [],
                "news_catalyst": p.get("news_catalyst") or "",
                "ai_verdict": p.get("ai_verdict"),
                "ai_conviction": p.get("ai_conviction"),
                "ai_thesis": p.get("ai_thesis"),
                "key_risk": p.get("key_risk"),
                "why_now": p.get("why_now"),
            }
            for idx, p in enumerate(picks_h, start=1)
        ]
        swap_rows = []
        if rich_holdings or state.get("cash", 0) > 0:
            tax_sum = annual_summary(session)
            sw_all = build_swap_report(
                holdings=rich_holdings,
                cash=float(state.get("cash") or 0.0),
                capital=float(capital),
                run=finder,
                tax_summary=tax_sum,
                cfg=cfg,
            )
            swap_rows = (sw_all.get(active_h) or {}).get("rows") or []

        mf_payload = {
            "available": True,
            "run_id": finder.get("run_id"),
            "generated_at": finder.get("generated_at"),
            "ai_verified_at": finder.get("ai_verified_at"),
            "focus_horizon": finder.get("focus_horizon") or active_h,
            "active_horizon": active_h,
            "strategy": strat,
            "funnel_trace": funnel_trace,
            "market_pulse": finder.get("market_pulse"),
            "picks_audit": picks_audit,
            "agent_contributions": _synthesize_agent_contributions(memo, picks_h, active_h),
            "memo_telemetry": (
                {
                    "mode": memo.get("mode"),
                    "model_used": memo.get("model_used"),
                    "requested_model": memo.get("requested_model"),
                    "fallback_used": bool(memo.get("fallback_used", False)),
                    "fallback_reason": memo.get("fallback_reason"),
                    "thinking_level": memo.get("thinking_level"),
                    "cost_inr": memo.get("cost_inr", finder.get("ai_cost_inr", 0.0)),
                    "focus_horizon": memo.get("focus_horizon"),
                }
                if memo
                else None
            ),
            "swap_decisions": swap_rows,
            "macro_headlines_count": len(((finder.get("macro_catalysts") or {}).get("headlines") or [])),
        }
    else:
        mf_payload = {
            "available": False,
            "active_horizon": active_h,
            "strategy": HORIZON_STRATEGY.get(active_h) or HORIZON_STRATEGY["1Y"],
            "picks_audit": [],
            "swap_decisions": [],
        }

    # 2. Portfolio Review 5-Stage Committee Trail
    rev_data = (latest_rev or {}).get("data") or None
    stock_trails: list[dict] = []
    seen_syms: set[str] = set()
    if rev_data or rich_holdings:
        candidates_to_show: list[tuple[str, bool, dict | None]] = []
        for h in rich_holdings:
            candidates_to_show.append((h["symbol"], True, h))
        for c in ((rev_data or {}).get("top_challengers") or [])[:6]:
            csym = c.get("symbol")
            if csym and csym not in {x[0] for x in candidates_to_show}:
                candidates_to_show.append((csym, False, None))
        for sym, is_held, h_entry in candidates_to_show:
            if sym in seen_syms:
                continue
            seen_syms.add(sym)
            prof = by_sym.get(sym)
            lt_rec = latest(session, "living_thesis", sym)
            lt_data = lt_rec["data"] if lt_rec else (prof or {}).get("living_thesis")
            finder_apps = _find_finder_appearances(sym, finder)
            steps = _build_committee_steps(
                symbol=sym,
                profile=prof,
                living_thesis=lt_data,
                finder_apps=finder_apps,
                latest_review=latest_rev,
            )
            rev_verdict = next(
                (v for v in ((rev_data or {}).get("holding_verdicts") or []) if v.get("symbol") == sym),
                None,
            )
            stock_trails.append(
                {
                    "symbol": sym,
                    "trading_symbol": sym.split(":")[-1],
                    "company_name": (h_entry or {}).get("company_name") or (prof or {}).get("company_name") or sym.split(":")[-1],
                    "is_held": is_held,
                    "thesis_status": (lt_data or {}).get("thesis_status") or (h_entry or {}).get("thesis_status") or "watch",
                    "conviction": (lt_data or {}).get("conviction"),
                    "action_label": (rev_verdict or {}).get("verdict") or ("CANDIDATE" if not is_held else "HOLD"),
                    "analysis_mode": (lt_data or {}).get("analysis_mode") or "deterministic_quant_rdcf",
                    "model_used": format_engine_label((lt_data or {}).get("model_used") or "Quant & Forensic Engine"),
                    "roles_played": [
                        r["name"]
                        for r in (
                            ([{"name": "Groww Portfolio & FIFO Engine"}] if is_held else [])
                            + [{"name": "Quant & Forensic Engine"}]
                            + (
                                [
                                    {"name": "Filing & Catalyst Analyst"},
                                    {"name": "Growth & Moat Analyst"},
                                    {"name": "Devil's Advocate"},
                                ]
                                if (lt_data or {}).get("analysis_mode") == "gemini_committee"
                                else []
                            )
                            + ([{"name": "Chief Investment Officer (CIO)"}] if rev_verdict or (lt_data or {}).get("cio_note") else [])
                        )
                    ],
                    "steps": steps,
                }
            )

    review_payload = {
        "available": rev_data is not None,
        "review_id": latest_rev["id"] if latest_rev else None,
        "created_at": latest_rev["event_time"] if latest_rev else None,
        "verdict_code": (rev_data or {}).get("verdict_code"),
        "horizon_key": (rev_data or {}).get("horizon_key") or active_h,
        "cio": (rev_data or {}).get("cio"),
        "ai_telemetry": (rev_data or {}).get("ai_telemetry"),
        "stock_trails": stock_trails,
    }

    # 3. Technical Agent Performance & Telemetry
    perf_payload = _aggregate_agent_performance(session, cfg)

    # 4. System Architecture, Pipelines & Live Inter-Agent Highlights
    sys_arch = _build_system_architecture(
        cfg=cfg,
        mf_payload=mf_payload,
        review_payload=review_payload,
        perf_payload=perf_payload,
        state=state,
        rev_data=rev_data,
    )

    return {
        "active_horizon": active_h,
        "system_architecture": sys_arch,
        "market_finder": mf_payload,
        "portfolio_review": review_payload,
        "agent_performance": perf_payload,
    }


AGENT_CALL_SPECS: dict[str, tuple[str, str | None, str]] = {
    "filing_extractor": ("StockCommittee", "filing_extractor", "Role 1: Filing & Catalyst Analyst"),
    "growth_analyst": ("StockCommittee", "growth_analyst", "Role 2: Growth & Moat Analyst"),
    "devils_advocate": ("StockCommittee", "devils_advocate", "Role 3: Devil's Advocate"),
    "StockCommittee": ("StockCommittee", None, "Equity Research Committee"),
    "cio": ("CIOPortfolioSynthesis", None, "Role 4: Chief Investment Officer (CIO)"),
    "CIOPortfolioSynthesis": ("CIOPortfolioSynthesis", None, "Role 4: Chief Investment Officer (CIO)"),
    "finder_picker": ("FinderMemo", None, "Market Discovery AI Strategist"),
    "FinderMemo": ("FinderMemo", None, "Market Discovery AI Strategist"),
    "advisor_chat": ("AdvisorChat", None, "Portfolio Q&A Advisor"),
    "AdvisorChat": ("AdvisorChat", None, "Portfolio Q&A Advisor"),
}


def _parse_ts(val: str | None) -> float | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(str(val).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _match_nearest_record(target_time: str, candidates: list[dict]) -> dict | None:
    if not candidates:
        return None
    t0 = _parse_ts(target_time)
    if t0 is None:
        return candidates[-1]
    best_near = None
    best_near_diff = 121.0
    for rec in candidates:
        tr = _parse_ts(rec.get("event_time") or (rec.get("data") or {}).get("updated_at"))
        if tr is None:
            continue
        diff = abs(tr - t0)
        if diff < best_near_diff:
            best_near_diff = diff
            best_near = rec
    if best_near is not None:
        return best_near
    return candidates[-1]


def build_agent_calls_payload(session, agent_id: str, limit: int = 30) -> dict | None:
    """Return on-demand per-call telemetry and role-specific output for one agent."""
    spec = AGENT_CALL_SPECS.get(agent_id)
    if not spec:
        return None
    task, role_key, display_name = spec
    clamped = max(1, min(100, int(limit or 30)))

    matching_raw = [
        r
        for r in records(session, "model_usage")
        if (r.get("data") or {}).get("task") == task
        and (r.get("data") or {}).get("cost_type") != "superseded"
    ]
    matching_raw.sort(key=lambda r: r.get("event_time") or "", reverse=True)
    total_calls = len(matching_raw)
    selected_raw = matching_raw[:clamped]

    # Preload only the relevant output table once
    theses_by_sym: dict[str, list[dict]] = defaultdict(list)
    reviews_all: list[dict] = []
    finder_runs_all: list[dict] = []
    chat_turns_all: list[dict] = []

    if task == "StockCommittee":
        for rec in records(session, "living_thesis"):
            theses_by_sym[rec.get("key") or ""].append(rec)
    elif task == "CIOPortfolioSynthesis":
        reviews_all = records(session, "advisor_review", "portfolio")
    elif task == "FinderMemo":
        finder_runs_all = records(session, "market_finder_run", "latest")
    elif task == "AdvisorChat":
        chat_turns_all = records(session, "advisor_chat", "turn")

    calls: list[dict] = []
    for rec in selected_raw:
        base = _normalize_usage_row(rec)
        target = base["target"]
        ev_time = base["event_time"]
        outcome_badge = ""
        headline = ""
        role_output = ""
        highlights: list[str] = []
        inspect_symbol = target if target.startswith(("NSE:", "BSE:")) else None

        exec_mode, _ = TASK_EXECUTION_MODE.get(task, ("AI call", "JSON"))
        role_outputs: list[dict] = []
        if task == "StockCommittee":
            matched = _match_nearest_record(ev_time, theses_by_sym.get(target, []))
            td = (matched or {}).get("data") or {}
            if td:
                st = str(td.get("thesis_status") or "watch").upper()
                conv = td.get("conviction")
                outcome_badge = f"{st} · {float(conv):.1f}/10" if isinstance(conv, (int, float)) else st
                headline = td.get("one_line_verdict") or ""
                role_outputs = _stock_committee_role_outputs(td)
                afb = td.get("agent_feedback") or {}
                if role_key == "filing_extractor":
                    role_output = afb.get("filing_extractor") or td.get("narrative_delta_qoq") or "No filing delta saved."
                    highlights = [f"Catalyst: {c}" for c in (td.get("catalysts") or [])[:3]]
                    if td.get("cited_evidence_ids"):
                        highlights.append(f"Cited {len(td['cited_evidence_ids'])} evidence source ID(s)")
                elif role_key == "growth_analyst":
                    role_output = afb.get("growth_analyst") or td.get("why_plain_english") or headline
                    if isinstance(td.get("bear_3y_cagr"), (int, float)) and isinstance(td.get("bull_3y_cagr"), (int, float)):
                        highlights.append(
                            f"3Y CAGR Band: Bear {td['bear_3y_cagr']*100:+.1f}% · Base {td.get('base_3y_cagr', 0)*100:+.1f}% · Bull {td['bull_3y_cagr']*100:+.1f}%"
                        )
                    highlights.extend(list(td.get("bull_case_points") or [])[:3])
                elif role_key == "devils_advocate":
                    ruin = td.get("permanent_loss_risk") or "unknown"
                    bears = list(td.get("bear_case_points") or [])
                    role_output = afb.get("devils_advocate") or (bears[0] if bears else f"Permanent-loss risk rated {ruin}.")
                    highlights = [f"Permanent-loss risk: {ruin}"]
                    highlights.extend(bears[:2])
                    highlights.extend([f"Exit trigger: {b}" for b in (td.get("thesis_breakers") or [])[:2]])
                else:
                    role_output = td.get("why_plain_english") or td.get("narrative_delta_qoq") or headline
                    highlights = list(td.get("bull_case_points") or [])[:2] + list(td.get("bear_case_points") or [])[:2]
            else:
                outcome_badge = "RECORDED"
                headline = f"Committee call for {target}"
                role_output = "Matching thesis record not found (may have been superseded)."

        elif task == "CIOPortfolioSynthesis":
            matched = _match_nearest_record(ev_time, reviews_all)
            rd = (matched or {}).get("data") or {}
            cio = rd.get("cio") or {}
            if cio:
                outcome_badge = cio.get("market_posture") or rd.get("verdict_code") or "CIO"
                headline = cio.get("headline") or ""
                role_output = cio.get("executive_letter") or ""
                role_outputs = [
                    {
                        "role": "Chief Investment Officer (CIO)",
                        "stance": "decision",
                        "statement": str(role_output or headline),
                    }
                ]
                for adj in (cio.get("stock_adjustments") or [])[:3]:
                    highlights.append(
                        f"{(adj.get('symbol') or '').split(':')[-1]}: {adj.get('thesis_status')} ({adj.get('conviction')}/10) — {adj.get('cio_note', '')}"
                    )
                if not highlights:
                    highlights = list(cio.get("portfolio_risks") or [])[:3]
            else:
                outcome_badge = "CIO"
                headline = "Portfolio synthesis call"
                role_output = "Matching review snapshot not available."

        elif task == "FinderMemo":
            matched = _match_nearest_record(ev_time, finder_runs_all)
            fd = (matched or {}).get("data") or {}
            memo = fd.get("memo") or {}
            if memo:
                fh = memo.get("focus_horizon") or fd.get("focus_horizon") or target.replace("market_", "")
                vetted = memo.get("vetted_picks") or []
                outcome_badge = f"{fh} · {len(vetted)} vetted"
                headline = memo.get("headline") or ""
                role_output = memo.get("swap_verdict") or memo.get("summary") or ""
                role_outputs = _finder_memo_role_outputs(fd)
                top_buys = [v.get("trading_symbol") for v in vetted if v.get("ai_verdict") in ("Top Buy", "Strong Buy")]
                traps = [v.get("trading_symbol") for v in vetted if v.get("ai_verdict") == "Avoid Trap"]
                if top_buys:
                    highlights.append("Top/Strong Buys: " + ", ".join(filter(None, top_buys[:4])))
                if traps:
                    highlights.append("Flagged Avoid Trap: " + ", ".join(filter(None, traps[:4])))
                if memo.get("macro_tailwinds"):
                    highlights.append("Macro: " + memo["macro_tailwinds"][0][:140])
            else:
                outcome_badge = "SCAN"
                headline = f"Market Finder vetting ({target})"
                role_output = "Matching Market Finder memo snapshot not available."

        elif task == "AdvisorChat":
            matched = _match_nearest_record(ev_time, chat_turns_all)
            cd = (matched or {}).get("data") or {}
            if cd:
                outcome_badge = "Q&A"
                headline = str(cd.get("question") or "")[:160]
                ans = str(cd.get("answer_markdown") or "")
                role_output = ans[:420] + ("..." if len(ans) > 420 else "")
                role_outputs = [
                    {
                        "role": "Portfolio Q&A Advisor",
                        "stance": "decision",
                        "statement": role_output,
                    }
                ]
                highlights = list(cd.get("key_takeaways") or [])[:3]
            else:
                outcome_badge = "Q&A"
                headline = "Personal Advisor chat call"
                role_output = "Matching chat turn not available."

        calls.append(
            {
                **base,
                "execution_mode": exec_mode,
                "role_outputs": role_outputs,
                "technical_meta": _build_technical_meta(base),
                "outcome_badge": outcome_badge,
                "headline": headline,
                "role_output": role_output,
                "highlights": highlights[:4],
                "inspect_symbol": inspect_symbol,
            }
        )

    return {
        "agent_id": agent_id,
        "agent_name": display_name,
        "task": task,
        "role_key": role_key,
        "active_role": ROLE_KEY_LABELS.get(role_key) if role_key else None,
        "roles_played": list(TASK_ROLES_PLAYED.get(task, [display_name])),
        "total_calls": total_calls,
        "calls": calls,
    }
