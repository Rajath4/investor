"""Comprehensive tests for single-phase upgrades: migrations, unified Decimal lots,
Groww fee model, sleeve_for fix, quarantine, MILP allocation, Groww CSV, free NSE feeds,
role-targeted RAG + Q-o-Q delta, lineage/diff/search audit API, simulator & jobs."""

from datetime import datetime, timedelta, timezone
import base64
import pytest

from maximum_delta.audit import quick_search, trace_entity
from maximum_delta.allocation import allocate
from maximum_delta.broker import next_groww_expiry_iso, set_groww_token, token_status
from maximum_delta.config import settings
from maximum_delta.db import append, latest, stamp, watermark_hash
from maximum_delta.documents import document_delta, import_document, role_passages
from maximum_delta.fees import trade_charges
from maximum_delta.free_feeds import import_benchmark_tri_csv, import_bhavcopy
from maximum_delta.groww_csv import import_groww_csv
from maximum_delta.lots import lot_countdown
from maximum_delta.market import ingest
from maximum_delta.migrations import current_version, downgrade, status as mig_status, upgrade
from maximum_delta.policy import Policy
from maximum_delta.portfolio import add_transaction
from maximum_delta.risk import etf_overlap_xray, sleeve_for
from maximum_delta.simulate import run_simulation
from maximum_delta.tax import annual_summary, export_csv


def _seed_inst(session, sym="NSE:TCS", isin="INE467B01029", name="TCS Ltd", sector="IT", extra=None):
    ts = stamp(datetime(2024, 1, 1, tzinfo=timezone.utc))
    data = {
        "isin": isin,
        "symbol": sym.split(":")[-1],
        "exchange": "NSE",
        "company_name": name,
        "instrument_type": "equity",
        "listing_date": "2004-08-25",
        "sector": sector,
        **(extra or {}),
    }
    ingest(
        session,
        [{"kind": "instrument", "key": sym, "event_time": ts, "published_time": ts, "effective_time": ts, "source": "test", "data": data}],
    )


