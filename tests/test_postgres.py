import os
from uuid import uuid4
import pytest
from sqlalchemy import text
from maximum_delta.db import database, migrate, append, lock_portfolio


@pytest.mark.skipif(
    not os.environ.get("TEST_POSTGRES_URL"),
    reason="Set TEST_POSTGRES_URL for local PostgreSQL smoke test",
)
def test_postgres_transaction_and_immutability():
    engine, factory = database(os.environ["TEST_POSTGRES_URL"])
    migrate(engine)
    with factory() as session:
        lock_portfolio(session)
        row = append(session, "test_rollback", str(uuid4()), {"test_only": True})
        with pytest.raises(Exception):
            with session.begin_nested():
                session.execute(
                    text("UPDATE records SET source=:source WHERE id=:id"),
                    {"source": "mutated", "id": row["id"]},
                )
        session.rollback()
    engine.dispose()
