"""Maximum Delta v2 Personal Investment Advisor API Router (`/api/v2/...`).

Powers the 4 Progressive-Disclosure Workspaces:
1. Action Desk (Sync -> Review -> Decide & Execute Manually -> Re-Sync & Verify)
2. Market Radar (Unrestricted Stocks & ETFs + Head-to-Head 3Y After-Tax Switch Simulator)
3. Advisor & History (Grounded Gemini Chat + Review Timeline & Hindsight Scorecard)
4. Wealth & Tax (Performance vs Benchmarks, LTCG Cliff Calendar, CA Export, Tradebook Import)
"""

from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from maximum_delta.advisor.audit_trail import (
    build_agent_calls_payload,
    build_audit_trail_payload,
    build_stock_decision_trail,
)
from maximum_delta.advisor.chat_agent import ask_personal_advisor
from maximum_delta.advisor.committee import analyze_stock_committee
from maximum_delta.advisor.groww_sync import sync_groww_portfolio
from maximum_delta.advisor.market_data import refresh_universe_data
from maximum_delta.advisor.finder_memo import make_memo_fn
from maximum_delta.advisor.market_finder import (
    build_swap_report,
    ensure_all_horizon_picks,
    latest_run,
    reverify_market_scan_ai,
    run_market_scan,
)
from maximum_delta.advisor.outlook import build_outlook
from maximum_delta.advisor.quant_brain import scan_universe
from maximum_delta.advisor.review_engine import (
    build_overview_payload,
    enrich_holdings_with_intelligence,
    respond_to_action_ticket,
    run_full_advisor_review,
)
from maximum_delta.advisor.scheduler import notify_review_ready
from maximum_delta.advisor.settings_store import (
    GEMINI_MODEL_CATALOG,
    HORIZON_SPECS,
    THINKING_LEVELS,
    credentials_health,
    get_advisor_settings,
    update_advisor_settings,
)
from maximum_delta.advisor.switch_engine import compare_hold_vs_switch
from maximum_delta.advisor.universe_seed import (
    canonical_key,
    ensure_instrument,
    seed_default_universe,
)
from maximum_delta.corporate_actions import adjusted_history
from maximum_delta.db import Session, latest, records
from maximum_delta.jobs import enqueue
from maximum_delta.portfolio import portfolio
from maximum_delta.tax import annual_summary

router = APIRouter(prefix="/api/v2", tags=["advisor-v2"])


def _session():
    with Session() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


class V2Model(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)


class SyncBody(V2Model):
    auto_reconcile: bool = True
    refresh_prices: bool = True


class ReviewBody(V2Model):
    refresh_market: bool = True
    auto_sync_groww: bool = False
    trigger: str = "manual"
    model: str | None = None
    thinking_level: Literal["off", "low", "medium", "high"] | None = None


class DeepDiveBody(V2Model):
    model: str | None = None
    thinking_level: Literal["off", "low", "medium", "high"] | None = None


class ActionResponseBody(V2Model):
    status: Literal["executed", "will_execute", "skipped", "pending"]
    reason_tag: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=2000)


class CompareBody(V2Model):
    incumbent_symbol: str = Field(default="CASH", min_length=1, max_length=120)
    challenger_symbol: str = Field(min_length=1, max_length=120)
    cash_amount: float | None = Field(default=None, gt=0)
    sell_fraction: float = Field(default=1.0, gt=0.0, le=1.0)
    horizon: Literal["3M", "6M", "1Y", "3Y"] | None = None


class WatchlistBody(V2Model):
    symbol: str = Field(min_length=1, max_length=80)
    action: Literal["add", "remove"] = "add"


class ChatBody(V2Model):
    question: str = Field(min_length=1, max_length=4000)
    model: str | None = None
    thinking_level: Literal["off", "low", "medium", "high"] | None = None


class MarketScanBody(V2Model):
    horizon: Literal["3M", "6M", "1Y", "3Y"] | None = None
    model: str | None = None
    thinking_level: Literal["off", "low", "medium", "high"] | None = None
    mode: Literal["full", "ai_only"] = "full"


