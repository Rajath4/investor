from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from maximum_delta.allocation import allocate
from maximum_delta.db import append, records, stamp
from maximum_delta.policy import Policy, active_policy, set_policy
from maximum_delta.risk import concentration, drawdown_state, governor, risk_kernel
from maximum_delta.tax import annual_summary
from maximum_delta.portfolio import add_transaction
from maximum_delta.service import dashboard, review


def candidate(symbol, sleeve, hunter, sector, small=False, expected=0.10):
    return dict(
        symbol=symbol,
        eligible=True,
        stale=False,
        instrument_type="equity",
        sector=sector,
        sleeve=sleeve,
        small_cap=small,
        hunters=[dict(hunter=hunter, score=0.9, reasons=[])],
        features=dict(
            price=100,
            volatility=0.25,
            average_traded_value=10_000_000,
            return_60d=0.2,
        ),
        scenarios=[
            dict(
                horizon_days=21,
                status="available",
                expected_return=expected,
                conservative_return=expected - 0.05,
                uncertainty=0.03,
            )
        ],
    )


def test_policy_defaults_validation_and_recording(session):
    policy = active_policy(session)
    assert policy["version"] == "aggressive-v1"
    assert policy["drawdown_budget"] == 0.25
    assert policy["hash"]

    with pytest.raises(ValueError, match="Leverage"):
        set_policy(session, {**Policy().model_dump(), "allow_leverage": True})

    updated = set_policy(
        session,
        {**Policy().model_dump(), "version": "aggressive-v2"},
        source="test mandate",
    )
    assert updated["record_id"]
    assert active_policy(session)["version"] == "aggressive-v2"
    assert active_policy(session)["source"] == "test mandate"


def test_governor_bands_are_monotonic():
    policy = Policy().model_dump()
    assert governor(policy, 0.05)["level"] == "normal"
    assert governor(policy, 0.15)["level"] == "review"
    reviewed = governor(policy, 0.25)
    assert reviewed["level"] == "reduce"
    assert reviewed["allow_adds"] == "high_conviction_only"
    assert 0.25 <= reviewed["reduce_fraction"] <= 0.50
    hard = governor(policy, 0.31)
    assert hard["level"] == "de-risk"
    assert hard["freeze_new_risk"] is True
    assert hard["new_position_multiplier"] == 0


def test_drawdown_state_uses_growth_index_and_de_risks():
    policy = Policy().model_dump()
    state = drawdown_state(
        None,
        policy,
        curve=[dict(growth_index=100.0), dict(growth_index=69.0)],
    )
    assert state["status"] == "available"
    assert state["source"] == "flow_adjusted"
    assert state["drawdown"] == pytest.approx(0.31)
    assert state["governor"]["level"] == "de-risk"
    unavailable = drawdown_state(None, policy, curve=[])
    assert unavailable["status"] == "unavailable"
    assert unavailable["drawdown"] is None


def test_risk_kernel_allows_partial_de_risk_but_not_new_breach():
    policy = {**Policy().model_dump(), "hash": "test-policy"}
    state = dict(
        capital=100_000,
        cash=0,
        holdings=[
            dict(
                symbol="A",
                quantity=1_000,
                market_value=100_000,
                lots=[],
            )
        ],
    )
    held = candidate("A", "high_growth_leaders", "Growth", "Tech")
    allocation = dict(
        target=[dict(symbol="A", quantity=900, value=90_000)],
        trades=[],
    )
    report = risk_kernel(
        state,
        allocation,
        [held],
        policy,
        {"drawdown": 0.0, "governor": governor(policy, 0.0)},
        gross_cap=1.0,
    )
    assert report["status"] == "allow"
    assert any(check["name"] == "single_name" and check["status"] == "de-risk" for check in report["checks"])

    state["cash"] = 100_000
    state["holdings"] = []
    new_breach = dict(
        target=[dict(symbol="A", quantity=1500, value=150_000)],
        trades=[dict(symbol="A", side="buy", notional=150_000)],
    )
    blocked = risk_kernel(
        state,
        new_breach,
        [held],
        policy,
        {"drawdown": 0.0, "governor": governor(policy, 0.0)},
        gross_cap=1.0,
    )
    assert blocked["status"] == "block"


