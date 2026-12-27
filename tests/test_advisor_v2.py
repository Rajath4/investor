"""Comprehensive end-to-end tests for Maximum Delta v2 Personal AI Investment Advisor."""

from datetime import datetime, timedelta, timezone
import json
from fastapi.testclient import TestClient
import httpx

from apps.api.main import app
from maximum_delta.advisor.committee import analyze_stock_committee
from maximum_delta.advisor.groww_sync import sync_groww_portfolio
from maximum_delta.advisor.quant_brain import (
    evaluate_reverse_dcf,
    implied_growth_reverse_dcf,
    scan_universe,
)
from maximum_delta.advisor.review_engine import (
    build_overview_payload,
    respond_to_action_ticket,
    run_full_advisor_review,
)
from maximum_delta.advisor.settings_store import (
    AdvisorSettings,
    get_advisor_settings,
    schedule_status,
    update_advisor_settings,
)
from maximum_delta.advisor.switch_engine import compare_hold_vs_switch
from maximum_delta.advisor.universe_seed import ensure_instrument
from maximum_delta.db import append, stamp
from maximum_delta.portfolio import add_transaction, portfolio
from maximum_delta.tax import annual_summary


class FakeGrowwBroker:
    def __init__(self, holdings, cash=50000.0, orders=None):
        self._holdings = holdings
        self._cash = cash
        self._orders = orders or []

    def get_holdings(self):
        return self._holdings

    def get_available_cash(self):
        return self._cash

    def get_orders(self, max_pages=4, max_seconds=10.0):
        return self._orders

    def get_positions(self):
        return []

    def get_quote(self, symbol, exchange="NSE"):
        for h in self._holdings:
            if h.get("trading_symbol") == symbol:
                return {"last_price": h.get("ltp", h["average_price"])}
        return {"last_price": 100.0}


def _seed_bars(session, symbol: str, start_price: float, daily_ret: float, days: int = 120):
    now_dt = datetime.now(timezone.utc)
    p = start_price
    for i in range(days):
        dt = (now_dt - timedelta(days=days - i)).replace(hour=10, minute=30, second=0, microsecond=0)
        ts = dt.isoformat()
        p = round(p * (1.0 + daily_ret), 4)
        append(
            session,
            "price",
            symbol,
            {"open": p, "high": p * 1.01, "low": p * 0.99, "close": p, "volume": 500000},
            source="Test Fixture",
            event_time=ts,
            published_time=ts,
            effective_time=ts,
        )
    return p


def test_reverse_dcf_and_forensic_scanner(session):
    g_low = implied_growth_reverse_dcf(15.0)
    g_high = implied_growth_reverse_dcf(55.0)
    assert g_low is not None and g_high is not None
    assert g_high > g_low

    mispriced = evaluate_reverse_dcf(pe=20.0, observed_growth=0.28)
    assert mispriced["label"] == "Mispriced Compounder"
    assert mispriced["growth_edge"] > 0.05

    frothy = evaluate_reverse_dcf(pe=92.0, observed_growth=0.14)
    assert frothy["label"] == "Priced for Perfection"

    sym = ensure_instrument(session, "NSE:WEAKCO", company_name="Weak Co", sector="Industrials")
    _seed_bars(session, sym, 200.0, -0.005, days=90)
    ts = stamp()
    append(
        session,
        "fundamental",
        sym,
        {
            "period_end": "2026-09-30",
            "frequency": "quarterly",
            "cash_conversion": 0.25,
            "debt_equity": 2.4,
            "eps_growth": -0.25,
            "pe": 45.0,
        },
        source="Test",
        event_time=ts,
        published_time=ts,
        effective_time=ts,
    )
    scanned = scan_universe(session)
    weak = next(p for p in scanned if p["symbol"] == sym)
    assert weak["forensic"]["ruin_risk"] == "high"
    assert weak["forensic"]["badge"] == "Red Flag"
    assert len(weak["forensic"]["flags"]) >= 2