class SettingsPatchBody(V2Model):
    schedule_cadence: str | None = None
    schedule_day_of_week: str | None = None
    schedule_hour_ist: int | None = None
    auto_run_due_on_open: bool | None = None
    auto_sync_before_review: bool | None = None
    desktop_notifications: bool | None = None
    telegram_notifications: bool | None = None
    preferred_focus_stocks: int | None = None
    soft_single_stock_warn_weight: float | None = None
    max_initial_buy_weight: float | None = None
    long_term_hurdle_cagr: float | None = None
    min_deploy_expected_cagr: float | None = None
    investment_horizon: Literal["3M", "6M", "1Y", "3Y"] | None = None
    compounding_horizon_years: float | None = None
    ltcg_cliff_guard_days: int | None = None
    allow_etfs_and_cash: bool | None = None
    stcg_rate: float | None = None
    ltcg_rate: float | None = None
    cess_rate: float | None = None
    ltcg_exemption_inr: float | None = None
    ai_enabled: bool | None = None
    gemini_fast_model: str | None = None
    gemini_deep_model: str | None = None
    gemini_thinking_level: Literal["off", "low", "medium", "high"] | None = None
    materiality_cache_days: int | None = None
    materiality_price_move_pct: float | None = None
    monthly_ai_budget_usd: float | None = None
    watchlist: list[str] | None = None
    # Optional secret updates stored safely in keyring / 0600 .env
    gemini_api_key: str | None = None
    groww_api_key: str | None = None
    groww_api_secret: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None


@router.get("/overview")
def get_overview(session=Depends(_session, scope="function")):
    return build_overview_payload(session)


@router.post("/sync")
def run_sync_now(body: SyncBody, session=Depends(_session, scope="function")):
    try:
        return sync_groww_portfolio(
            session,
            auto_reconcile=body.auto_reconcile,
            refresh_prices=body.refresh_prices,
        )
    except Exception as exc:
        raise HTTPException(
            502,
            f"Groww sync could not complete ({type(exc).__name__}: {exc}). Check your Groww API credentials or daily token in Settings.",
        ) from exc


@router.post("/jobs/sync")
def launch_sync_job(body: SyncBody):
    def _work(report):
        with Session() as s:
            res = sync_groww_portfolio(
                s,
                auto_reconcile=body.auto_reconcile,
                refresh_prices=body.refresh_prices,
                progress_cb=lambda pct, msg: report(pct, msg),
            )
            s.commit()
        return res

    return enqueue("v2_sync", "groww", _work)


@router.post("/review")
def run_review_now(body: ReviewBody, session=Depends(_session, scope="function")):
    cfg = get_advisor_settings(session)
    rev = run_full_advisor_review(
        session,
        refresh_market=body.refresh_market,
        auto_sync_groww=body.auto_sync_groww,
        trigger=body.trigger,
        model_override=body.model,
        thinking_level_override=body.thinking_level,
    )
    if body.trigger == "scheduled":
        notify_review_ready(cfg, rev)
    return rev


@router.post("/jobs/review")
def launch_review_job(body: ReviewBody):
    def _work(report):
        with Session() as s:
            cfg = get_advisor_settings(s)
            rev = run_full_advisor_review(
                s,
                refresh_market=body.refresh_market,
                auto_sync_groww=body.auto_sync_groww,
                trigger=body.trigger,
                model_override=body.model,
                thinking_level_override=body.thinking_level,
                progress_cb=lambda pct, msg: report(pct, msg),
            )
            s.commit()
            if body.trigger == "scheduled":
                notify_review_ready(cfg, rev)
        return {
            "review_id": rev["id"],
            "verdict_code": rev["data"]["verdict_code"],
            "actions_count": len(rev["data"]["actions"]),
            "cost_inr": rev["data"]["ai_telemetry"]["review_cost_inr"],
        }

    return enqueue("v2_review", "portfolio", _work)


@router.post("/actions/{action_id}/respond")
def respond_action(
    action_id: str,
    body: ActionResponseBody,
    session=Depends(_session, scope="function"),
):
    return respond_to_action_ticket(
        session,
        action_id=action_id,
        status=body.status,
        reason_tag=body.reason_tag,
        note=body.note,
    )