def test_aggressive_allocation_uses_sleeves_and_preserves_cash():
    policy = Policy().model_dump()
    rows = [
        candidate("H1", "high_growth_leaders", "Growth", "Tech"),
        candidate("H2", "high_growth_leaders", "Growth", "Financials"),
        candidate("H3", "high_growth_leaders", "Quality", "Industrials"),
        candidate("H4", "high_growth_leaders", "Long-term compounder", "Healthcare"),
        candidate("E1", "emerging_mid_small", "Growth", "Consumer", small=True),
        candidate("E2", "emerging_mid_small", "Quality", "Materials", small=True),
        candidate("E3", "emerging_mid_small", "Growth", "Energy", small=True),
        candidate("S1", "event_special", "Catalyst", "Utilities"),
        candidate("S2", "event_special", "Turnaround", "Realty"),
    ]
    evidence = [dict(id=f"e-{row['symbol']}", key=row["symbol"], data={"reliability": 1}) for row in rows]
    result = allocate(
        dict(capital=1_000_000, cash=1_000_000, holdings=[]),
        rows,
        evidence,
        datetime.now(timezone.utc),
        policy={**policy, "hash": "test-policy"},
    )
    assert result["status"] == "proposed"
    assert 8 <= result["positions"] <= policy["max_positions"]
    assert result["sleeves"]["high_growth_leaders"]["actual"] > 0
    assert result["sleeves"]["emerging_mid_small"]["actual"] > 0
    assert result["sleeves"]["event_special"]["actual"] > 0
    assert result["trades"]
    assert sum(t["value"] for t in result["target"]) + result["cash"] + result[
        "estimated_cost"
    ] + result["estimated_tax"] == pytest.approx(1_000_000)
    assert result["risk"]["status"] == "allow"


def test_tax_summary_fifo_and_offsets(session):
    buy = datetime(2025, 4, 2, tzinfo=timezone.utc)
    sell = datetime(2025, 5, 2, tzinfo=timezone.utc)
    append(
        session,
        "ledger",
        "funding",
        dict(type="contribution", amount=10_000),
        event_time=stamp(buy - timedelta(days=1)),
        published_time=stamp(buy - timedelta(days=1)),
    )
    append(
        session,
        "ledger",
        "buy-1",
        dict(type="buy", symbol="A", quantity=10, price=100, fee=0),
        event_time=stamp(buy),
        published_time=stamp(buy),
    )
    append(
        session,
        "ledger",
        "sell-1",
        dict(type="sell", symbol="A", quantity=10, price=200, fee=0),
        event_time=stamp(sell),
        published_time=stamp(sell),
    )
    summary = annual_summary(session, 2025, as_of=datetime(2025, 6, 1, tzinfo=timezone.utc))
    assert summary["financial_year"] == "2025-26"
    assert summary["realized"]["short_term_gains"] == pytest.approx(1_000)
    assert summary["realized"]["estimated_tax"] == pytest.approx(208)
    assert summary["trades"][0]["term"] == "short"
    assert not summary["open_lots"]


def test_policy_risk_and_tax_api(session, monkeypatch):
    from apps.api.main import app, session_dependency
    from maximum_delta.db import migrate

    monkeypatch.setattr("apps.api.main.migrate", lambda: migrate(session.bind))
    monkeypatch.setattr("apps.api.main.settings.scheduler_enabled", False)

    def dependency():
        yield session

    app.dependency_overrides[session_dependency] = dependency
    try:
        with TestClient(app, raise_server_exceptions=True) as client:
            assert client.get("/api/policy").status_code == 200
            body = Policy().model_dump(mode="json")
            body["version"] = "aggressive-test"
            updated = client.post("/api/policy", json=body)
            assert updated.status_code == 200
            assert updated.json()["version"] == "aggressive-test"
            risk = client.get("/api/risk")
            assert risk.status_code == 200
            assert risk.json()["risk_budget"]["budget"] == 0.25
            tax = client.get("/api/tax-summary?year=2025")
            assert tax.status_code == 200
            assert tax.json()["financial_year"] == "2025-26"
    finally:
        app.dependency_overrides.clear()


