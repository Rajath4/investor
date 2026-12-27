import logging
from datetime import datetime, timedelta
from .config import settings
from .db import append, records, latest, stamp, now, digest, lock_portfolio, watermark_hash
from .portfolio import portfolio
from .quant import universe, regime
from .allocation import allocate
from .market import history
from .policy import active_policy
from .risk import drawdown_state
from .tax import annual_summary

logger = logging.getLogger("maximum_delta")


INPUT_KINDS = (
    "price",
    "fundamental",
    "instrument",
    "ledger",
    "evidence",
    "document",
    "event",
    "corporate_action",
    "research",
    "thesis",
    "thesis_rule",
    "broker_sync",
    "broker_failure",
    "policy",
)


def input_hash(session, cutoff=None):
    return watermark_hash(session, INPUT_KINDS, cutoff=cutoff or stamp())


def review_blockers(session, state, candidates):
    blockers = []
    if state["capital"] is not None and state["capital"] <= 0:
        blockers.append("Positive capital is required before creating an allocation.")
    if not state["initialized"]:
        blockers.append(
            "Confirm actual capital by recording your opening contribution and transactions."
        )
    if state["missing_prices"]:
        blockers.append("Missing prices: " + ", ".join(state["missing_prices"]))
    for holding in state["holdings"]:
        if holding["price_time"] and now() - datetime.fromisoformat(
            holding["price_time"]
        ) > timedelta(hours=settings.max_data_age_hours):
            blockers.append(f"Stale held price: {holding['symbol']}")
    sync = latest(session, "broker_sync")
    failure = latest(session, "broker_failure")
    if settings.groww_access_token and not sync:
        blockers.append("Groww is configured but no successful reconciliation exists.")
    if sync and sync["data"].get("ledger_hash") != digest(
        [r["content_hash"] for r in records(session, "ledger")]
    ):
        blockers.append(
            "Portfolio ledger changed since broker reconciliation; sync again."
        )
    if failure and (not sync or failure["event_time"] > sync["event_time"]):
        blockers.append(
            "Last broker sync failed; reconcile successfully before reviewing."
        )
    if sync and not sync["data"]["reconciled"]:
        blockers.append("Broker and ledger differ; reconcile actual transactions.")
    if sync and now() - datetime.fromisoformat(sync["event_time"]) > timedelta(
        hours=settings.max_data_age_hours
    ):
        blockers.append("Broker reconciliation is stale.")
    if not candidates:
        blockers.append(
            "No market history is available. Import sourced data or connect Groww."
        )
    if candidates and not any(not c["stale"] for c in candidates):
        blockers.append("Market data is stale.")
    return blockers


def review(session, include_research=True):
    lock_portfolio(session)
    from .thesis import ensure_owned_theses

    ensure_owned_theses(session, portfolio(session))
    cutoff = stamp()
    state = portfolio(session, cutoff)
    candidates = universe(session, cutoff)
    policy = active_policy(session, cutoff)
    drawdown = drawdown_state(session, policy)
    blockers = review_blockers(session, state, candidates)
    if include_research and not blockers and settings.ai_providers:
        from .research import research

        owned = {h["symbol"] for h in state["holdings"]}
        finalists = [
            c["symbol"]
            for c in candidates
            if c["eligible"] and c["hunters"] and c["evidence_count"]
        ][: settings.review_research_limit]
        for symbol in sorted(owned | set(finalists)):
            research(session, symbol)
        # Model reservations commit separately. Reacquire portfolio state after research.
        return review(session, include_research=False)
    from pathlib import Path

    source_hash = digest(
        {p.name: p.read_text() for p in sorted(Path(__file__).parent.glob("*.py"))}
    )
    evidence = records(session, "evidence", cutoff=cutoff)
    result = dict(
        status="blocked" if blockers else "reviewed",
        blockers=blockers,
        portfolio_before=state,
        information_cutoff=cutoff,
        candidates_considered=candidates,
        regime=regime(candidates),
        evidence_ids=[e["id"] for e in evidence],
        reproducibility={
            "code_version": "0.1.0",
            "source_hash": source_hash,
            "feature_version": "v1",
            "allocation_version": policy["version"],
            "policy_hash": policy["hash"],
            "risk_budget": drawdown,
            "config_hash": digest(
                settings.model_dump(
                    exclude={
                        "groww_access_token",
                        "ai_providers",
                        "database_url",
                        "data_feeds",
                    }
                )
            ),
            "data_hash": input_hash(session, cutoff),
            "seed": None,
        },
        research=[r for r in records(session, "research", cutoff=cutoff)],
        theses=[r for r in records(session, "thesis", cutoff=cutoff)],
        research_cost=sum(
            r["data"]["cost_usd"]
            for r in records(session, "model_usage", cutoff=cutoff)
        ),
        configuration=settings.model_dump(
            exclude={"groww_access_token", "ai_providers", "database_url", "data_feeds"}
        ),
    )
    result["research_mode"] = "ai_assisted" if settings.ai_providers else "quant_only"
    if not blockers:
        considered = candidates
        if settings.ai_providers:
            latest_research = {r["key"]: r for r in result["research"]}
            covered = {
                key
                for key, r in latest_research.items()
                if r["data"]["status"] == "complete"
                and now() - datetime.fromisoformat(r["event_time"])
                < timedelta(hours=168)
            }
            considered = [c for c in candidates if c["symbol"] in covered]
            result["research_pending"] = [
                c["symbol"]
                for c in candidates
                if c["eligible"] and c["symbol"] not in covered
            ]
        result["policy"] = policy
        result["risk_budget"] = drawdown
        result["allocation"] = allocate(
            state,
            considered,
            evidence,
            now(),
            policy=policy,
            drawdown=drawdown,
        )
        theses = {r["key"]: r for r in result["theses"]}
        for trade in result["allocation"]["trades"]:
            thesis = theses.get(trade["symbol"], {})
            detail = thesis.get("data", {})
            trade["thesis_id"] = thesis.get("id")
            trade["primary_risk"] = next(iter(detail.get("risks", [])), None)
            trade["primary_catalyst"] = next(iter(detail.get("catalysts", [])), None)
            trade["bull_case"] = (detail.get("bull_case") or {}).get("claims", [])
            trade["bear_case"] = (detail.get("bear_case") or {}).get("claims", [])
    record = append(session, "decision", "portfolio", result)
    append(
        session,
        "run",
        "review",
        dict(status=result["status"], decision_id=record["id"], blockers=blockers),
    )
    logger.info(
        "review_finished",
        extra={"decision_id": record["id"], "status": result["status"]},
    )
    return record


