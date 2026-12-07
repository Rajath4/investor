from datetime import datetime, timezone, timedelta
import json
import httpx
import pytest
from fastapi.testclient import TestClient
from maximum_delta.db import append, records, latest, stamp
from maximum_delta.market import ingest, history
from maximum_delta.broker import GrowwBroker, reconcile
from maximum_delta.research import ModelRouter, research
from maximum_delta.config import Settings
from maximum_delta.portfolio import add_transaction
from maximum_delta.service import review, decision_response
from maximum_delta.backtesting import backtest


def seed(session, count=600):
    origin = datetime.now(timezone.utc) - timedelta(days=count)
    ingest(
        session,
        [
            dict(
                kind="instrument",
                key="TEST",
                source="test-only fixture",
                event_time=stamp(origin),
                published_time=stamp(origin),
                effective_time=stamp(origin),
                data=dict(
                    isin="TESTISIN",
                    symbol="TEST",
                    exchange="NSE",
                    company_name="Synthetic test fixture",
                    instrument_type="equity",
                    listing_date=origin.date().isoformat(),
                ),
            )
        ],
    )
    rows = []
    for i in range(count):
        ts = stamp(origin + timedelta(days=i))
        price = 100 * (1.001**i)
        rows.append(
            dict(
                kind="price",
                key="TEST",
                source="test-only fixture",
                event_time=ts,
                published_time=ts,
                effective_time=ts,
                data=dict(
                    open=price,
                    high=price * 1.01,
                    low=price * 0.99,
                    close=price,
                    volume=1000000,
                ),
            )
        )
    ingest(session, rows)
    append(
        session,
        "evidence",
        "TEST",
        {
            "claim": "Synthetic evidence for tests only",
            "excerpt": "Fixture data",
            "reliability": 1,
        },
        source="test fixture",
    )
    return origin


def test_review_approval_and_reconciliation(session):
    seed(session)
    add_transaction(
        session,
        dict(
            reference="opening",
            type="contribution",
            amount=300000,
            timestamp=stamp(datetime.now(timezone.utc) - timedelta(days=1)),
        ),
    )
    result = review(session)
    assert result["data"]["status"] == "reviewed"
    assert result["data"]["allocation"]["cash"] >= 0
    assert (
        sum(x["value"] for x in result["data"]["allocation"]["target"])
        + result["data"]["allocation"]["cash"]
        <= 300000.01
    )
    response = decision_response(session, result["id"], "approve")
    assert response["data"]["action"] == "approve"
    # Approval never changes cash or creates executions.
    assert len(records(session, "ledger")) == 1
    with pytest.raises(ValueError):
        decision_response(session, result["id"], "reject")


def test_broker_adapter_fail_closed(session):
    class Client:
        def get_holdings_for_user(self, **kwargs):
            return {"holdings": []}

        def get_positions_for_user(self, **kwargs):
            return {"positions": []}

        def get_available_margin_details(self, **kwargs):
            return {
                "clear_cash": 100,
                "collateral_available": 999999,
                "equity_margin_details": {"cnc_balance_available": 100},
            }

        def get_order_list(self, **kwargs):
            return {"order_list": []}

    result = reconcile(session, GrowwBroker(client=Client()))
    assert result["data"]["cash"] == 100
    assert not result["data"]["reconciled"]
    assert latest(session, "ledger") is None


def test_router_citations_budget_and_fallback(session, monkeypatch):
    monkeypatch.setenv("TEST_MODEL_KEY", "test-key")
    config = Settings(
        ai_providers=[
            dict(
                name="test",
                api_key_env="TEST_MODEL_KEY",
                base_url="https://test.invalid/v1",
                model="test",
                input_per_million=1,
                output_per_million=1,
            )
        ],
        ai_daily_hard_limit=1,
        ai_monthly_hard_limit=1,
    )

    def handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "candidate": "TEST",
                                    "claims": [
                                        {
                                            "claim": "Unsupported",
                                            "direction": "bullish",
                                            "confidence": 0.9,
                                            "evidence_ids": ["made-up"],
                                            "time_horizon": "1 year",
                                        }
                                    ],
                                }
                            )
                        }
                    }
                ]
            },
        )

    router = ModelRouter(config, httpx.MockTransport(handler))
    result = router.run(session, "Bull", {"candidate": "TEST", "evidence": []})
    assert result["status"] == "unavailable"
    assert records(session, "model_usage")[0]["data"]["cost_usd"] > 0
    assert records(session, "model_result")[0]["data"]["status"] == "failed"
    no_budget = Settings(ai_providers=config.ai_providers, ai_daily_hard_limit=0)
    assert (
        ModelRouter(no_budget).run(
            session, "Bull", {"candidate": "TEST", "evidence": []}
        )["status"]
        == "unavailable"
    )


def test_research_without_provider_is_honest(session):
    seed(session, 10)
    result = research(session, "TEST")
    assert result["data"]["status"] == "incomplete"
    assert result["data"]["analyses"] == []


def test_walk_forward_future_revision_does_not_change_past(session):
    origin = seed(session, 100)
    start = stamp(origin)
    end = stamp(origin + timedelta(days=99))
    result = backtest(session, start, end, lookback=20, frequency=10)["data"]
    first_trade = result["trades"][0]
    assert first_trade["date"] == stamp(origin + timedelta(days=21))
    assert result["metrics"]["transaction_cost_drag"] > 0
    old = history(session, "TEST")[30]
    append(
        session,
        "price",
        "TEST",
        {**old["data"], "close": 999999},
        "future-revision",
        old["event_time"],
        stamp(datetime.now(timezone.utc) + timedelta(days=1)),
        old["effective_time"],
        2,
    )
    rerun = backtest(session, start, end, lookback=20, frequency=10)["data"]
    assert result["curve"] == rerun["curve"]
    assert result["trades"] == rerun["trades"]


def test_api_flow_and_origin(session, monkeypatch):
    from apps.api.main import app, session_dependency
    from maximum_delta.db import migrate

    monkeypatch.setattr("apps.api.main.migrate", lambda: migrate(session.bind))
    monkeypatch.setattr("apps.api.main.settings.scheduler_enabled", False)

    def dependency():
        yield session

    app.dependency_overrides[session_dependency] = dependency
    try:
        with TestClient(app, raise_server_exceptions=True) as client:
            assert client.get("/api/dashboard").status_code == 200
            r = client.post(
                "/api/transactions",
                json={
                    "reference": "test",
                    "type": "contribution",
                    "timestamp": stamp(),
                    "amount": 1000,
                },
            )
            assert r.status_code == 200
            assert client.get("/api/portfolio").json()["capital"] == 1000
            assert (
                client.post(
                    "/api/review", json={}, headers={"origin": "https://evil.example"}
                ).status_code
                == 403
            )
    finally:
        app.dependency_overrides.clear()
