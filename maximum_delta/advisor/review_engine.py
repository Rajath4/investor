"""End-to-End Personal Investment Advisor Review Orchestrator & Overview Payload Builder."""

from datetime import datetime, timedelta, timezone
import logging

from ..db import append, latest, records, stamp
from ..lots import anniversary, parse_utc
from ..portfolio import portfolio
from ..tax import annual_summary
from .committee import (
    analyze_stock_committee,
    monthly_ai_spend_usd,
    synthesize_cio_portfolio,
)
from .market_data import fetch_india_macro_catalysts, refresh_universe_data
from .quant_brain import scan_universe
from .outlook import build_outlook
from .settings_store import (
    GEMINI_MODEL_CATALOG,
    THINKING_LEVELS,
    credentials_health,
    get_advisor_settings,
    horizon_spec,
    schedule_status,
)
from .switch_engine import build_portfolio_action_plan
from .universe_seed import seed_default_universe

logger = logging.getLogger("maximum_delta.advisor.review_engine")


def run_full_advisor_review(
    session,
    *,
    refresh_market: bool = True,
    auto_sync_groww: bool = False,
    trigger: str = "manual",
    model_override: str | None = None,
    thinking_level_override: str | None = None,
    progress_cb=None,
    transport=None,
) -> dict:
    """Execute the complete v2 Investor Brain Review with transparent step-by-step callbacks."""
    cfg = get_advisor_settings(session)
    if model_override or thinking_level_override:
        patch_cfg = {}
        if model_override:
            patch_cfg["gemini_fast_model"] = model_override
            patch_cfg["gemini_deep_model"] = model_override
        if thinking_level_override:
            patch_cfg["gemini_thinking_level"] = thinking_level_override
        cfg = cfg.model_copy(update=patch_cfg)
    creds = credentials_health()

    # Optional pre-review Groww sync when enabled & credentials exist
    sync_summary = None
    if auto_sync_groww and creds["groww_ready"]:
        try:
            from .groww_sync import sync_groww_portfolio

            if progress_cb:
                progress_cb(8, "Auto-syncing live Groww holdings & cash before review...")
            sync_summary = sync_groww_portfolio(session, refresh_prices=False)
        except Exception as exc:
            logger.warning("pre_review_groww_sync_skipped err=%s", type(exc).__name__)

    if progress_cb:
        progress_cb(14, "Preparing unrestricted Indian Stock & ETF opportunity universe...")
    universe_keys = seed_default_universe(session, extra_symbols=cfg.watchlist)
    session.commit()  # release the SQLite write lock before slow network / AI work
    state = portfolio(session)
    held_keys = [h["symbol"] for h in state["holdings"]]
    all_tracked = sorted(set(universe_keys) | set(held_keys))

    # Refresh live prices & fundamentals if requested (and only when not running isolated offline fixtures)
    existing_price_cnt = len(records(session, "price"))
    if refresh_market and (existing_price_cnt == 0 or trigger in ("manual", "scheduled")):
        if progress_cb:
            progress_cb(22, f"Refreshing market history & fundamentals across {len(all_tracked)} stocks & ETFs...")
        # Prioritize held stocks + watchlist + top 28 liquid universe names for fast turnaround
        priority_syms = sorted(set(held_keys) | set(cfg.watchlist) | set(universe_keys[:32]))
        refresh_universe_data(
            session,
            priority_syms,
            fetch_fundamentals=True,
            news_symbols=set(held_keys) | set(cfg.watchlist),
            progress_cb=(
                lambda done, tot, msg: progress_cb(22 + int(22 * done / max(1, tot)), msg)
            )
            if progress_cb
            else None,
        )
        session.commit()
        state = portfolio(session)

    if progress_cb:
        progress_cb(48, "Running deterministic 5-Lens Quant, Reverse-DCF & Forensic Ruin-Risk scan...")
    scanned = scan_universe(session)
    profiles_by_sym = {p["symbol"]: p for p in scanned}

    # Select candidates for the 4-Role Gemini Investment Committee:
    # 1) Every currently held stock/ETF
    # 2) Top 6 external challengers (stocks & ETFs)
    held_set = set(held_keys)
    top_challengers = [
        p
        for p in scanned
        if p["symbol"] not in held_set and p["forensic"]["ruin_risk"] != "high"
    ][:6]

    committee_targets = []
    for sym in held_keys:
        if sym in profiles_by_sym:
            committee_targets.append((profiles_by_sym[sym], True))
    for chal in top_challengers:
        committee_targets.append((chal, False))

    dossiers: dict[str, dict] = {}
    cache_hits = 0
    fresh_llm_calls = 0
    review_cost_usd = 0.0

    holdings_map = {h["symbol"]: h for h in state["holdings"]}
    total_targets = max(1, len(committee_targets))
    for idx, (prof, is_held) in enumerate(committee_targets, start=1):
        sym = prof["symbol"]
        if progress_cb:
            progress_cb(
                52 + int(24 * idx / total_targets),
                f"Evaluating {sym.split(':')[-1]} ({'Held' if is_held else 'Challenger'} {idx}/{total_targets})...",
            )
        h_ctx = None
        if is_held and sym in holdings_map:
            h = holdings_map[sym]
            h_ctx = {
                "quantity": h["quantity"],
                "average_buy_price": round(h["average_price"], 2),
                "market_value_inr": round(h.get("market_value") or 0, 0),
                "unrealized_pnl_inr": round(h.get("unrealized_pnl") or 0, 0),
            }
        dossier, meta = analyze_stock_committee(
            session,
            prof,
            cfg,
            is_held=is_held,
            holding_context=h_ctx,
            transport=transport,
        )
        dossiers[sym] = dossier
        session.commit()
        if meta.get("cached"):
            cache_hits += 1
        else:
            if dossier.get("analysis_mode") == "gemini_committee":
                fresh_llm_calls += 1
            review_cost_usd += float(meta.get("cost_usd") or 0.0)

    # Also ensure remaining scanned candidates have a lightweight dossier dictionary for the switch engine
    for p in scanned:
        if p["symbol"] not in dossiers:
            dossiers[p["symbol"]] = p.get("living_thesis") or {
                "symbol": p["symbol"],
                "thesis_status": "strong" if p["quant_score"] >= 70 else "watch",
                "conviction": round(min(9.0, max(4.0, p["quant_score"] / 11.0)), 1),
                "base_3y_cagr": p["base_3y_cagr"],
                "bear_3y_cagr": p["bear_3y_cagr"],
                "bull_3y_cagr": p["bull_3y_cagr"],
                "permanent_loss_risk": p["forensic"]["ruin_risk"],
                "one_line_verdict": "; ".join(p.get("reasons", [])[:2]),
            }

    user_overrides = [
        r["data"] for r in records(session, "advisor_action_response")[-15:]
    ]

    macro_headlines = []
    if refresh_market and trigger in ("manual", "scheduled"):
        try:
            macro_data = fetch_india_macro_catalysts()
            macro_headlines = (macro_data or {}).get("headlines") or []
        except Exception as exc:
            logger.debug("cio_macro_news_skipped err=%s", type(exc).__name__)

    if progress_cb:
        progress_cb(80, "Chief Investment Officer synthesizing holistic portfolio strategy...")
    cio_memo, cio_meta = synthesize_cio_portfolio(
        session,
        portfolio_state=state,
        held_profiles=[profiles_by_sym[s] for s in held_keys if s in profiles_by_sym],
        challenger_profiles=top_challengers,
        dossiers=dossiers,
        user_overrides=user_overrides,
        cfg=cfg,
        macro_headlines=macro_headlines,
        transport=transport,
    )
    review_cost_usd += float(cio_meta.get("cost_usd") or 0.0)
    if cio_meta.get("status") == "complete":
        fresh_llm_calls += 1

    spec = horizon_spec(cfg)
    if progress_cb:
        progress_cb(90, f"Running {spec['title']} After-Tax Switch Math & LTCG Cliff Guard...")
    tax_sum = annual_summary(session)
    plan = build_portfolio_action_plan(
        portfolio_state=state,
        profiles_by_sym=profiles_by_sym,
        dossiers=dossiers,
        challengers=scanned,
        tax_summary=tax_sum,
        cfg=cfg,
    )

    review_payload = {
        "trigger": trigger,
        "reviewed_at": stamp(),
        "horizon_key": spec["key"],
        "horizon_label": spec["label"],
        "horizon_title": spec["title"],
        "portfolio_snapshot": {
            "capital": state["capital"],
            "cash": state["cash"],
            "holdings_count": len(state["holdings"]),
            "net_contributions": state["net_contributions"],
            "investment_pnl": state["investment_pnl"],
        },
        "cio": cio_memo,
        "verdict_code": plan["verdict_code"],
        "actions": plan["actions"],
        "holding_verdicts": plan["holding_verdicts"],
        "churn_and_tax_saved_inr": plan["churn_and_tax_saved_inr"],
        "projected_position_count": plan["projected_position_count"],
        "top_challengers": [
            {
                "symbol": c["symbol"],
                "company_name": c["company_name"],
                "instrument_type": c["instrument_type"],
                "sector": c["sector"],
                "price": c["price"],
                "primary_lens": c["primary_lens"],
                "quant_score": c["quant_score"],
                "base_3y_cagr": dossiers[c["symbol"]].get("base_3y_cagr", c["base_3y_cagr"]),
                "conviction": dossiers[c["symbol"]].get("conviction", 7.0),
                "one_line_verdict": dossiers[c["symbol"]].get("one_line_verdict", ""),
            }
            for c in top_challengers
        ],
        "ai_telemetry": {
            "cache_hits_zero_cost": cache_hits,
            "fresh_gemini_calls": fresh_llm_calls,
            "review_cost_usd": round(review_cost_usd, 6),
            "review_cost_inr": round(review_cost_usd * cfg.usd_to_inr, 2),
            "fast_model": cfg.gemini_fast_model,
            "deep_model": cfg.gemini_deep_model,
        },
        "sync_before_review": sync_summary,
    }

    saved = append(
        session,
        "advisor_review",
        "portfolio",
        review_payload,
        source=f"Advisor v2 ({trigger})",
    )

    if progress_cb:
        progress_cb(100, "Advisor Review complete!")

    return saved


