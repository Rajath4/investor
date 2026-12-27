"""Persistent UI-editable Advisor v2 settings & schedule state (SQLite/DB backed).

Zero `.env` editing required for daily use; works cleanly with on-demand start/resume.
"""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field
from ..config import settings
from ..models import AppMetaRow

SETTINGS_KEY = "advisor_v2_settings"


class AdvisorSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # Schedule & On-Demand Resume
    schedule_cadence: str = Field(
        default="weekly",
        pattern=r"^(manual|daily|weekly|biweekly|monthly)$",
    )
    schedule_day_of_week: str = Field(default="sun")  # mon..sun
    schedule_hour_ist: int = Field(default=20, ge=0, le=23)
    auto_run_due_on_open: bool = Field(default=False)
    auto_sync_before_review: bool = Field(default=True)
    desktop_notifications: bool = Field(default=True)
    telegram_notifications: bool = Field(default=False)

    # Investment Philosophy (High Risk, Max After-Tax Compounding, Anti-Churn)
    preferred_focus_stocks: int = Field(default=8, ge=1, le=30)
    soft_single_stock_warn_weight: float = Field(default=0.35, ge=0.10, le=1.0)
    max_initial_buy_weight: float = Field(default=0.25, ge=0.05, le=1.0)
    long_term_hurdle_cagr: float = Field(default=0.045, ge=0.0, le=0.25)
    min_deploy_expected_cagr: float = Field(default=0.14, ge=0.0, le=0.50)
    compounding_horizon_years: int = Field(default=3, ge=1, le=10)
    ltcg_cliff_guard_days: int = Field(default=60, ge=0, le=180)
    allow_etfs_and_cash: bool = Field(default=True)

    # Tax & Cost Assumptions (Indian Equity Delivery defaults)
    stcg_rate: float = Field(default=0.20, ge=0.0, le=0.50)
    ltcg_rate: float = Field(default=0.125, ge=0.0, le=0.50)
    cess_rate: float = Field(default=0.04, ge=0.0, le=0.20)
    ltcg_exemption_inr: float = Field(default=125000.0, ge=0.0)

    # Gemini Low-Cost Family AI Configuration
    ai_enabled: bool = Field(default=True)
    gemini_fast_model: str = Field(default="gemini-3.1-flash-lite")
    gemini_deep_model: str = Field(default="gemini-3.1-flash-lite")
    materiality_cache_days: int = Field(default=14, ge=0, le=90)
    materiality_price_move_pct: float = Field(default=0.08, ge=0.01, le=0.50)
    monthly_ai_budget_usd: float = Field(default=5.0, ge=0.0, le=500.0)
    usd_to_inr: float = Field(default=86.0, ge=50.0, le=150.0)

    # Watchlist & Custom Tickers
    watchlist: list[str] = Field(default_factory=list)


CADENCE_HOURS = {
    "manual": None,
    "daily": 24,
    "weekly": 24 * 7,
    "biweekly": 24 * 14,
    "monthly": 24 * 30,
}


def resolve_secret(env_name: str) -> str:
    """Resolve secret from runtime env, OS keyring, or local `.env` without logging it."""
    val = os.environ.get(env_name, "").strip()
    if val:
        return val
    try:
        import keyring

        kr = keyring.get_password("maximum_delta", env_name.lower())
        if kr and kr.strip():
            return kr.strip()
    except Exception:
        pass
    env_file = Path(".env")
    if env_file.exists():
        loaded = dotenv_values(env_file).get(env_name)
        if loaded and loaded.strip():
            return loaded.strip()
    attr_val = getattr(settings, env_name.lower(), "")
    return str(attr_val or "").strip()