def test_frictionless_groww_bootstrap_and_resync_verification(session):
    # 1. First-time sync on an empty DB auto-bootstraps holdings + cash with zero blockers!
    broker1 = FakeGrowwBroker(
        holdings=[
            {
                "isin": "INE000101",
                "trading_symbol": "TRENT",
                "exchange": "NSE",
                "company_name": "Trent Ltd",
                "quantity": 20,
                "average_price": 4000.0,
                "ltp": 5200.0,
            },
            {
                "isin": "INE000202",
                "trading_symbol": "WEAKHOLD",
                "exchange": "NSE",
                "company_name": "Weak Hold Ltd",
                "quantity": 100,
                "average_price": 500.0,
                "ltp": 420.0,
            },
        ],
        cash=45000.0,
    )
    res1 = sync_groww_portfolio(session, broker=broker1, refresh_prices=False)
    assert res1["status"] == "synced"
    assert res1["bootstrapped"] is True
    assert res1["holdings_count"] == 2
    st1 = portfolio(session)
    assert st1["initialized"] is True
    assert abs(st1["cash"] - 45000.0) < 0.05

    # Seed challenger + broken holding fundamentals & run offline review
    chal = ensure_instrument(session, "NSE:KAYNES", company_name="Kaynes Tech", sector="Electronics EMS")
    _seed_bars(session, chal, 3000.0, 0.004, days=90)
    _seed_bars(session, "NSE:TRENT", 4500.0, 0.0025, days=90)
    _seed_bars(session, "NSE:WEAKHOLD", 550.0, -0.005, days=90)
    ts = stamp()
    append(
        session,
        "fundamental",
        "NSE:WEAKHOLD",
        {
            "period_end": "2026-09-30",
            "frequency": "quarterly",
            "cash_conversion": 0.20,
            "debt_equity": 2.5,
            "eps_growth": -0.35,
        },
        source="Test",
        event_time=ts,
        published_time=ts,
        effective_time=ts,
    )
    append(
        session,
        "fundamental",
        chal,
        {
            "period_end": "2026-09-30",
            "frequency": "quarterly",
            "roce": 0.26,
            "roe": 0.24,
            "eps_growth": 0.42,
            "revenue_growth": 0.38,
            "cash_conversion": 0.95,
            "pe": 32.0,
        },
        source="Test",
        event_time=ts,
        published_time=ts,
        effective_time=ts,
    )

    rev = run_full_advisor_review(session, refresh_market=False, trigger="test")
    actions = rev["data"]["actions"]
    assert len(actions) >= 1
    weak_action = next((a for a in actions if a.get("symbol") == "NSE:WEAKHOLD"), None)
    assert weak_action is not None
    assert weak_action["action_type"] in ("SWITCH", "SELL")

    # 2. Simulate user executing the sell manually in Groww, then clicking Re-Sync!
    broker2 = FakeGrowwBroker(
        holdings=[
            {
                "isin": "INE000101",
                "trading_symbol": "TRENT",
                "exchange": "NSE",
                "company_name": "Trent Ltd",
                "quantity": 20,
                "average_price": 4000.0,
                "ltp": 5250.0,
            }
        ],
        cash=86500.0,
        orders=[
            {
                "groww_order_id": "ORD-991",
                "order_status": "EXECUTED",
                "transaction_type": "SELL",
                "trading_symbol": "WEAKHOLD",
                "exchange": "NSE",
                "filled_quantity": 100,
                "average_fill_price": 415.0,
                "created_at": stamp(),
            }
        ],
    )
    res2 = sync_groww_portfolio(session, broker=broker2, refresh_prices=False)
    assert res2["holdings_count"] == 1
    assert weak_action["id"] in res2["verified_actions"]


def test_3y_after_tax_switch_hurdle_and_ltcg_cliff_guard(session):
    # Create a profitable holding purchased 345 days ago (20 days away from 365-day LTCG cliff!)
    inc_sym = ensure_instrument(session, "NSE:HOLDCO", company_name="Hold Co", sector="IT")
    chal_sym = ensure_instrument(session, "NSE:SUPERCO", company_name="Super Co", sector="EMS")
    chal_etf = ensure_instrument(
        session,
        "NSE:MON100",
        company_name="Nasdaq 100 ETF",
        sector="Global ETF",
        instrument_type="etf",
        equity_tax_qualified=False,
    )
    now_dt = datetime.now(timezone.utc)
    buy_dt = (now_dt - timedelta(days=345)).isoformat()
    fund_dt = (now_dt - timedelta(days=346)).isoformat()

    add_transaction(
        session,
        {
            "reference": "cap-1",
            "type": "contribution",
            "symbol": "",
            "timestamp": fund_dt,
            "amount": 300000.0,
            "quantity": 0.0,
            "price": 0.0,
            "fee": 0.0,
            "ratio": 1.0,
        },
    )
    add_transaction(
        session,
        {
            "reference": "buy-holdco",
            "type": "buy",
            "symbol": inc_sym,
            "timestamp": buy_dt,
            "amount": 0.0,
            "quantity": 200.0,
            "price": 1000.0,
            "fee": 0.0,
            "ratio": 1.0,
        },
    )
    _seed_bars(session, inc_sym, 1000.0, 0.0035, days=100)  # Rises to ~1418 -> ~₹83,600 unrealized STCG!
    _seed_bars(session, chal_sym, 500.0, 0.002, days=100)
    _seed_bars(session, chal_etf, 150.0, 0.002, days=100)

    state = portfolio(session)
    holding = next(h for h in state["holdings"] if h["symbol"] == inc_sym)
    scanned = {p["symbol"]: p for p in scan_universe(session)}
    tax_sum = annual_summary(session)
    cfg = AdvisorSettings(long_term_hurdle_cagr=0.045, ltcg_cliff_guard_days=60)

    # Case 1: Challenger has identical 18% CAGR as Incumbent -> Long-term HOLD must win decisively!
    comp_equal = compare_hold_vs_switch(
        holding=holding,
        incumbent_profile=scanned[inc_sym],
        incumbent_dossier={"base_3y_cagr": 0.18, "thesis_status": "strong"},
        challenger_profile=scanned[chal_sym],
        challenger_dossier={"base_3y_cagr": 0.18, "thesis_status": "strong"},
        tax_summary=tax_sum,
        cfg=cfg,
    )
    assert comp_equal["clears_hurdle"] is False
    assert comp_equal["immediate_tax_inr"] > 10000.0
    assert comp_equal["terminal_hold_after_tax_inr"] > comp_equal["terminal_switch_after_tax_inr"]
    assert comp_equal["ltcg_cliff"]["near_cliff"] is True
    assert 15 <= comp_equal["ltcg_cliff"]["days_to_ltcg"] <= 25
    assert comp_equal["ltcg_cliff"]["tax_saved_if_wait"] > 5000.0