def test_review_and_dashboard_expose_policy_and_risk(session):
    from test_integration import seed

    seed(session)
    add_transaction(
        session,
        dict(
            reference="funding",
            type="contribution",
            amount=300_000,
            timestamp=stamp(datetime.now(timezone.utc) - timedelta(days=1)),
        ),
    )
    decision = review(session)
    assert decision["data"]["status"] == "reviewed"
    assert decision["data"]["policy"]["version"] == "aggressive-v1"
    assert decision["data"]["risk_budget"]["budget"] == 0.25
    allocation = decision["data"]["allocation"]
    assert allocation["policy"]["hash"] == decision["data"]["policy"]["hash"]
    assert allocation.get("risk") is None or allocation["risk"]["status"] in (
        "allow",
        "block",
    )
    dash = dashboard(session)
    assert dash["policy"]["version"] == "aggressive-v1"
    assert "drawdown" in dash["risk_budget"]
    assert dash["risk_budget"]["governor"]["level"] in (
        "normal",
        "review",
        "reduce",
        "de-risk",
    )
    assert "realized" in dash["tax_summary"]


def test_tax_summary_long_term_exemption(session, monkeypatch):
    from maximum_delta.config import settings

    monkeypatch.setattr(settings, "ltcg_exemption_remaining", 500)
    buy = datetime(2024, 4, 2, tzinfo=timezone.utc)
    sell = datetime(2025, 5, 2, tzinfo=timezone.utc)
    append(
        session,
        "ledger",
        "funding",
        dict(type="contribution", amount=10_000),
        event_time=stamp(buy - timedelta(days=1)),
        published_time=stamp(buy - timedelta(days=1)),
    )
    append(
        session,
        "ledger",
        "buy-lt",
        dict(type="buy", symbol="B", quantity=10, price=100, fee=0),
        event_time=stamp(buy),
        published_time=stamp(buy),
    )
    append(
        session,
        "ledger",
        "sell-lt",
        dict(type="sell", symbol="B", quantity=10, price=200, fee=0),
        event_time=stamp(sell),
        published_time=stamp(sell),
    )
    summary = annual_summary(session, 2025, as_of=datetime(2025, 6, 1, tzinfo=timezone.utc))
    assert summary["realized"]["long_term_gains"] == pytest.approx(1_000)
    assert summary["realized"]["exemption_used"] == pytest.approx(500)
    assert summary["realized"]["estimated_tax"] == pytest.approx(65)


def test_drawdown_reduce_band_cuts_gross_even_with_positive_expected_returns():
    policy = {**Policy().model_dump(), "hash": "test-policy"}
    rows = []
    holdings = []
    evidence = []
    for i in range(8):
        symbol = f"R{i}"
        rows.append(
            candidate(
                symbol,
                "high_growth_leaders",
                "Growth",
                f"Sector{i}",
                expected=0.10,
            )
        )
        holdings.append(
            dict(
                symbol=symbol,
                quantity=1_125,
                market_value=112_500,
                lots=[
                    dict(
                        quantity=1_125,
                        price=100,
                        date=stamp(
                            datetime.now(timezone.utc) - timedelta(days=400)
                        ),
                    )
                ],
            )
        )
        evidence.append(
            dict(id=f"e-{symbol}", key=symbol, data={"reliability": 1})
        )
    result = allocate(
        dict(capital=1_000_000, cash=100_000, holdings=holdings),
        rows,
        evidence,
        datetime.now(timezone.utc),
        policy=policy,
        drawdown={"drawdown": 0.25, "governor": governor(policy, 0.25)},
    )
    assert result["status"] == "proposed"
    assert result["gross_exposure"] < 0.7
    assert any(t["side"] == "sell" for t in result["trades"])
    assert result["risk"]["status"] == "allow"
