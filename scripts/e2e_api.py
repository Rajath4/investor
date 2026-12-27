import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as directory:
    os.environ["DATABASE_URL"] = "sqlite:///" + directory + "/e2e.db"
    os.environ["DOCUMENT_ARCHIVE"] = directory + "/documents"
    os.environ["SCHEDULER_ENABLED"] = "false"
    os.environ["GROWW_ACCESS_TOKEN"] = ""
    os.environ["GROWW_API_KEY"] = ""
    os.environ["GROWW_API_SECRET"] = ""
    os.environ["GEMINI_API_KEY"] = ""
    os.environ["ADVISOR_DISABLE_AI"] = "1"
    os.environ["AI_PROVIDERS"] = "[]"
    os.environ["DATA_FEEDS"] = "[]"
    os.environ["WEB_ORIGIN"] = "http://127.0.0.1:3101"
    import uvicorn

    uvicorn.run("apps.api.main:app", host="127.0.0.1", port=8101)
