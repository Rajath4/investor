from datetime import datetime, timedelta, timezone
import httpx
import pytest
from maximum_delta.db import append, records, stamp
from maximum_delta.market import fundamentals
from maximum_delta.quant import universe
from maximum_delta.portfolio import add_transaction, xirr
from maximum_delta.performance import performance
from maximum_delta.service import review, decision_response, tick
from maximum_delta.config import Settings
from maximum_delta.research import ModelRouter
from maximum_delta.corporate_actions import adjusted_history, actions, total_return
from test_integration import seed


def test_xirr_includes_flows_without_prices(session):
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    for ref, day, kind, kw in [
        ("a", 0, "contribution", {"amount": 1000}),
        ("b", 0, "buy", {"symbol": "A", "quantity": 10, "price": 100}),
        ("c", 365, "contribution", {"amount": 1000}),
    ]:
        add_transaction(
            session,
            dict(
                reference=ref,
                type=kind,
                timestamp=stamp(start + timedelta(days=day)),
                **kw,
            ),
        )
    ts = stamp(datetime.now(timezone.utc) - timedelta(hours=1))
    append(session, "price", "A", {"close": 150}, event_time=ts, published_time=ts)
    expected = xirr(
        [
            (start, -1000),
            (start + timedelta(days=365), -1000),
            (datetime.now(timezone.utc), 2500),
        ]
    )
    assert performance(session)["xirr"] == pytest.approx(expected, abs=1e-6)
    assert performance(session)["twrr"] is None


@pytest.mark.parametrize(
    "kind,data",
    [
        ("evidence", {"claim": "New negative evidence"}),
        ("broker_failure", {"error_type": "TimeoutError"}),
        ("event", {"type": "profit_warning"}),
    ],
)
def test_approval_rechecks_new_information(session, kind, data):
    seed(session)
    add_transaction(
        session,
        dict(reference="cash", type="contribution", amount=1000, timestamp=stamp()),
    )
    decision = review(session)
    append(session, kind, "TEST", data)
    with pytest.raises(ValueError, match="inputs changed"):
        decision_response(session, decision["id"], "approve")


def test_budget_fallback_refreshes_concurrent_spend(session, monkeypatch):
    monkeypatch.setenv("TEST_MODEL_KEY", "test")
    provider = dict(
        name="first",
        api_key_env="TEST_MODEL_KEY",
        base_url="https://test.invalid",
        model="test",
        input_per_million=1,
        output_per_million=1,
    )
    config = Settings(
        ai_providers=[provider, {**provider, "name": "fallback"}],
        ai_daily_hard_limit=1,
        ai_monthly_hard_limit=10,
    )
    calls = []

    def handler(request):
        calls.append(request)
        append(session, "model_usage", "concurrent", {"cost_usd": 1.0})
        session.commit()
        return httpx.Response(503)

    result = ModelRouter(config, httpx.MockTransport(handler)).run(
        session, "Bull", {"candidate": "A", "evidence": []}
    )
    assert result["status"] == "unavailable"
    assert len(calls) == 1


def test_fundamentals_cannot_override_market_features(session):
    seed(session, 100)
    append(
        session,
        "fundamental",
        "TEST",
        {
            "period_end": "2026-01-01",
            "price": 0.01,
            "average_traded_value": 1e20,
            "return_60d": 999,
        },
    )
    candidate = universe(session)[0]
    assert candidate["features"]["price"] > 100
    assert candidate["features"]["return_60d"] < 1


def test_annual_and_quarterly_facts_do_not_collide():
    rows = [
        {
            "data": {
                "period_end": "2024-03-31",
                "frequency": "quarterly",
                "revenue": 100,
            }
        },
        {
            "data": {
                "period_end": "2025-03-31",
                "frequency": "quarterly",
                "revenue": 120,
            }
        },
        {"data": {"period_end": "2025-03-31", "frequency": "annual", "revenue": 440}},
    ]
    assert fundamentals(rows)["revenue_growth"] == pytest.approx(0.2)