@router.get("/stocks/{symbol:path}")
def get_stock_dossier(symbol: str, session=Depends(_session, scope="function")):
    canon = canonical_key(symbol)
    ensure_instrument(session, canon)
    session.commit()
    scanned = scan_universe(session)
    by_sym = {p["symbol"]: p for p in scanned}
    prof = by_sym.get(canon)
    if not prof:
        # Fetch live data on first visit if no local bars exist yet
        refresh_universe_data(session, [canon], fetch_fundamentals=True, news_symbols={canon})
        session.commit()
        scanned = scan_universe(session)
        by_sym = {p["symbol"]: p for p in scanned}
        prof = by_sym.get(canon)

    state = portfolio(session)
    latest_rev = latest(session, "advisor_review", "portfolio")
    holdings_rich = enrich_holdings_with_intelligence(session, state, by_sym, latest_rev)
    holding_entry = next((h for h in holdings_rich if h["symbol"] == canon), None)

    bars = adjusted_history(session, canon)
    thesis_rec = latest(session, "living_thesis", canon)
    thesis_records_all = records(session, "living_thesis", canon)
    thesis_history = [r["data"] for r in thesis_records_all][-5:]
    ev_rows = records(session, "evidence", canon)[-12:]
    fund_rows = records(session, "fundamental", canon)[-6:]
    all_usage = records(session, "model_usage")
    usage_rows = [
        r["data"]
        for r in all_usage
        if r["data"].get("candidate") == canon
    ][-6:]
    finder_run = latest_run(session)
    finder_runs_all = records(session, "market_finder_run", "latest")

    thesis_data = thesis_rec["data"] if thesis_rec else (prof or {}).get("living_thesis")
    outlook = None
    if prof:
        position_value = (holding_entry or {}).get("market_value")
        outlook = build_outlook(
            prof.get("vol_stats"),
            (thesis_data or {}).get("base_3y_cagr", prof["base_3y_cagr"]),
            prof.get("instrument_type") == "etf",
            position_value=position_value,
        )

    cfg = get_advisor_settings(session)
    swap_rows = None
    if finder_run and (holdings_rich or state.get("cash", 0) > 0):
        capital_val = float(state.get("capital") or state.get("cash") or 0.0)
        sw_all = build_swap_report(
            holdings=holdings_rich,
            cash=float(state.get("cash") or 0.0),
            capital=capital_val,
            run=finder_run,
            tax_summary=annual_summary(session),
            cfg=cfg,
        )
        swap_rows = (sw_all.get(cfg.investment_horizon) or {}).get("rows") or []

    decision_trail = build_stock_decision_trail(
        symbol=canon,
        profile=prof,
        holding=holding_entry,
        living_thesis=thesis_data,
        latest_finder=finder_run,
        latest_review=latest_rev,
        usage_rows=all_usage,
        thesis_records=thesis_records_all,
        finder_runs=finder_runs_all,
        swap_rows=swap_rows,
        active_horizon=cfg.investment_horizon,
    )

    return {
        "symbol": canon,
        "profile": prof,
        "holding": holding_entry,
        "outlook": outlook,
        "living_thesis": thesis_data,
        "thesis_history": thesis_history,
        "prices": [
            {"date": b["event_time"][:10], "close": b["data"]["close"], "volume": b["data"]["volume"]}
            for b in bars[-504:]
        ],
        "fundamentals": [r["data"] for r in fund_rows],
        "evidence": [
            {
                "id": e["id"],
                "date": e["event_time"][:10],
                "claim": e["data"].get("claim"),
                "excerpt": e["data"].get("excerpt"),
                "source": e["source"],
            }
            for e in ev_rows[::-1]
        ],
        "ai_runs": usage_rows[::-1],
        "decision_trail": decision_trail,
    }


@router.post("/stocks/{symbol:path}/deep-dive")
def run_stock_deep_dive(
    symbol: str,
    body: DeepDiveBody | None = None,
    session=Depends(_session, scope="function"),
):
    canon = canonical_key(symbol)
    ensure_instrument(session, canon)
    session.commit()
    refresh_universe_data(session, [canon], fetch_fundamentals=True, news_symbols={canon})
    session.commit()
    scanned = scan_universe(session)
    prof = next((p for p in scanned if p["symbol"] == canon), None)
    if not prof:
        raise HTTPException(404, f"No market price history found for {canon}")
    cfg = get_advisor_settings(session)
    state = portfolio(session)
    h_map = {h["symbol"]: h for h in state["holdings"]}
    is_held = canon in h_map
    dossier, meta = analyze_stock_committee(
        session,
        prof,
        cfg,
        is_held=is_held,
        holding_context=h_map.get(canon),
        force=True,
        model_override=body.model if body else None,
        thinking_level_override=body.thinking_level if body else None,
    )
    return {"symbol": canon, "living_thesis": dossier, "telemetry": meta}