def test_gemini_committee_mock_and_materiality_cache(session, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    sym = ensure_instrument(session, "NSE:DIXON", company_name="Dixon Tech", sector="EMS")
    _seed_bars(session, sym, 12000.0, 0.002, days=65)
    prof = next(p for p in scan_universe(session) if p["symbol"] == sym)
    cfg = AdvisorSettings(ai_enabled=True, materiality_cache_days=14)

    call_count = {"n": 0}

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        call_count["n"] += 1
        fake_committee = {
            "thesis_status": "strong",
            "conviction": 8.8,
            "one_line_verdict": "Dominant Indian EMS compounder with strong ROCE.",
            "why_plain_english": "Rapid mobile & IT hardware PLI scale-up drives 28%+ earnings compounding.",
            "narrative_delta_qoq": "Order book visibility strengthened this quarter.",
            "bull_case_points": ["Market leader in mobile EMS", "Asset-light 28% ROCE"],
            "bear_case_points": ["High P/E multiple", "Low operating margin assembly model"],
            "catalysts": ["Component ecosystem backward integration"],
            "thesis_breakers": ["ROCE drops below 18%", "Loss of anchor smartphone client"],
            "permanent_loss_risk": "low",
            "bear_3y_cagr": 0.12,
            "base_3y_cagr": 0.25,
            "bull_3y_cagr": 0.36,
            "cited_evidence_ids": [],
        }
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": json.dumps(fake_committee)}]},
                    }
                ],
                "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 320},
            },
        )

    transport = httpx.MockTransport(_mock_handler)
    dossier1, meta1 = analyze_stock_committee(session, prof, cfg, transport=transport)
    assert call_count["n"] == 1
    assert meta1["cached"] is False
    assert dossier1["analysis_mode"] == "gemini_committee"
    assert dossier1["conviction"] == 8.8

    # Re-scan so living_thesis is attached, then verify second run hits ₹0 Materiality Cache!
    prof_cached = next(p for p in scan_universe(session) if p["symbol"] == sym)
    dossier2, meta2 = analyze_stock_committee(session, prof_cached, cfg, transport=transport)
    assert call_count["n"] == 1  # Zero extra LLM call!
    assert meta2["cached"] is True
    assert meta2["cost_usd"] == 0.0
    assert dossier2["one_line_verdict"] == dossier1["one_line_verdict"]


def test_schedule_due_detection_and_v2_api_endpoints(session, monkeypatch):
    cfg = update_advisor_settings(
        session,
        {"schedule_cadence": "weekly", "preferred_focus_stocks": 7},
    )
    assert get_advisor_settings(session).preferred_focus_stocks == 7

    old_iso = (datetime.now(timezone.utc) - timedelta(days=9)).isoformat()
    sched_due = schedule_status(cfg, old_iso)
    assert sched_due["is_due"] is True

    fresh_iso = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    sched_ok = schedule_status(cfg, fresh_iso)
    assert sched_ok["is_due"] is False

    # Test overview & action response & chat via direct engine + FastAPI TestClient
    overview = build_overview_payload(session)
    assert "portfolio" in overview
    assert "schedule" in overview
    assert "ai_budget" in overview

    resp_rec = respond_to_action_ticket(
        session, "act-test1", "skipped", reason_tag="prefer_holding", note="Waiting for Q4 earnings"
    )
    assert resp_rec["data"]["status"] == "skipped"

    monkeypatch.setattr("apps.api.routers.advisor.Session", lambda: session)
    with TestClient(app) as client:
        r_set = client.get("/api/v2/settings")
        assert r_set.status_code == 200
        assert r_set.json()["settings"]["schedule_cadence"] in ("weekly", "manual", "daily", "biweekly", "monthly")
