import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as directory:
    os.environ["DATABASE_URL"] = "sqlite:///" + directory + "/e2e.db"
    os.environ["SCHEDULER_ENABLED"] = "false"
    import uvicorn

    uvicorn.run("apps.api.main:app", host="127.0.0.1", port=8000)