def test_missing_quarter_is_not_used_as_yoy_comparison():
    rows = [
        {"data": {"period_end": p, "frequency": "quarterly", "revenue": 100 + i * 10}}
        for i, p in enumerate(
            ["2023-12-31", "2024-03-31", "2024-06-30", "2024-09-30", "2025-03-31"]
        )
    ]
    assert fundamentals(rows)["revenue_growth"] == pytest.approx(140 / 110 - 1)


def test_split_adjustment_and_revision_identity(session):
    seed(session, 10)
    prices = records(session, "price", "TEST")
    ts = prices[5]["event_time"]
    for revision in (1, 2):
        append(
            session,
            "corporate_action",
            "TEST",
            {"type": "split", "ratio": 2, "action_id": "split-1"},
            event_time=ts,
            published_time=ts,
            effective_time=ts,
            revision=revision,
        )
    assert len(actions(session, "TEST")) == 1
    adjusted = adjusted_history(session, "TEST")
    assert adjusted[0]["data"]["close"] == prices[0]["data"]["close"] / 2
    assert adjusted[-1]["data"]["close"] == prices[-1]["data"]["close"]
    assert (
        total_return(
            session, "TEST", prices[0]["event_time"], prices[-1]["event_time"], 100, 50
        )
        == 0
    )


def test_failed_event_research_remains_retryable(session):
    seed(session, 10)
    event = append(session, "event", "TEST", {"type": "profit_warning"})
    tick(session)
    assert not [r for r in records(session, "event_handled") if r["key"] == event["id"]]
    assert len(records(session, "event_attempt")) == 1
    tick(session)
    assert len(records(session, "event_attempt")) == 1


def test_zero_capital_review_is_blocked_not_server_error(session):
    seed(session, 10)
    add_transaction(
        session,
        dict(reference="zero", type="contribution", amount=0, timestamp=stamp()),
    )
    assert review(session)["data"]["status"] == "blocked"


def test_backtest_applies_midnight_split_once(session):
    from maximum_delta.backtesting import backtest

    origin = seed(session, 80)
    original = backtest(
        session,
        stamp(origin),
        stamp(origin + timedelta(days=79)),
        lookback=20,
        frequency=200,
    )["data"]
    split_time = stamp(origin + timedelta(days=40, hours=-3))
    for revision in (1, 2):
        append(
            session,
            "corporate_action",
            "TEST",
            {"type": "split", "ratio": 2, "action_id": "split-fixture"},
            event_time=split_time,
            published_time=split_time,
            effective_time=split_time,
            revision=revision,
        )
    for row in records(session, "price", "TEST"):
        if row["event_time"] >= split_time:
            data = dict(row["data"])
            for field in ("open", "high", "low", "close"):
                data[field] /= 2
            data["volume"] *= 2
            append(
                session,
                "price",
                "TEST",
                data,
                source="fixture split price",
                event_time=row["event_time"],
                published_time=row["event_time"],
                effective_time=row["event_time"],
                revision=2,
            )
    revised = backtest(
        session,
        stamp(origin),
        stamp(origin + timedelta(days=79)),
        lookback=20,
        frequency=200,
    )["data"]
    assert [r["value"] for r in revised["curve"]] == pytest.approx(
        [r["value"] for r in original["curve"]]
    )
    assert revised["metrics"]["total_return"] == pytest.approx(
        original["metrics"]["total_return"]
    )


def test_backtest_reserves_tax_on_profitable_sales(session):
    from maximum_delta.backtesting import backtest

    origin = seed(session, 100)
    # A decline from a prior peak triggers a sale while the lot still has a gain.
    for row in records(session, "price", "TEST")[60:]:
        data = {**row["data"], "open": 104, "close": 104, "high": 105, "low": 103}
        append(
            session,
            "price",
            "TEST",
            data,
            source="fixture downturn",
            event_time=row["event_time"],
            published_time=row["event_time"],
            effective_time=row["event_time"],
            revision=2,
        )
    r = backtest(
        session,
        stamp(origin),
        stamp(origin + timedelta(days=99)),
        lookback=20,
        frequency=5,
    )["data"]
    assert r["metrics"]["tax_drag"] > 0
    assert any(t["estimated_tax"] > 0 for t in r["trades"])