def _seed_price(session, sym="NSE:TCS", close=3500.0, dt=None):
    dt = dt or datetime.now(timezone.utc) - timedelta(hours=2)
    ts = stamp(dt)
    ingest(
        session,
        [{
            "kind": "price",
            "key": sym,
            "event_time": ts,
            "published_time": ts,
            "effective_time": ts,
            "source": "test",
            "data": {"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 500000},
        }],
    )


def test_migrations_roundtrip_and_projections(session):
    assert current_version(session.bind) == "002"
    st = mig_status(session.bind)
    assert not st["pending"]
    reverted = downgrade(session.bind, steps=1)
    assert reverted == ["002"]
    assert current_version(session.bind) == "001"
    reapplied = upgrade(session.bind)
    assert reapplied == ["002"]
    assert current_version(session.bind) == "002"


def test_groww_delivery_fee_schedule_dp_charge_on_small_sell():
    buy = trade_charges("buy", 5000, quantity=5, adv=10_000_000)
    sell = trade_charges("sell", 5000, quantity=5, adv=10_000_000)
    assert buy["model"] == "groww_delivery"
    assert buy["dp_charge"] == 0.0
    assert buy["stamp_duty"] > 0
    assert sell["dp_charge"] == pytest.approx(settings.dp_charge_per_sell_isin)
    assert sell["statutory_total"] > buy["statutory_total"]
    assert sell["gst"] > 0


def test_past_fy_tax_summary_does_not_leak_future_holdings_and_exports_csv(session):
    _seed_inst(session, "NSE:INFY", "INE009A01021", "Infosys", "IT")
    buy_fy24 = datetime(2024, 5, 10, tzinfo=timezone.utc)
    buy_fy25 = datetime(2025, 6, 10, tzinfo=timezone.utc)
    _seed_price(session, "NSE:INFY", 1500.0, dt=datetime(2025, 3, 25, tzinfo=timezone.utc))
    append(session, "ledger", "cap", {"type": "contribution", "amount": 100000}, event_time=stamp(buy_fy24 - timedelta(days=1)), published_time=stamp(buy_fy24 - timedelta(days=1)))
    append(session, "ledger", "b1", {"type": "buy", "symbol": "NSE:INFY", "quantity": 10, "price": 1400, "fee": 0}, event_time=stamp(buy_fy24), published_time=stamp(buy_fy24))
    append(session, "ledger", "b2", {"type": "buy", "symbol": "NSE:INFY", "quantity": 20, "price": 1600, "fee": 0}, event_time=stamp(buy_fy25), published_time=stamp(buy_fy25))

    s24 = annual_summary(session, year=2024, as_of=datetime(2026, 1, 1, tzinfo=timezone.utc))
    # Only the 10 FY24 shares should appear in FY24-25 open lots!
    assert sum(lot["quantity"] for lot in s24["open_lots"]) == pytest.approx(10.0)
    csv_text = export_csv(s24)
    assert "NSE:INFY" in csv_text
    assert "open_lot" in csv_text


def test_lot_countdown_identifies_upcoming_ltcg_and_harvest():
    now_dt = datetime(2026, 12, 27, tzinfo=timezone.utc)
    lots = [
        {
            "symbol": "NSE:WIN",
            "quantity": 10,
            "acquisition_date": (now_dt - timedelta(days=345)).isoformat(),
            "acquisition_price": 100.0,
            "current_price": 200.0,
            "unrealized_gain": 1000.0,
        },
        {
            "symbol": "NSE:LOSS",
            "quantity": 10,
            "acquisition_date": (now_dt - timedelta(days=90)).isoformat(),
            "acquisition_price": 200.0,
            "current_price": 150.0,
            "unrealized_gain": -500.0,
        },
    ]
    cd = lot_countdown(lots, as_of=now_dt)
    assert len(cd["upcoming_ltcg"]) == 1
    assert cd["upcoming_ltcg"][0]["symbol"] == "NSE:WIN"
    assert cd["upcoming_ltcg"][0]["tax_savings_if_wait"] > 0
    assert len(cd["harvest_candidates"]) == 1
    assert cd["harvest_candidates"][0]["symbol"] == "NSE:LOSS"


def test_sleeve_for_routes_small_cap_growth_to_emerging_mid_small():
    policy = Policy().model_dump()
    cand = {
        "symbol": "NSE:SMALL",
        "small_cap": True,
        "segment": "small",
        "hunters": [{"hunter": "Growth", "score": 0.9}],
    }
    assert sleeve_for(cand, policy) == "emerging_mid_small"


def test_quarantined_incumbent_does_not_freeze_healthy_cash_deployment():
    now_dt = datetime.now(timezone.utc)
    policy = {**Policy().model_dump(), "hash": "test-p"}
    # Holding Q has NO evidence / NO scenario => quarantined, not blocking cash deployment!
    q_holding = {
        "symbol": "NSE:QUAR",
        "quantity": 10,
        "market_value": 10_000,
        "lots": [{"quantity": 10, "price": 1000, "date": stamp(now_dt - timedelta(days=100))}],
    }
    healthy = {
        "symbol": "NSE:GOOD",
        "eligible": True,
        "stale": False,
        "sector": "IT",
        "instrument_type": "equity",
        "hunters": [{"hunter": "Growth", "score": 0.9}],
        "features": {"price": 100, "volatility": 0.2, "average_traded_value": 50_000_000},
        "scenarios": [{"horizon_days": 21, "status": "available", "expected_return": 0.08, "uncertainty": 0.05}],
    }
    res = allocate(
        {"capital": 200_000, "cash": 190_000, "holdings": [q_holding]},
        [healthy],
        [{"id": "ev-good", "key": "NSE:GOOD", "data": {"reliability": 1.0}}],
        now_dt,
        policy=policy,
    )
    assert any(q["symbol"] == "NSE:QUAR" for q in res["quarantined"])
    assert any(t["symbol"] == "NSE:GOOD" and t["side"] == "buy" for t in res["trades"])


def test_etf_overlap_xray_detects_double_exposure():
    state = {
        "capital": 100_000,
        "holdings": [
            {"symbol": "NSE:HDFCBANK", "market_value": 20_000},
            {"symbol": "NSE:BANKBEES", "market_value": 50_000},
        ],
    }
    cands = [
        {"symbol": "NSE:HDFCBANK", "sector": "Financials", "instrument_type": "equity"},
        {
            "symbol": "NSE:BANKBEES",
            "sector": "Financials",
            "instrument_type": "etf",
            "constituents": {"NSE:HDFCBANK": 0.30, "NSE:ICICIBANK": 0.25},
        },
    ]
    xray = etf_overlap_xray(state, cands)
    assert xray["overlaps"]
    assert xray["overlaps"][0]["symbol"] == "NSE:HDFCBANK"
    assert xray["overlaps"][0]["weight"] > 0.20


def test_groww_csv_dry_run_and_commit(session):
    csv_text = """Stock Name,Symbol,ISIN,Type,Quantity,Value,Price,Charges,Order ID,Execution Date and Time
TCS Ltd,TCS,INE467B01029,BUY,10,35000,3500,35,ORD-1,2025-05-01 10:00:00
TCS Ltd,TCS,INE467B01029,SELL,4,15200,3800,30,ORD-2,2025-06-01 11:00:00
"""
    preview = import_groww_csv(session, csv_text, dry_run=True)
    assert preview["dry_run"] is True
    assert preview["format"] == "tradebook"
    assert preview["counts"]["trades"] == 2
    assert not latest(session, "instrument", "NSE:TCS")

    committed = import_groww_csv(session, csv_text, dry_run=False, auto_fund_opening=True)
    assert committed["committed"] == 2
    assert latest(session, "instrument", "NSE:TCS")
    # Re-import skips duplicates idempotently.
    again = import_groww_csv(session, csv_text, dry_run=False, auto_fund_opening=True)
    assert again["skipped_duplicates"] == 2


def test_free_bhavcopy_and_tri_import(session):
    _seed_inst(session, "NSE:TCS")
    bhav = """SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,TOTTRDQTY,TIMESTAMP
TCS,EQ,3500,3550,3480,3530,1200000,01-Jun-2025
UNKNOWN,EQ,100,105,99,102,5000,01-Jun-2025
"""
    res = import_bhavcopy(session, bhav, only_tracked=True)
    assert res["imported"] == 1
    tri = """Date,Close
2025-05-30,22100.5
2025-06-01,22350.0
"""
    tri_res = import_benchmark_tri_csv(session, tri, symbol="NIFTY500TRI")
    assert tri_res["imported"] == 2


def test_document_role_passages_and_qoq_delta(session):
    _seed_inst(session, "NSE:TCS")
    doc1 = "Q1 Results\nRevenue grew 10% YoY to 50000 crore.\nOperating margin stood at 24.5%.\nNo auditor qualifications reported."
    doc2 = "Q2 Results\nRevenue grew 14% YoY to 52000 crore.\nOperating margin expanded to 25.2%.\nContingent liabilities rose due to tax litigation notice.\nNo auditor qualifications reported."
    import_document(session, "NSE:TCS", "q1.txt", base64.b64encode(doc1.encode()).decode(), "https://example.com/q1", stamp(datetime(2025, 7, 1, tzinfo=timezone.utc)), "Q1 Filing")
    import_document(session, "NSE:TCS", "q2.txt", base64.b64encode(doc2.encode()).decode(), "https://example.com/q2", stamp(datetime(2025, 10, 1, tzinfo=timezone.utc)), "Q2 Filing")
    hits = role_passages(session, "NSE:TCS", "Forensic")
    assert hits and "Contingent liabilities" in hits[0]["text"]
    delta = document_delta(session, "NSE:TCS")
    assert delta is not None
    assert "52000" in delta["delta_text"]
    assert delta["added_line_count"] >= 2


def test_lineage_search_and_simulator(session):
    _seed_inst(session, "NSE:TCS")
    _seed_price(session, "NSE:TCS", 4000.0)
    add_transaction(session, {"reference": "cap-1", "type": "contribution", "timestamp": stamp(datetime.now(timezone.utc) - timedelta(days=5)), "amount": 100000})
    add_transaction(session, {"reference": "buy-1", "type": "buy", "symbol": "NSE:TCS", "timestamp": stamp(datetime.now(timezone.utc) - timedelta(days=3)), "quantity": 10, "price": 3800, "fee": 50})

    holding_trace = trace_entity(session, "holding", "NSE:TCS")
    assert holding_trace["entity_type"] == "holding"
    assert holding_trace["evidence"]
    assert holding_trace["raw_records"]

    hits = quick_search(session, "TCS")
    assert hits and hits[0]["href"] == "/securities/NSE:TCS"

    sim = run_simulation(session, market_shock=-0.20)
    assert sim["capital_after"] < sim["capital_before"]
    assert sim["drawdown_after"] > 0

    tax_trace = trace_entity(session, "tax", "2026")
    assert tax_trace["entity_type"] == "tax"


def test_groww_token_hot_reload_without_disk(monkeypatch):
    monkeypatch.setattr(settings, "groww_access_token", "")
    monkeypatch.setattr(settings, "groww_token_expires_at", "")
    exp = next_groww_expiry_iso()
    st = set_groww_token("tok-test-123", expires_at=exp, persist=False)
    assert st["configured"] is True
    assert st["expired"] is False
    assert token_status()["remaining_minutes"] is not None
    # Cleanup runtime token so later tests stay isolated.
    from maximum_delta import broker
    broker._RUNTIME_TOKEN["token"] = ""
    broker._RUNTIME_TOKEN["expires_at"] = ""


def test_watermark_hash_changes_on_append(session):
    h1 = watermark_hash(session, ("instrument", "price"))
    _seed_inst(session, "NSE:TCS")
    h2 = watermark_hash(session, ("instrument", "price"))
    assert h1 != h2
