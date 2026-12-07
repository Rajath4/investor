"""Scheduled source-traceable imports from user-configured structured data feeds."""

import json
import os
from datetime import datetime, timedelta
import httpx
from dotenv import dotenv_values
from .config import settings
from .db import append, latest, now
from .market import ingest


def refresh_feeds(session, config=settings, transport=None, force=False):
    results = []
    local = dotenv_values(".env")
    for feed in config.data_feeds:
        previous = latest(session, "run", "feed:" + feed["name"])
        if (
            not force
            and previous
            and now() - datetime.fromisoformat(previous["event_time"])
            < timedelta(
                hours=1
                if previous["data"].get("status") == "failed"
                else feed.get("interval_hours", 24)
            )
        ):
            continue
        try:
            headers = {}
            if feed.get("api_key_env"):
                key = os.environ.get(feed["api_key_env"]) or local.get(
                    feed["api_key_env"]
                )
                if not key:
                    raise ValueError("Missing data feed key")
                headers["Authorization"] = "Bearer " + key
            with httpx.Client(timeout=30, transport=transport) as client:
                with client.stream("GET", feed["url"], headers=headers) as response:
                    response.raise_for_status()
                    chunks, size = [], 0
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > 10_000_000:
                            raise ValueError("Data feed exceeds 10 MB")
                        chunks.append(chunk)
            payload = json.loads(b"".join(chunks))
            rows = payload["rows"] if isinstance(payload, dict) else payload
            if not isinstance(rows, list):
                raise ValueError("Data feed must return a rows array")
            # Reuse the API's strict import contract without coupling this module to FastAPI.
            from .imports import ImportRow

            parsed = [
                ImportRow.model_validate(row).model_dump(mode="json") for row in rows
            ]
            imported = ingest(session, parsed) if parsed else []
            outcome = {
                "name": feed["name"],
                "status": "complete",
                "imported_or_cached": len(imported),
            }
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            # Never persist response bodies, authentication headers or credential-bearing URLs.
            outcome = {
                "name": feed["name"],
                "status": "failed",
                "error_type": type(exc).__name__,
            }
        append(session, "run", "feed:" + feed["name"], outcome)
        results.append(outcome)
    return {
        "feeds": results,
        "status": "failed"
        if any(r["status"] == "failed" for r in results)
        else "complete",
    }