def respond_to_action_ticket(
    session,
    action_id: str,
    status: str,
    reason_tag: str = "",
    note: str = "",
) -> dict:
    """Record user's response (`executed`, `will_execute`, `skipped`) into Living Memory."""
    if status not in ("executed", "will_execute", "skipped", "pending"):
        raise ValueError("Invalid action status")
    rev = latest(session, "advisor_review", "portfolio")
    matching_action = None
    if rev:
        matching_action = next(
            (a for a in rev["data"].get("actions", []) if a.get("id") == action_id),
            None,
        )
    payload = {
        "action_id": action_id,
        "review_id": rev["id"] if rev else None,
        "symbol": (matching_action or {}).get("symbol"),
        "action_type": (matching_action or {}).get("action_type"),
        "headline": (matching_action or {}).get("headline"),
        "price_at_decision": (matching_action or {}).get("price") or (matching_action or {}).get("sell_price"),
        "status": status,
        "reason_tag": reason_tag.strip(),
        "note": note.strip(),
        "updated_at": stamp(),
    }
    return append(
        session,
        "advisor_action_response",
        action_id,
        payload,
        source="User Action Decision",
    )


def enrich_holdings_with_intelligence(
    session,
    portfolio_state: dict,
    profiles_by_sym: dict[str, dict],
    latest_review: dict | None,
) -> list[dict]:
    """Combine live FIFO holdings with Living Thesis health, Reverse-DCF, and exact LTCG countdowns."""
    capital = float(portfolio_state.get("capital") or 0.0)
    today = datetime.now(timezone.utc)
    cfg = get_advisor_settings(session)
    mult = 1.0 + cfg.cess_rate

    verdict_map = {}
    if latest_review:
        for hv in latest_review["data"].get("holding_verdicts", []):
            verdict_map[hv["symbol"]] = hv

    out = []
    for h in portfolio_state.get("holdings", []):
        sym = h["symbol"]
        prof = profiles_by_sym.get(sym, {})
        stored_thesis = latest(session, "living_thesis", sym)
        thesis = stored_thesis["data"] if stored_thesis else prof.get("living_thesis") or {}
        price = float(h.get("current_price") or prof.get("price") or h["average_price"])
        mkt_val = float(h.get("market_value") or (price * h["quantity"]))
        pnl_inr = mkt_val - float(h["cost_basis"])
        pnl_pct = (mkt_val / float(h["cost_basis"]) - 1.0) if h["cost_basis"] > 0 else 0.0
        weight = (mkt_val / capital) if capital > 0 else 0.0

        # Compute lot-level LTCG status & nearest countdown
        lt_qty = 0.0
        st_qty = 0.0
        nearest_days: int | None = None
        potential_tax_savings = 0.0
        lots_detail = []
        for lot in h.get("lots", []):
            q = float(lot["quantity"])
            acq = parse_utc(lot["date"])
            anniv = anniversary(acq)
            is_lt = today > anniv
            days_held = max(0, (today - acq).days)
            days_to_lt = 0 if is_lt else max(1, (anniv - today).days)
            lot_gain = (price - float(lot["price"])) * q
            if is_lt:
                lt_qty += q
            else:
                st_qty += q
                if nearest_days is None or days_to_lt < nearest_days:
                    nearest_days = days_to_lt
                if lot_gain > 0:
                    potential_tax_savings += lot_gain * (cfg.stcg_rate - cfg.ltcg_rate) * mult
            lots_detail.append(
                {
                    **lot,
                    "days_held": days_held,
                    "term": "LTCG" if is_lt else "STCG",
                    "days_to_ltcg": days_to_lt,
                    "unrealized_gain": round(lot_gain, 2),
                }
            )

        tot_q = lt_qty + st_qty
        thesis_cagr = thesis.get("base_3y_cagr", prof.get("base_3y_cagr", 0.14))
        holding_outlook = build_outlook(
            prof.get("vol_stats"),
            thesis_cagr,
            prof.get("instrument_type") == "etf",
            position_value=mkt_val,
        )
        lt_share = (lt_qty / tot_q) if tot_q > 0 else 0.0
        if lt_share >= 0.999:
            ltcg_badge = "100% LTCG"
        elif nearest_days is not None and nearest_days <= cfg.ltcg_cliff_guard_days:
            ltcg_badge = f"LTCG in {nearest_days}d"
        else:
            ltcg_badge = f"{lt_share*100:.0f}% LTCG" if lt_qty > 0 else f"STCG ({nearest_days or '—'}d left)"

        out.append(
            {
                "symbol": sym,
                "trading_symbol": sym.split(":")[-1],
                "company_name": prof.get("company_name") or sym.split(":")[-1],
                "sector": prof.get("sector", "Equity"),
                "instrument_type": prof.get("instrument_type", "equity"),
                "quantity": h["quantity"],
                "average_price": round(h["average_price"], 2),
                "current_price": round(price, 2),
                "cost_basis": round(h["cost_basis"], 2),
                "market_value": round(mkt_val, 2),
                "unrealized_pnl": round(pnl_inr, 2),
                "unrealized_pnl_pct": round(pnl_pct, 4),
                "weight": round(weight, 4),
                "thesis_status": thesis.get("thesis_status", "strong" if prof.get("quant_score", 65) >= 68 else "watch"),
                "conviction": thesis.get("conviction", round(min(9.0, max(5.0, prof.get("quant_score", 65) / 11.0)), 1)),
                "expected_3y_cagr": thesis_cagr,
                "outlook": holding_outlook,
                "one_line_verdict": thesis.get("one_line_verdict") or "; ".join(prof.get("reasons", [])[:1]) or "Tracked holding",
                "reverse_dcf": prof.get("reverse_dcf"),
                "forensic": prof.get("forensic"),
                "primary_lens": prof.get("primary_lens", "Held Position"),
                "action_verdict": (verdict_map.get(sym) or {}).get("verdict", "HOLD"),
                "action_reason": (verdict_map.get(sym) or {}).get("reason", "Hold long-term"),
                "ltcg": {
                    "badge": ltcg_badge,
                    "ltcg_share": round(lt_share, 4),
                    "nearest_days_to_ltcg": nearest_days,
                    "tax_savings_if_wait_inr": round(potential_tax_savings, 2),
                },
                "lots": lots_detail,
            }
        )

    out.sort(key=lambda x: x["market_value"], reverse=True)
    return out