def decision_response(session, decision_id, action, note=""):
    lock_portfolio(session)
    decision = next(
        (r for r in records(session, "decision") if r["id"] == decision_id), None
    )
    if not decision:
        raise ValueError("Decision not found")
    if latest(session, "approval", decision_id):
        raise ValueError("This decision already has a recorded response")
    if action not in ("approve", "reject"):
        raise ValueError("Response must be approve or reject")
    if action == "approve":
        if decision["data"]["status"] == "blocked":
            raise ValueError("Blocked reviews cannot be approved")
        allocation = decision["data"].get("allocation") or {}
        if allocation.get("status") == "blocked":
            raise ValueError(
                "Risk-kernel-blocked allocations cannot be approved; run a fresh review"
            )
        if latest(session, "decision")["id"] != decision_id:
            raise ValueError("Superseded decision; run a fresh review")
        if now() - datetime.fromisoformat(decision["event_time"]) > timedelta(hours=24):
            raise ValueError("Decision is older than 24 hours; run a fresh review")
        if digest(portfolio(session)) != digest(decision["data"]["portfolio_before"]):
            raise ValueError("Portfolio changed; run a fresh review")
        if input_hash(session) != decision["data"]["reproducibility"]["data_hash"]:
            raise ValueError(
                "Market, evidence or reconciliation inputs changed; run a fresh review"
            )
        current_config = settings.model_dump(
            exclude={"groww_access_token", "ai_providers", "database_url", "data_feeds"}
        )
        if digest(current_config) != decision["data"]["reproducibility"]["config_hash"]:
            raise ValueError("Review configuration changed; run a fresh review")
        blockers = review_blockers(session, portfolio(session), universe(session))
        if blockers:
            raise ValueError("Approval blocked: " + "; ".join(blockers))
    return append(
        session,
        "approval",
        decision_id,
        dict(
            action=action,
            note=note,
            execution="Manual in Groww. Approval does not execute a trade.",
        ),
    )


def outcomes(session):
    from .corporate_actions import total_return

    result = []
    for decision in records(session, "decision"):
        cutoff = decision["data"]["information_cutoff"]
        for candidate in decision["data"].get("candidates_considered", []):
            symbol = candidate["symbol"]
            past = history(session, symbol, cutoff)
            if not past:
                continue
            base = past[-1]["data"]["close"]
            future = history(session, symbol)
            for days in (1, 7, 30, 90, 180, 365, 1095):
                target = datetime.fromisoformat(cutoff) + timedelta(days=days)
                reached = [
                    r
                    for r in future
                    if datetime.fromisoformat(r["event_time"]) >= target
                ]
                if not reached:
                    continue
                row = reached[0]
                # Only accept a price close to the horizon; don't label years-late observations 1D.
                if datetime.fromisoformat(row["event_time"]) - target > timedelta(
                    days=7
                ):
                    continue
                key = f"{decision['id']}:{symbol}:{days}"
                if latest(session, "outcome", key):
                    continue
                result.append(
                    append(
                        session,
                        "outcome",
                        key,
                        dict(
                            decision_id=decision["id"],
                            symbol=symbol,
                            horizon_days=days,
                            return_value=total_return(
                                session,
                                symbol,
                                past[-1]["event_time"],
                                row["event_time"],
                                base,
                                row["data"]["close"],
                            ),
                            price_id=row["id"],
                            note="Total holding return with sourced splits and cash dividends; no reinvestment or investor tax.",
                        ),
                    )
                )
    return result


