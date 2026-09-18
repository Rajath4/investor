import pytest
from maximum_delta.portfolio import add_transaction
from maximum_delta.db import append
from maximum_delta.performance import performance


def tx(session, ref, ts, kind, **kwargs):
    return add_transaction(
        session, dict(reference=ref, timestamp=ts, type=kind, **kwargs)
    )


def test_twrr_removes_contributions(session):
    t1 = "2024-01-01T00:00:00+00:00"
    t2 = "2024-02-01T00:00:00+00:00"
    t3 = "2024-03-01T00:00:00+00:00"
    tx(session, "1", t1, "contribution", amount=1000)
    tx(session, "2", t1, "buy", symbol="A", quantity=10, price=100)
    append(session, "price", "A", dict(close=100), event_time=t1, published_time=t1)
    append(session, "price", "A", dict(close=110), event_time=t2, published_time=t2)
    tx(session, "3", t2, "contribution", amount=1000)
    append(session, "price", "A", dict(close=121), event_time=t3, published_time=t3)
    p = performance(session)
    assert p["twrr"] == pytest.approx(1.1 * (2210 / 2100) - 1)
    assert p["max_drawdown"] == 0


def test_missing_cashflow_boundary_suppresses_twrr(session):
    t1 = "2024-01-01T00:00:00+00:00"
    t2 = "2024-02-01T00:00:00+00:00"
    tx(session, "1", t1, "contribution", amount=1000)
    tx(session, "2", t1, "buy", symbol="A", quantity=10, price=100)
    append(session, "price", "A", dict(close=100), event_time=t1, published_time=t1)
    tx(session, "3", t2, "contribution", amount=1000)
    assert performance(session)["twrr"] is None