def build_overview_payload(session) -> dict:
    """Single fast, cohesive payload powering all 4 workspaces of the v2 UI."""
    from ..service import performance as calc_performance

    cfg = get_advisor_settings(session)
    creds = credentials_health()
    if len(records(session, "instrument")) < 10:
        seed_default_universe(session, extra_symbols=cfg.watchlist)
    state = portfolio(session)
    scanned = scan_universe(session)
    profiles_by_sym = {p["symbol"]: p for p in scanned}

    all_reviews = records(session, "advisor_review", "portfolio")[::-1]
    latest_rev = all_reviews[0] if all_reviews else None
    sched = schedule_status(cfg, latest_rev["event_time"] if latest_rev else None)

    # Attach latest response status onto each action ticket in the active review
    responses_by_action = {}
    for r in records(session, "advisor_action_response"):
        responses_by_action[r["key"]] = r["data"]

    tax_sum = annual_summary(session)
    active_review_data = None
    effective_rev = latest_rev
    if latest_rev:
        rev_data = latest_rev["data"]
        saved_hkey = rev_data.get("horizon_key", "3Y")
        responses_by_key = {
            (r.get("action_type"), r.get("symbol")): r
            for r in responses_by_action.values()
            if r.get("symbol")
        }
        if saved_hkey != cfg.investment_horizon:
            dossiers_map: dict[str, dict] = {}
            for p in scanned:
                psym = p["symbol"]
                lt_rec = latest(session, "living_thesis", psym)
                dossiers_map[psym] = (
                    lt_rec["data"]
                    if lt_rec
                    else p.get("living_thesis")
                    or {
                        "symbol": psym,
                        "thesis_status": "strong" if p["quant_score"] >= 70 else "watch",
                        "conviction": round(min(9.0, max(4.0, p["quant_score"] / 11.0)), 1),
                        "base_3y_cagr": p["base_3y_cagr"],
                        "bear_3y_cagr": p["bear_3y_cagr"],
                        "bull_3y_cagr": p["bull_3y_cagr"],
                        "permanent_loss_risk": p["forensic"]["ruin_risk"],
                        "one_line_verdict": "; ".join(p.get("reasons", [])[:2]),
                    }
                )
            recomputed = build_portfolio_action_plan(
                portfolio_state=state,
                profiles_by_sym=profiles_by_sym,
                dossiers=dossiers_map,
                challengers=scanned,
                tax_summary=tax_sum,
                cfg=cfg,
            )
            enriched_actions = []
            for act in recomputed.get("actions", []):
                resp = responses_by_action.get(act["id"]) or responses_by_key.get(
                    (act.get("action_type"), act.get("symbol"))
                )
                enriched_actions.append(
                    {
                        **act,
                        "user_response": resp or {"status": "pending"},
                    }
                )
            active_review_data = {
                "id": latest_rev["id"],
                "event_time": latest_rev["event_time"],
                **rev_data,
                "horizon_key": recomputed["horizon_key"],
                "horizon_label": recomputed["horizon_label"],
                "horizon_title": recomputed["horizon_title"],
                "verdict_code": recomputed["verdict_code"],
                "actions": enriched_actions,
                "holding_verdicts": recomputed["holding_verdicts"],
                "churn_and_tax_saved_inr": recomputed["churn_and_tax_saved_inr"],
                "projected_position_count": recomputed["projected_position_count"],
            }
            effective_rev = {"data": active_review_data}
        else:
            enriched_actions = []
            for act in rev_data.get("actions", []):
                resp = responses_by_action.get(act["id"])
                enriched_actions.append(
                    {
                        **act,
                        "user_response": resp or {"status": "pending"},
                    }
                )
            active_review_data = {
                "id": latest_rev["id"],
                "event_time": latest_rev["event_time"],
                "horizon_key": rev_data.get("horizon_key", "3Y"),
                "horizon_label": rev_data.get("horizon_label", "3 years"),
                "horizon_title": rev_data.get("horizon_title", "3-Year"),
                **rev_data,
                "actions": enriched_actions,
            }

    holdings_rich = enrich_holdings_with_intelligence(
        session, state, profiles_by_sym, effective_rev
    )
    perf = calc_performance(session)
    sync_rec = latest(session, "broker_sync", "groww")
    spent_usd = monthly_ai_spend_usd(session)

    # Hindsight outcome tracking on past user action decisions
    hindsight_items = []
    for aid, resp in list(responses_by_action.items())[-20:]:
        sym = resp.get("symbol")
        p0 = resp.get("price_at_decision")
        cur_p = (profiles_by_sym.get(sym or "") or {}).get("price")
        ret_since = ((cur_p / p0) - 1.0) if (p0 and cur_p and p0 > 0) else None
        hindsight_items.append(
            {
                **resp,
                "current_price": cur_p,
                "return_since_decision": round(ret_since, 4) if ret_since is not None else None,
            }
        )

    # Watchdog alerts (material moves, LTCG cliffs, forensic warnings)
    watchdog_alerts = _build_watchdog_alerts(holdings_rich, tax_sum, sched, creds)

    return {
        "portfolio": {
            "initialized": state["initialized"],
            "capital": state["capital"],
            "cash": state["cash"],
            "invested_value": round(sum(h["market_value"] for h in holdings_rich), 2),
            "cost_basis": round(sum(h["cost_basis"] for h in holdings_rich), 2),
            "net_contributions": state["net_contributions"],
            "investment_pnl": state["investment_pnl"],
            "realized_pnl": state["realized_pnl"],
            "dividends": state["dividends"],
            "fees": state["fees"],
            "holdings_count": len(holdings_rich),
            "holdings": holdings_rich,
        },
        "active_review": active_review_data,
        "review_history": [
            {
                "id": r["id"],
                "event_time": r["event_time"],
                "trigger": r["data"].get("trigger", "manual"),
                "verdict_code": r["data"].get("verdict_code"),
                "headline": (r["data"].get("cio") or {}).get("headline"),
                "executive_letter": (r["data"].get("cio") or {}).get("executive_letter"),
                "actions_count": len(r["data"].get("actions", [])),
                "churn_and_tax_saved_inr": r["data"].get("churn_and_tax_saved_inr", 0),
                "cost_inr": (r["data"].get("ai_telemetry") or {}).get("review_cost_inr", 0),
            }
            for r in all_reviews[:25]
        ],
        "hindsight": hindsight_items[::-1],
        "radar": [
            {
                "symbol": c["symbol"],
                "trading_symbol": c["trading_symbol"],
                "company_name": c["company_name"],
                "instrument_type": c["instrument_type"],
                "base_3y_cagr": c["base_3y_cagr"],
            }
            for c in scanned
        ],
        "tax_summary": tax_sum,
        "performance": perf,
        "schedule": sched,
        "settings": cfg.model_dump(),
        "gemini_models": GEMINI_MODEL_CATALOG,
        "thinking_levels": THINKING_LEVELS,
        "credentials": creds,
        "last_sync": {
            "synced_at": sync_rec["event_time"] if sync_rec else None,
            "bootstrapped": sync_rec["data"].get("bootstrapped") if sync_rec else False,
            "verified_actions": sync_rec["data"].get("verified_actions", []) if sync_rec else [],
            "inactive_demat_holdings": sync_rec["data"].get("inactive_demat_holdings", []) if sync_rec else [],
        },
        "ai_budget": {
            "monthly_spent_usd": spent_usd,
            "monthly_spent_inr": round(spent_usd * cfg.usd_to_inr, 2),
            "monthly_limit_usd": cfg.monthly_ai_budget_usd,
            "monthly_limit_inr": round(cfg.monthly_ai_budget_usd * cfg.usd_to_inr, 2),
        },
        "watchdog_alerts": watchdog_alerts,
    }


