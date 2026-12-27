import os

# Tests must never inherit the user's live account or paid model configuration.
os.environ["GROWW_ACCESS_TOKEN"] = ""
os.environ["AI_PROVIDERS"] = "[]"
os.environ["DATA_FEEDS"] = "[]"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["ADVISOR_DISABLE_AI"] = "1"

import pytest
from maximum_delta.db import database, migrate


@pytest.fixture
def session(tmp_path):
    engine, factory = database("sqlite:///" + str(tmp_path / "test.db"))
    migrate(engine)
    with factory() as session:
        yield session
    engine.dispose()
