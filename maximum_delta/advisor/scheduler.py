"""On-demand & scheduled Advisor v2 automation + native macOS / Telegram notifications.

Designed for an investor who runs the app on demand (not necessarily 24x7):
- While open, background tick checks if the configured Weekly / Bi-Weekly / Monthly / Daily
  review is due and runs once cleanly.
- When reopened after days away, `schedule_status` immediately flags due reviews for 1-click
  or automatic catch-up.
"""

from datetime import datetime, timedelta, timezone
import logging
import platform
import subprocess
import httpx

from ..db import append, latest, now
from .review_engine import run_full_advisor_review
from .settings_store import (
    credentials_health,
    get_advisor_settings,
    resolve_secret,
    schedule_status,
)

logger = logging.getLogger("maximum_delta.advisor.scheduler")


def notify_review_ready(cfg, review_rec: dict):
    """Send quiet, actionable notification only when configured (macOS notification / Telegram)."""
    data = review_rec.get("data") or {}
    actions = data.get("actions") or []
    cio = data.get("cio") or {}
    title = (
        f"Advisor: {len(actions)} Action(s) Recommended"
        if actions
        else "Advisor Review: Hold All Positions"
    )
    subtitle = cio.get("headline") or data.get("verdict_code", "Portfolio reviewed")

    # 1. Native macOS notification (only when actions exist so we never annoy on Hold All)
    if cfg.desktop_notifications and actions and platform.system() == "Darwin":
        safe_title = title.replace('"', "'")[:80]
        safe_sub = subtitle.replace('"', "'")[:140]
        try:
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    f'display notification "{safe_sub}" with title "{safe_title}"',
                ],
                timeout=3,
                check=False,
                capture_output=True,
            )
        except Exception:
            pass

    # 2. Optional Telegram notification
    if cfg.telegram_notifications:
        bot_tok = resolve_secret("TELEGRAM_BOT_TOKEN")
        chat_id = resolve_secret("TELEGRAM_CHAT_ID")
        if bot_tok and chat_id:
            lines = [f"*{title}*", subtitle]
            for a in actions[:5]:
                lines.append(f"• {a.get('action_type')}: {a.get('headline')}")
            try:
                with httpx.Client(timeout=8) as client:
                    client.post(
                        f"https://api.telegram.org/bot{bot_tok}/sendMessage",
                        json={
                            "chat_id": chat_id,
                            "text": "\n".join(lines)[:3500],
                            "disable_web_page_preview": True,
                        },
                    )
            except Exception:
                pass


def advisor_scheduled_tick(session) -> dict | None:
    """Periodic background check; executes scheduled Sync + Review when due."""
    cfg = get_advisor_settings(session)
    if cfg.schedule_cadence == "manual":
        return None

    # Cooldown guard: never retry more than once per hour if an automated attempt recently ran
    last_attempt = latest(session, "run", "advisor_v2_scheduled")
    if last_attempt and (
        now() - datetime.fromisoformat(last_attempt["event_time"]) < timedelta(hours=1)
    ):
        return None

    last_rev = latest(session, "advisor_review", "portfolio")
    # Do not auto-fire on a completely uninitialized empty workspace before the user connects Groww/capital
    from ..portfolio import portfolio

    state = portfolio(session)
    if not state["initialized"] and not credentials_health()["groww_ready"]:
        return None

    sched = schedule_status(cfg, last_rev["event_time"] if last_rev else None)
    if not sched["is_due"]:
        return None

    try:
        rev = run_full_advisor_review(
            session,
            refresh_market=True,
            auto_sync_groww=cfg.auto_sync_before_review,
            trigger="scheduled",
        )
        append(
            session,
            "run",
            "advisor_v2_scheduled",
            {"status": "complete", "review_id": rev["id"], "cadence": cfg.schedule_cadence},
        )
        notify_review_ready(cfg, rev)
        return rev
    except Exception as exc:
        logger.warning("advisor_scheduled_tick_failed err=%s", exc)
        append(
            session,
            "run",
            "advisor_v2_scheduled",
            {"status": "failed", "error_type": type(exc).__name__},
        )
        return None
