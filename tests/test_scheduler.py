from maximum_delta.service import tick
from maximum_delta.db import records
from maximum_delta.data_refresh import refresh_market
from maximum_delta.market import ingest


def test_scheduler_does_not_repeat_review(session):
    tick(session)
    tick(session)
    assert len(records(session, "decision")) == 1


def test_refresh_preserves_state_on_provider_failure(session):
    ts = "2024-01-01T00:00:00+00:00"
    ingest(
        session,
        [
            dict(
                kind="instrument",
                key="TEST",
                source="fixture",
                event_time=ts,
                published_time=ts,
                effective_time=ts,
                data=dict(
                    isin="X",
                    symbol="TEST",
                    exchange="NSE",
                    company_name="Test",
                    instrument_type="equity",
                    listing_date="2024-01-01",
                ),
            )
        ],
    )

    class Broken:
        def get_historical_data(self, *args):
            raise RuntimeError("temporary failure")

    result = refresh_market(session, Broken())
    assert result["status"] == "failed"
    assert records(session, "price") == []
    assert records(session, "run")[-1]["data"]["failures"][0]["symbol"] == "TEST"