def performance(session):
    from .performance import performance as calculate

    result = calculate(session)
    result["outcomes"] = [r["data"] for r in records(session, "outcome")]
    from .benchmarks import comparisons

    result["benchmarks"] = comparisons(session, result["curve"])
    return result


def dashboard(session):
    candidates = universe(session)
    state = portfolio(session)
    decision = latest(session, "decision")
    usage = records(session, "model_usage")
    runs = records(session, "run")
    sync = latest(session, "broker_sync")
    active_blockers = review_blockers(session, state, candidates)
    from .readiness import readiness

    setup = readiness(session, state, candidates, active_blockers)
    from .thesis import evaluate_rules

    from .alerts import build_daily_brief
    from .broker import token_status
    from .backtesting import decision_override_shadow

    policy = active_policy(session)
    drawdown = drawdown_state(session, policy)
    tax = annual_summary(session)
    thesis_checks = evaluate_rules(session, candidates)
    base_alerts = [
        {"title": b, "severity": "warning"}
        for b in active_blockers
        + ([] if decision else ["Run your first portfolio review."])
        + [
            f"{r['symbol']}: {r['label']} ({r['status']})"
            for r in thesis_checks
            if r["status"] != "clear"
        ]
    ]
    result = dict(
        thesis_checks=thesis_checks,
        portfolio=state,
        policy=policy,
        risk_budget=drawdown,
        tax_summary=tax,
        opportunities=candidates,
        regime=regime(candidates),
        decision=decision,
        decisions=records(session, "decision")[::-1],
        approvals=records(session, "approval"),
        alerts=base_alerts,
        freshness={
            k: (latest(session, kind) or {}).get("event_time")
            for k, kind in [
                ("market", "price"),
                ("portfolio", "broker_sync"),
                ("fundamentals", "fundamental"),
                ("research", "research"),
                ("review", "decision"),
            ]
        },
        research_cost=sum(
            r["data"]["cost_usd"] for r in usage if r["event_time"][:7] == stamp()[:7]
        ),
        model_usage=usage[-30:],
        performance=performance(session),
        sync=sync,
        broker_token=token_status(),
        override_shadow=decision_override_shadow(session),
        health={
            "readiness": setup,
            "database": "connected",
            "broker": "configured" if token_status()["configured"] else "not configured",
            "broker_token": token_status(),
            "ai_providers": [p["name"] for p in settings.ai_providers],
            "research_mode": settings.research_mode,
            "scheduler_enabled": settings.scheduler_enabled,
            "review_frequency": settings.review_frequency,
            "runs": runs[-15:],
            "next_review": (
                datetime.fromisoformat(decision["event_time"])
                + timedelta(hours=review_interval(session))
            ).isoformat()
            if decision
            else None,
        },
        initial_capital=settings.initial_capital,
    )
    result["daily_brief"] = build_daily_brief(session, dash=result)
    return result


def review_interval(session):
    frequency = settings.review_frequency.lower()
    if frequency == "auto":
        previous = latest(session, "decision")
        recent = [
            r
            for r in records(session, "event")
            if not previous or r["event_time"] > previous["event_time"]
        ]
        return 24 if recent else 168
    return {
        "daily": 24,
        "weekly": 168,
        "fortnightly": 336,
        "monthly": 720,
        "custom": settings.review_hours,
    }.get(frequency, settings.review_hours)


def tick(session):
    from .research import research
    from .data_refresh import scheduled_refresh

    from .feeds import refresh_feeds

    refresh_feeds(session)
    scheduled_refresh(session)
    lock_portfolio(session)
    from .thesis import monitor

    monitor(session, universe(session))
    handled = {r["key"] for r in records(session, "event_handled")}
    for event in records(session, "event", cutoff=stamp()):
        if event["id"] not in handled:
            attempt = latest(session, "event_attempt", event["id"])
            if attempt and now() - datetime.fromisoformat(
                attempt["event_time"]
            ) < timedelta(hours=1):
                continue
            result = research(session, event["key"])
            append(
                session,
                "event_attempt",
                event["id"],
                {"status": result["data"]["status"]},
            )
            if result["data"]["status"] == "complete":
                append(session, "event_handled", event["id"], {"symbol": event["key"]})
            append(
                session,
                "run",
                "event",
                {"symbol": event["key"], "event_id": event["id"]},
            )
    previous = latest(session, "decision")
    if not previous or now() - datetime.fromisoformat(
        previous["event_time"]
    ) >= timedelta(hours=review_interval(session)):
        review(session)
    outcomes(session)
