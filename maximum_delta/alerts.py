"""Local Daily Brief generator and optional free Telegram webhook notifier."""

import httpx
from .broker import token_status
from .config import settings
from .db import append, latest, stamp


def build_daily_brief(session, dash: dict | None = None) -> dict:
    """Generate a concise 1-minute plain-English brief with zero LLM spend."""
    if dash is None:
        from .service import dashboard

        dash = dashboard(session)

    items = []
    # 1. Drawdown governor status
    rb = dash.get("risk_budget") or {}
    gov = rb.get("governor") or {}
    if gov.get("level") and gov["level"] != "normal":
        items.append(
            {
                "severity": "critical" if gov["level"] == "de-risk" else "warning",
                "category": "drawdown",
                "title": f"Drawdown governor in {gov['level'].upper()} mode",
                "detail": gov.get("reason", ""),
                "link": "/",
            }
        )

    # 2. Groww token status
    tok = token_status()
    if tok["configured"] and tok.get("expired"):
        items.append(
            {
                "severity": "warning",
                "category": "broker",
                "title": "Groww access token expired",
                "detail": "Refresh your daily token in Settings to resume live sync.",
                "link": "/settings",
            }
        )
    elif tok["configured"] and tok.get("remaining_minutes") is not None and tok["remaining_minutes"] < 120:
        items.append(
            {
                "severity": "info",
                "category": "broker",
                "title": f"Groww token expires in {tok['remaining_minutes']} min",
                "detail": "Plan a quick refresh before your next sync.",
                "link": "/settings",
            }
        )

    # 3. Upcoming LTCG unlocks (within 30 days)
    tax = dash.get("tax_summary") or {}
    unlocks = [u for u in tax.get("upcoming_ltcg", []) if u.get("days_to_ltcg", 999) <= 30]
    for u in unlocks[:5]:
        items.append(
            {
                "severity": "info",
                "category": "tax",
                "title": f"{u['symbol']} lot unlocks LTCG in {u['days_to_ltcg']}d",
                "detail": f"Waiting saves est. ₹{u['tax_savings_if_wait']:,.0f} vs selling today.",
                "link": "/portfolio?tab=tax",
            }
        )

    # 4. Thesis rule breaches
    for check in dash.get("thesis_checks", []):
        if check.get("status") != "clear":
            items.append(
                {
                    "severity": "warning",
                    "category": "thesis",
                    "title": f"{check['symbol']}: {check['label']} ({check['status']})",
                    "detail": f"Current value triggered rule {check.get('operator')} {check.get('threshold')}.",
                    "link": f"/securities/{check['symbol']}",
                }
            )

    # 5. Active blockers
    for alert in dash.get("alerts", []):
        if alert.get("title") not in {i["title"] for i in items}:
            items.append(
                {
                    "severity": alert.get("severity", "info"),
                    "category": "data",
                    "title": alert["title"],
                    "detail": "",
                    "link": "/settings",
                }
            )

    brief = {
        "generated_at": stamp(),
        "headline": (
            f"{len(items)} item(s) need attention today."
            if items
            else "All clear — portfolio, data, and risk budget look healthy."
        ),
        "items": items[:20],
        "capital": (dash.get("portfolio") or {}).get("capital"),
        "drawdown": rb.get("drawdown"),
        "governor_level": gov.get("level", "normal"),
    }
    return brief


def send_telegram_brief(brief: dict) -> dict:
    """Optionally send the Daily Brief via free Telegram Bot API."""
    token = settings.telegram_bot_token
    chat_id = settings.telegram_chat_id
    if not token or not chat_id:
        return {"sent": False, "reason": "Telegram not configured"}
    lines = [f"Maximum Delta — {brief['headline']}"]
    for item in brief["items"][:8]:
        icon = {"critical": "🚨", "warning": "⚠️", "info": "ℹ️"}.get(item["severity"], "•")
        lines.append(f"{icon} {item['title']}" + (f" — {item['detail']}" if item["detail"] else ""))
    text = "\n".join(lines)[:3900]
    try:
        with httpx.Client(timeout=10) as client:
            resp = client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
            )
            resp.raise_for_status()
        return {"sent": True}
    except httpx.HTTPError as exc:
        return {"sent": False, "reason": type(exc).__name__}


def record_daily_brief(session, send_external: bool = False) -> dict:
    brief = build_daily_brief(session)
    if send_external:
        brief["telegram"] = send_telegram_brief(brief)
    return append(session, "daily_brief", "portfolio", brief, source="Local Daily Brief")


def latest_brief(session) -> dict | None:
    return latest(session, "daily_brief", "portfolio")
