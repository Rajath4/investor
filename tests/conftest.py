import pytest
from maximum_delta.db import database, migrate


@pytest.fixture
def session(tmp_path):
    engine, factory = database("sqlite:///" + str(tmp_path / "test.db"))
    migrate(engine)
    with factory() as session:
        yield session
    engine.dispose()