def test_benchmark_comparison_requires_tri_and_matching_dates(session):
    from maximum_delta.benchmarks import comparisons

    curve = [
        dict(date="2024-01-01T00:00:00+00:00", growth_index=1.0),
        dict(date="2024-02-01T00:00:00+00:00", growth_index=1.2),
    ]
    for row, price in zip(curve, (100, 110)):
        append(
            session,
            "benchmark",
            "NIFTY50TRI",
            {"close": price, "is_total_return": True},
            event_time=row["date"],
            published_time=row["date"],
        )
        append(
            session,
            "benchmark",
            "PRICEONLY",
            {"close": price},
            event_time=row["date"],
            published_time=row["date"],
        )
    results = {r["symbol"]: r for r in comparisons(session, curve)}
    assert results["NIFTY50TRI"]["relative_return"] == pytest.approx(0.1)
    assert results["PRICEONLY"]["status"] == "unavailable"


def test_allocation_exit_is_limited_by_liquidity():
    from maximum_delta.allocation import allocate

    now = datetime.now(timezone.utc)
    h = dict(
        symbol="A",
        quantity=1000,
        market_value=100000,
        lots=[dict(quantity=1000, price=100, date=stamp(now - timedelta(days=400)))],
    )
    candidate = dict(
        symbol="A",
        eligible=True,
        hunters=[],
        instrument_type="equity",
        features=dict(price=100, volatility=0.2, average_traded_value=100000),
        scenarios=[dict(horizon_days=21, status="available", conservative_return=-0.5)],
    )
    result = allocate(
        dict(capital=100000, cash=0, holdings=[h]),
        [candidate],
        [dict(id="e", key="A", data={"reliability": 1})],
        now,
    )
    assert result["trades"]
    assert result["trades"][0]["quantity"] <= 100
    assert sum(x["value"] for x in result["target"]) + result["cash"] + result[
        "estimated_cost"
    ] + result["estimated_tax"] == pytest.approx(100000)


def test_import_batch_rolls_back_on_invalid_row(session):
    from maximum_delta.market import ingest

    ts = stamp()
    valid = dict(
        kind="benchmark",
        key="A",
        event_time=ts,
        published_time=ts,
        effective_time=ts,
        source="test",
        data=dict(open=10, high=11, low=9, close=10, volume=100),
    )
    with pytest.raises(ValueError):
        ingest(session, [valid, {**valid, "data": {**valid["data"], "close": -1}}])
    session.commit()
    assert records(session, "benchmark") == []


def test_pending_order_prevents_reconciled_snapshot(session):
    from maximum_delta.broker import reconcile

    class Broker:
        def get_holdings(self):
            return []

        def get_positions(self):
            return []

        def get_available_cash(self):
            return 0

        def get_orders(self):
            return [{"order_status": "TRIGGER_PENDING", "quantity": 100}]

    result = reconcile(session, Broker())
    assert not result["data"]["reconciled"]
    assert any("pending" in issue for issue in result["data"]["issues"])


def test_groww_orders_paginate_all_segments_and_cash_excludes_reserved():
    from maximum_delta.broker import GrowwBroker

    calls = []

    class Client:
        def get_order_list(self, **kw):
            calls.append((kw["segment"], kw["page"]))
            assert kw["timeout"] == 10
            if kw["segment"] == "CASH" and kw["page"] == 0:
                return {"order_list": [{"groww_order_id": str(i)} for i in range(25)]}
            return {"order_list": []}

        def get_available_margin_details(self, **kw):
            return {
                "clear_cash": 100,
                "equity_margin_details": {"cnc_balance_available": 70},
            }

    broker = GrowwBroker(client=Client())
    assert len(broker.get_orders()) == 25
    assert calls == [("CASH", 0), ("CASH", 1), ("FNO", 0)]
    assert broker.get_available_cash() == 70
