from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy import text
from maximum_delta.db import append, stamp
from maximum_delta.portfolio import replay, twrr, xirr, add_transaction, portfolio
from maximum_delta.market import features, history, ingest
from maximum_delta.allocation import costs, switch_advantage, tax_for_sale, allocate
from maximum_delta.quant import estimate, hunt
from maximum_delta.service import review, decision_response


def event(kind, **kwargs):
    return {
        "event_time": "2025-01-01T00:00:00+00:00",
        "data": dict(type=kind, **kwargs),
    }


def test_cash_flows_not_profit():
    p = replay(
        [
            event("contribution", amount=300000),
            event("buy", symbol="ABC", quantity=10, price=1000, fee=10),
            event("contribution", amount=20000),
        ]
    )
    assert p["cash"] == 309990
    assert p["net_contributions"] == 320000
    assert p["holdings"][0]["cost_basis"] == 10010


def test_fifo_and_splits():
    p = replay(
        [
            event("contribution", amount=1000),
            event("buy", symbol="A", quantity=4, price=100),
            event("split", symbol="A", ratio=2),
            event("sell", symbol="A", quantity=3, price=60, fee=1),
        ]
    )
    assert p["holdings"][0]["quantity"] == 5
    assert p["holdings"][0]["cost_basis"] == 250
    assert p["realized_pnl"] == 29
    assert p["cash"] == 779


def test_overdraft_and_oversell():
    with pytest.raises(ValueError):
        replay([event("withdrawal", amount=1)])
    with pytest.raises(ValueError):
        replay([event("sell", symbol="A", quantity=1, price=10)])


def test_returns():
    assert twrr([(100, 110), (210, 231)]) == pytest.approx(0.21)
    t = datetime(2024, 1, 1, tzinfo=timezone.utc)
    assert xirr([(t, -100), (t + timedelta(days=365.25), 110)]) == pytest.approx(0.1)
    assert xirr([(t, 100)]) is None


def test_temporal_revisions(session):
    ts = "2025-01-01T00:00:00+00:00"
    append(session, "price", "A", {"close": 100}, "test", ts, ts, ts)
    append(
        session,
        "price",
        "A",
        {"close": 999},
        "test",
        ts,
        "2025-03-01T00:00:00+00:00",
        ts,
        2,
    )
    assert history(session, "A", "2025-02-01T00:00:00+00:00")[0]["data"]["close"] == 100
    assert history(session, "A", "2025-04-01T00:00:00+00:00")[0]["data"]["close"] == 999
    assert history(session, "A", "2025-02-01T00:00:00+00:00", strict=True) == []


def test_immutability(session):
    row = append(session, "decision", "test", {"a": 1})
    session.commit()
    with pytest.raises(Exception):
        session.execute(text("DELETE FROM records WHERE id=:id"), {"id": row["id"]})


def test_idempotent_ledger(session):
    d = dict(
        type="contribution",
        amount=1000,
        reference="opening",
        timestamp="2025-01-01T00:00:00+00:00",
    )
    assert add_transaction(session, d)["id"] == add_transaction(session, d)["id"]
    assert portfolio(session)["capital"] == 1000
    with pytest.raises(ValueError):
        add_transaction(session, {**d, "amount": 2000})


def test_features_and_missing_history():
    rows = [
        {
            "data": dict(
                close=100 + i, open=100 + i, high=101 + i, low=99 + i, volume=100000
            )
        }
        for i in range(100)
    ]
    f = features(rows)
    assert f["return_20d"] == pytest.approx(199 / 179 - 1)
    assert f["return_252d"] is None
    assert f["drawdown"] == 0
    assert all(x["status"] == "insufficient_history" for x in estimate(rows))
    assert hunt("A", {}, stamp()) == []


def test_switching_and_tax():
    assert costs(10000, "buy") > 0
    assert switch_advantage(10000, 0.101, 0.10, 0) < 0
    lots = [dict(quantity=10, price=100, date="2025-01-01T00:00:00+00:00")]
    assert tax_for_sale(
        lots, 10, 200, datetime(2025, 6, 1, tzinfo=timezone.utc)
    ) == pytest.approx(208)
    assert (
        tax_for_sale(
            lots, 10, 200, datetime(2026, 6, 1, tzinfo=timezone.utc), exemption=1000
        )
        == 0
    )


def test_no_evidence_cash():
    p = dict(capital=300000, cash=300000, holdings=[])
    result = allocate(p, [], [], datetime.now(timezone.utc))
    assert result["cash"] == 300000 and result["trades"] == []


def test_review_empty_blocks_and_cannot_approve(session):
    r = review(session)
    assert r["data"]["status"] == "blocked"
    with pytest.raises(ValueError):
        decision_response(session, r["id"], "approve")
    assert decision_response(session, r["id"], "reject")["data"]["action"] == "reject"


def test_invalid_ohlc(session):
    with pytest.raises(ValueError):
        ingest(
            session,
            [
                dict(
                    kind="price",
                    key="A",
                    data={"close": 1},
                    source="test",
                    event_time=stamp(),
                    published_time=stamp(),
                    effective_time=stamp(),
                )
            ],
        )