@router.post("/compare")
def compare_candidates(body: CompareBody, session=Depends(_session, scope="function")):
    cfg = get_advisor_settings(session)
    chal_canon = canonical_key(body.challenger_symbol)
    ensure_instrument(session, chal_canon)
    scanned = scan_universe(session)
    by_sym = {p["symbol"]: p for p in scanned}
    if chal_canon not in by_sym:
        refresh_universe_data(session, [chal_canon], fetch_fundamentals=True)
        scanned = scan_universe(session)
        by_sym = {p["symbol"]: p for p in scanned}
    if chal_canon not in by_sym:
        raise HTTPException(404, f"Market data unavailable for {chal_canon}")

    chal_prof = by_sym[chal_canon]
    chal_lt = latest(session, "living_thesis", chal_canon)
    chal_dos = chal_lt["data"] if chal_lt else chal_prof

    state = portfolio(session)
    tax_sum = annual_summary(session)
    eff_cfg = (
        cfg.model_copy(
            update={
                "investment_horizon": body.horizon,
                "compounding_horizon_years": HORIZON_SPECS[body.horizon]["years"],
            }
        )
        if body.horizon
        else cfg
    )

    if body.incumbent_symbol.upper() == "CASH":
        amt = body.cash_amount or max(state["cash"], 50000.0)
        return compare_hold_vs_switch(
            holding=None,
            cash_amount=amt,
            incumbent_profile=None,
            incumbent_dossier=None,
            challenger_profile=chal_prof,
            challenger_dossier=chal_dos,
            tax_summary=tax_sum,
            cfg=eff_cfg,
        )

    inc_canon = canonical_key(body.incumbent_symbol)
    holding = next((h for h in state["holdings"] if h["symbol"] == inc_canon), None)
    if not holding:
        raise HTTPException(404, f"{inc_canon} is not currently in your portfolio holdings")
    inc_prof = by_sym.get(inc_canon)
    inc_lt = latest(session, "living_thesis", inc_canon)
    inc_dos = inc_lt["data"] if inc_lt else (inc_prof or {})
    return compare_hold_vs_switch(
        holding=holding,
        incumbent_profile=inc_prof,
        incumbent_dossier=inc_dos,
        challenger_profile=chal_prof,
        challenger_dossier=chal_dos,
        tax_summary=tax_sum,
        cfg=eff_cfg,
        sell_fraction=body.sell_fraction,
    )


@router.post("/watchlist")
def modify_watchlist(body: WatchlistBody, session=Depends(_session, scope="function")):
    cfg = get_advisor_settings(session)
    canon = canonical_key(body.symbol)
    wl = set(cfg.watchlist)
    if body.action == "add":
        ensure_instrument(session, canon, source="User Watchlist")
        wl.add(canon)
        updated = update_advisor_settings(session, {"watchlist": sorted(wl)})
        refresh_universe_data(session, [canon], fetch_fundamentals=True, news_symbols={canon})
    else:
        wl.discard(canon)
        updated = update_advisor_settings(session, {"watchlist": sorted(wl)})
    return {"symbol": canon, "watchlist": updated.watchlist}


@router.post("/universe/refresh")
def refresh_market_radar(session=Depends(_session, scope="function")):
    cfg = get_advisor_settings(session)
    keys = seed_default_universe(session, extra_symbols=cfg.watchlist)
    state = portfolio(session)
    held = [h["symbol"] for h in state["holdings"]]
    targets = sorted(set(held) | set(cfg.watchlist) | set(keys[:36]))
    return refresh_universe_data(
        session,
        targets,
        fetch_fundamentals=True,
        news_symbols=set(held) | set(cfg.watchlist),
    )


@router.post("/chat")
def chat_with_advisor(body: ChatBody, session=Depends(_session, scope="function")):
    try:
        return ask_personal_advisor(
            session,
            body.question,
            model_override=body.model,
            thinking_level_override=body.thinking_level,
        )
    except Exception as exc:
        session.rollback()
        raise HTTPException(
            503,
            f"The advisor could not answer right now ({type(exc).__name__}). Try again in a moment.",
        ) from exc


@router.get("/chat/history")
def get_chat_history(limit: int = 25, session=Depends(_session, scope="function")):
    turns = records(session, "advisor_chat", "turn")[-min(100, max(1, limit)) :]
    return {"turns": [t["data"] for t in turns]}


@router.get("/audit-trail")
def get_audit_trail(session=Depends(_session, scope="function")):
    return build_audit_trail_payload(session)