def _build_watchdog_alerts(
    holdings_rich: list[dict],
    tax_sum: dict,
    sched: dict,
    creds: dict,
) -> list[dict]:
    alerts = []
    if sched.get("is_due") and holdings_rich:
        alerts.append(
            {
                "severity": "action",
                "category": "schedule",
                "title": sched["label"],
                "detail": "Run a 1-click Sync & Review to refresh theses and check opportunities.",
            }
        )
    for h in holdings_rich:
        if h["thesis_status"] == "broken":
            alerts.append(
                {
                    "severity": "critical",
                    "category": "thesis",
                    "title": f"{h['trading_symbol']}: Thesis weakened / forensic alert",
                    "detail": h["one_line_verdict"],
                }
            )
        if (
            h["ltcg"]["nearest_days_to_ltcg"] is not None
            and h["ltcg"]["nearest_days_to_ltcg"] <= 30
            and h["ltcg"]["tax_savings_if_wait_inr"] >= 1000
        ):
            alerts.append(
                {
                    "severity": "positive",
                    "category": "tax",
                    "title": f"{h['trading_symbol']} turns LTCG in {h['ltcg']['nearest_days_to_ltcg']} days",
                    "detail": f"Holding until LTCG saves ~₹{h['ltcg']['tax_savings_if_wait_inr']:,.0f} vs selling today.",
                }
            )
    return alerts[:8]
