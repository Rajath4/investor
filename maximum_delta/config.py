import math

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", allow_inf_nan=False
    )
    database_url: str = "sqlite:///./data/advisor.db"
    require_postgres: bool = False
    web_origin: str = "http://localhost:3000"
    allowed_hosts: str = "localhost,127.0.0.1,testserver"
    initial_capital: float = Field(300000, ge=0)
    review_frequency: str = "weekly"
    review_hours: int = Field(168, ge=1)
    scheduler_enabled: bool = True
    max_data_age_hours: int = Field(96, ge=1)
    min_traded_value: float = Field(10000000, ge=0)
    max_participation: float = Field(0.10, gt=0, le=1)
    min_analogues: int = Field(24, ge=10)
    switch_hurdle: float = Field(0.02, ge=0)
    groww_access_token: str = ""
    groww_token_expires_at: str = ""
    groww_api_key: str = ""
    groww_api_secret: str = ""
    gemini_api_key: str = ""
    ai_providers: list[dict] = []
    data_feeds: list[dict] = []
    enabled_agents: list[str] | None = None
    enabled_hunters: list[str] | None = None
    research_mode: str = "lite"
    review_research_limit: int = Field(3, ge=0, le=100)
    ai_daily_hard_limit: float = Field(2, ge=0)
    ai_monthly_soft_limit: float = Field(15, ge=0)
    ai_monthly_hard_limit: float = Field(20, ge=0)
    # Conservative estimates; not a tax filing engine. Rates must be reviewed by user.
    stcg_rate: float = Field(0.20, ge=0, le=1)
    ltcg_rate: float = Field(0.125, ge=0, le=1)
    cess_rate: float = Field(0.04, ge=0, le=1)
    surcharge_rate: float = Field(0, ge=0, le=1)
    ltcg_exemption_remaining: float = Field(125000, ge=0)
    # Groww equity delivery fee model (user-editable).
    fee_model: str = "groww_delivery"
    buy_cost_bps: float = Field(20, ge=0, le=10000)
    sell_cost_bps: float = Field(25, ge=0, le=10000)
    slippage_bps: float = Field(10, ge=0, le=10000)
    brokerage_rate: float = Field(0.001, ge=0, le=0.05)
    brokerage_cap_inr: float = Field(20.0, ge=0)
    stt_rate: float = Field(0.001, ge=0, le=0.05)
    stamp_duty_buy_rate: float = Field(0.00015, ge=0, le=0.05)
    exchange_charge_rate: float = Field(0.0000297, ge=0, le=0.05)
    sebi_fee_rate: float = Field(0.000001, ge=0, le=0.05)
    gst_rate: float = Field(0.18, ge=0, le=0.5)
    dp_charge_per_sell_isin: float = Field(16.5, ge=0)
    # Optional free Telegram Daily Brief hook (off by default).
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    @model_validator(mode="after")
    def validate_providers(self):
        required = {
            "name",
            "base_url",
            "api_key_env",
            "model",
            "input_per_million",
            "output_per_million",
        }
        from .agent_roles import AGENTS
        from .hunter_rules import HUNTERS

        if self.enabled_hunters is not None and (
            not set(self.enabled_hunters).issubset(HUNTERS)
            or len(set(self.enabled_hunters)) != len(self.enabled_hunters)
        ):
            raise ValueError("Enabled hunters must be unique known hunter names")

        if self.enabled_agents is not None:
            if not self.enabled_agents or not set(self.enabled_agents).issubset(AGENTS):
                raise ValueError("Enabled agents must name existing research roles")
            if not {"Bull", "Bear"}.issubset(self.enabled_agents):
                raise ValueError(
                    "Bull and Bear are required for independent thesis challenge"
                )
            if len(set(self.enabled_agents)) != len(self.enabled_agents):
                raise ValueError("Enabled agents must be unique")
        feed_names = set()
        for feed in self.data_feeds:
            if (
                not isinstance(feed.get("name"), str)
                or not feed["name"].strip()
                or len(feed["name"]) > 100
                or feed["name"] in feed_names
            ):
                raise ValueError(
                    "Data feeds require unique nonempty names of at most 100 characters"
                )
            feed_names.add(feed["name"])
            if not isinstance(feed.get("url"), str) or not feed["url"].startswith(
                ("http://", "https://")
            ):
                raise ValueError("Data feed requires an HTTP(S) URL")
            interval = feed.get("interval_hours", 24)
            if (
                type(interval) not in (int, float)
                or not math.isfinite(interval)
                or interval < 1
            ):
                raise ValueError("Data feed interval must be at least one hour")
            if "api_key_env" in feed and (
                not isinstance(feed["api_key_env"], str) or not feed["api_key_env"]
            ):
                raise ValueError(
                    "Data feed key environment name must be a nonempty string"
                )
        for provider in self.ai_providers:
            if provider.get("protocol", "compatible") not in (
                "compatible",
                "anthropic",
                "gemini",
            ):
                raise ValueError("Unknown model provider protocol")
            tiers = provider.get("tiers", [1, 2, 3])
            if (
                not isinstance(tiers, list)
                or not tiers
                or any(type(t) is not int or t not in (1, 2, 3) for t in tiers)
            ):
                raise ValueError("Provider tiers must be a list drawn from 1, 2, 3")
            if not required.issubset(provider):
                raise ValueError(
                    "AI provider requires identity, endpoint, key environment name and explicit pricing"
                )
            for field in ("name", "base_url", "api_key_env", "model"):
                if not isinstance(provider[field], str) or not provider[field].strip():
                    raise ValueError(
                        "AI provider identity and connection fields must be nonempty strings"
                    )
            if not provider["base_url"].startswith(("http://", "https://")):
                raise ValueError("AI provider endpoint must be HTTP(S)")
            for field in ("input_per_million", "output_per_million"):
                value = provider[field]
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or value < 0
                ):
                    raise ValueError(
                        "AI model prices must be finite nonnegative numbers"
                    )
            context_limit = provider.get("max_context", 32000)
            if type(context_limit) is not int or context_limit <= 0:
                raise ValueError("AI provider max_context must be a positive integer")
        return self


settings = Settings()