@router.get("/audit-trail/agents/{agent_id}/calls")
def get_agent_calls(agent_id: str, limit: int = 30, session=Depends(_session, scope="function")):
    payload = build_agent_calls_payload(session, agent_id, limit=limit)
    if payload is None:
        raise HTTPException(404, f"Unknown agent id: {agent_id}")
    return payload


@router.get("/models")
def list_gemini_models():
    return {
        "models": GEMINI_MODEL_CATALOG,
        "thinking_levels": THINKING_LEVELS,
    }


@router.get("/settings")
def read_settings(session=Depends(_session, scope="function")):
    cfg = get_advisor_settings(session)
    return {
        "settings": cfg.model_dump(),
        "credentials": credentials_health(),
    }


@router.put("/settings")
def save_settings(body: SettingsPatchBody, session=Depends(_session, scope="function")):
    updated = update_advisor_settings(session, body.model_dump(exclude_unset=True))
    return {
        "settings": updated.model_dump(),
        "credentials": credentials_health(),
    }


@router.post("/jobs/market-scan")
def launch_market_scan(body: MarketScanBody | None = None):
    req_horizon = body.horizon if body else None
    req_model = body.model if body else None
    req_thinking = body.thinking_level if body else None
    req_mode = body.mode if body else "full"

    def _work(report):
        with Session() as s:
            cfg = get_advisor_settings(s)
            state = portfolio(s)
            held = [h["symbol"] for h in state["holdings"]]
            scanned = scan_universe(s)
            by_sym = {p["symbol"]: p for p in scanned}
            latest_rev = latest(s, "advisor_review", "portfolio")
            rich_holdings = enrich_holdings_with_intelligence(s, state, by_sym, latest_rev)
            holdings_summary = [
                {
                    "symbol": h["symbol"],
                    "market_value_inr": round(h["market_value"], 0),
                    "thesis_status": h["thesis_status"],
                    "unrealized_pnl_pct": round(h["unrealized_pnl_pct"] * 100, 1),
                    "ltcg_status": h["ltcg"]["badge"],
                }
                for h in rich_holdings
            ]
            focus_h = req_horizon or cfg.investment_horizon
            s.rollback()
            if req_mode == "ai_only":
                res = reverify_market_scan_ai(
                    s,
                    cfg,
                    focus_horizon=focus_h,
                    model_override=req_model,
                    thinking_level_override=req_thinking,
                    holdings_summary=holdings_summary,
                    progress_cb=report,
                )
            else:
                res = run_market_scan(
                    s,
                    cfg,
                    held,
                    focus_horizon=focus_h,
                    progress_cb=report,
                    memo_fn=make_memo_fn(
                        cfg,
                        focus_horizon=focus_h,
                        model_override=req_model,
                        thinking_level_override=req_thinking,
                        holdings_summary=holdings_summary,
                    ),
                )
        memo_out = res.get("memo") or {}
        return {
            "run_id": res["run_id"],
            "scanned": res["scanned_ok"],
            "finalists": res["finalists"],
            "focus_horizon": res.get("focus_horizon", focus_h),
            "model_used": memo_out.get("model_used"),
            "requested_model": memo_out.get("requested_model"),
            "thinking_level": memo_out.get("thinking_level"),
            "fallback_used": memo_out.get("fallback_used", False),
            "fallback_reason": memo_out.get("fallback_reason"),
            "cost_inr": res["ai_cost_inr"],
        }

    return enqueue("v2_market_scan", "nifty500", _work)


@router.get("/market-finder")
def get_market_finder(session=Depends(_session, scope="function")):
    run = latest_run(session)
    if not run:
        return {"run": None, "swaps": None}
    run = ensure_all_horizon_picks(run)
    cfg = get_advisor_settings(session)
    state = portfolio(session)
    scanned = scan_universe(session)
    by_sym = {p["symbol"]: p for p in scanned}
    latest_rev = latest(session, "advisor_review", "portfolio")
    holdings = enrich_holdings_with_intelligence(session, state, by_sym, latest_rev)
    swaps = build_swap_report(
        holdings=holdings,
        cash=float(state["cash"] or 0.0),
        capital=float(state["capital"] or state["cash"] or 0.0),
        run=run,
        tax_summary=annual_summary(session),
        cfg=cfg,
    )
    return {"run": run, "swaps": swaps, "active_horizon": cfg.investment_horizon}
