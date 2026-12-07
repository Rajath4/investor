"""Secret-free local setup checks. Configuration is not connection verification."""

import os
from dotenv import dotenv_values
from .agent_roles import AGENTS
from .config import settings
from .db import records, latest, stamp


def readiness(session, state, candidates, blockers, config=settings):
    local = dotenv_values(".env")
    providers = []
    covered = set()
    for provider in config.ai_providers:
        has_key = bool(
            os.environ.get(provider["api_key_env"])
            or local.get(provider["api_key_env"])
        )
        tiers = provider.get("tiers", [1, 2, 3])
        if has_key:
            covered.update(tiers)
        providers.append(
            {
                "name": provider["name"],
                "model": provider["model"],
                "protocol": provider.get("protocol", "compatible"),
                "key_present": has_key,
                "tiers": tiers,
            }
        )
    checks = []

    def add(key, label, passed, action):
        checks.append(
            {
                "key": key,
                "label": label,
                "status": "ready" if passed else "action_required",
                "action": action,
            }
        )

    add(
        "capital",
        "Actual capital and holdings",
        state["initialized"] and (state["capital"] or 0) > 0,
        "Record actual contributions and dated transactions, including fees and tax lots, in Portfolio.",
    )
    add(
        "instruments",
        "Security master",
        bool(records(session, "instrument")),
        "Import canonical security metadata before importing prices or documents.",
    )
    add(
        "market",
        "Fresh market history",
        any(c["eligible"] for c in candidates),
        "Import sourced daily bars or refresh Groww history; check liquidity and freshness.",
    )
    add(
        "evidence",
        "Source evidence",
        bool(records(session, "evidence", cutoff=stamp())),
        "Import verified source evidence or upload a company document; extracted text alone is not a verified claim.",
    )
    sync = latest(session, "broker_sync")
    add(
        "reconciliation",
        "Broker reconciliation"
        if config.groww_access_token
        else "Manual portfolio mode",
        not config.groww_access_token
        or bool(
            sync
            and sync["data"]["reconciled"]
            and not any("broker" in b.lower() or "groww" in b.lower() for b in blockers)
        ),
        "Use Sync Groww and resolve reported differences using actual transactions.",
    )
    add(
        "models",
        "AI providers for all research tiers",
        {1, 2, 3}.issubset(covered),
        "Set AI_PROVIDERS and its referenced keys in the local .env file, covering tiers 1, 2 and 3; restart the API.",
    )
    add(
        "budget",
        "AI budget",
        config.ai_daily_hard_limit > 0 and config.ai_monthly_hard_limit > 0,
        "Set a positive daily and monthly AI budget in .env.",
    )
    add(
        "scheduler",
        "Scheduled monitoring",
        config.scheduler_enabled,
        "Enable SCHEDULER_ENABLED and keep the API running.",
    )
    enabled = config.enabled_agents if config.enabled_agents is not None else AGENTS
    latest_research = {
        r["key"]: r for r in records(session, "research", cutoff=stamp())
    }
    missing_theses = [
        h["symbol"]
        for h in state["holdings"]
        if latest_research.get(h["symbol"], {}).get("data", {}).get("status")
        != "complete"
    ]
    return {
        "review_ready": not blockers,
        "ai_configured": {1, 2, 3}.issubset(covered),
        "research_verified": any(
            r["data"]["status"] == "complete" for r in latest_research.values()
        ),
        "checks": checks,
        "blockers": blockers,
        "providers": providers,
        "enabled_agents": enabled,
        "holdings_needing_research": missing_theses,
        "note": "Ready checks confirm local inputs, not investment performance or a live provider connection. No network requests are made by this checklist.",
    }