def save_secret(env_name: str, secret_value: str):
    """Persist a secret safely to OS keyring or `0o600` `.env` and update runtime env."""
    cleaned = (secret_value or "").strip()
    if not cleaned:
        return
    os.environ[env_name] = cleaned
    if hasattr(settings, env_name.lower()):
        setattr(settings, env_name.lower(), cleaned)
    try:
        import keyring

        keyring.set_password("maximum_delta", env_name.lower(), cleaned)
        return
    except Exception:
        pass
    env_path = Path(".env")
    lines = env_path.read_text().splitlines() if env_path.exists() else []
    replaced = False
    out = []
    for line in lines:
        k = line.split("=", 1)[0].strip() if "=" in line else ""
        if k == env_name:
            out.append(f"{env_name}={cleaned}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"{env_name}={cleaned}")
    env_path.write_text("\n".join(out) + "\n")
    try:
        os.chmod(env_path, 0o600)
    except OSError:
        pass


def get_advisor_settings(session) -> AdvisorSettings:
    row = session.get(AppMetaRow, SETTINGS_KEY)
    if not row or not row.value_json:
        defaults = AdvisorSettings(
            stcg_rate=settings.stcg_rate,
            ltcg_rate=settings.ltcg_rate,
            cess_rate=settings.cess_rate,
            ltcg_exemption_inr=settings.ltcg_exemption_remaining,
        )
        return defaults
    try:
        raw = json.loads(row.value_json)
        # Auto-migrate retired Gemini 2.x defaults to fast live Gemini 3.1 Flash Lite
        for mf in ("gemini_fast_model", "gemini_deep_model"):
            if raw.get(mf) in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"):
                raw[mf] = "gemini-3.1-flash-lite"
        return AdvisorSettings(**raw)
    except Exception:
        return AdvisorSettings()


def update_advisor_settings(session, patch: dict) -> AdvisorSettings:
    current = get_advisor_settings(session).model_dump()
    # Handle optional secret updates cleanly without storing secrets in SQLite JSON.
    for secret_field, env_key in (
        ("gemini_api_key", "GEMINI_API_KEY"),
        ("groww_api_key", "GROWW_API_KEY"),
        ("groww_api_secret", "GROWW_API_SECRET"),
        ("telegram_bot_token", "TELEGRAM_BOT_TOKEN"),
        ("telegram_chat_id", "TELEGRAM_CHAT_ID"),
    ):
        if secret_field in patch and patch[secret_field]:
            save_secret(env_key, str(patch[secret_field]))
        patch.pop(secret_field, None)

    merged = {**current, **{k: v for k, v in patch.items() if v is not None}}
    if "watchlist" in merged and isinstance(merged["watchlist"], list):
        merged["watchlist"] = sorted(
            {
                (s.upper() if ":" in s else f"NSE:{s.upper()}")
                for s in merged["watchlist"]
                if isinstance(s, str) and s.strip()
            }
        )
    validated = AdvisorSettings(**merged)
    ts = datetime.now(timezone.utc)
    row = session.get(AppMetaRow, SETTINGS_KEY)
    payload = json.dumps(validated.model_dump())
    if row:
        row.value_json = payload
        row.updated_at = ts
    else:
        session.add(AppMetaRow(key=SETTINGS_KEY, value_json=payload, updated_at=ts))
    session.flush()
    return validated


def schedule_status(cfg: AdvisorSettings, last_review_iso: str | None, now_dt: datetime | None = None) -> dict:
    """Compute whether a scheduled review is due (ideal for non-24x7 on-demand resume)."""
    now_dt = now_dt or datetime.now(timezone.utc)
    hours = CADENCE_HOURS.get(cfg.schedule_cadence)
    if hours is None:
        return {
            "cadence": "manual",
            "is_due": False,
            "last_review_at": last_review_iso,
            "next_due_at": None,
            "overdue_hours": 0.0,
            "label": "On-demand manual mode",
        }
    if not last_review_iso:
        return {
            "cadence": cfg.schedule_cadence,
            "is_due": True,
            "last_review_at": None,
            "next_due_at": now_dt.isoformat(),
            "overdue_hours": float(hours),
            "label": f"First {cfg.schedule_cadence} review is ready to run",
        }
    try:
        last_dt = datetime.fromisoformat(last_review_iso.replace("Z", "+00:00"))
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=timezone.utc)
    except ValueError:
        last_dt = now_dt - timedelta(hours=hours + 1)
    next_due = last_dt + timedelta(hours=hours)
    diff_hours = (now_dt - next_due).total_seconds() / 3600.0
    is_due = diff_hours >= 0
    return {
        "cadence": cfg.schedule_cadence,
        "is_due": is_due,
        "last_review_at": last_dt.isoformat(),
        "next_due_at": next_due.isoformat(),
        "overdue_hours": round(max(0.0, diff_hours), 1),
        "label": (
            f"Your {cfg.schedule_cadence} review is due"
            if is_due
            else f"Next {cfg.schedule_cadence} review due {next_due.strftime('%d %b %Y')}"
        ),
    }


def credentials_health() -> dict:
    from ..broker import token_status

    tok = token_status()
    has_groww_keys = bool(resolve_secret("GROWW_API_KEY") and resolve_secret("GROWW_API_SECRET"))
    has_gemini = bool(resolve_secret("GEMINI_API_KEY"))
    return {
        "gemini_configured": has_gemini,
        "groww_api_keys_configured": has_groww_keys,
        "groww_token": tok,
        "groww_ready": bool(has_groww_keys or (tok["configured"] and not tok["expired"])),
        "telegram_configured": bool(
            resolve_secret("TELEGRAM_BOT_TOKEN") and resolve_secret("TELEGRAM_CHAT_ID")
        ),
    }
