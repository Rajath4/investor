from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://delta:delta@localhost:5432/maximum_delta"
    initial_capital: float = Field(300000, ge=0)
    review_frequency: str = "weekly"
    review_hours: int = Field(168, ge=1)
    scheduler_enabled: bool = True
    max_data_age_hours: int = Field(96, ge=1)
    min_traded_value: float = Field(10000000, ge=0)
    max_participation: float = Field(0.01, gt=0, le=1)
    min_analogues: int = Field(24, ge=10)
    switch_hurdle: float = Field(0.02, ge=0)
    groww_access_token: str = ""
    ai_providers: list[dict] = []
    review_research_limit: int = Field(3, ge=0, le=100)
    ai_daily_hard_limit: float = Field(2, ge=0)
    ai_monthly_soft_limit: float = Field(15, ge=0)
    ai_monthly_hard_limit: float = Field(20, ge=0)
    # Conservative estimates; not a tax filing engine. Rates must be reviewed by user.
    stcg_rate: float = Field(0.20, ge=0, le=1)
    ltcg_rate: float = Field(0.125, ge=0, le=1)
    cess_rate: float = Field(0.04, ge=0, le=1)
    surcharge_rate: float = Field(0, ge=0, le=1)
    ltcg_exemption_remaining: float = 0
    buy_cost_bps: float = Field(20, ge=0, le=10000)
    sell_cost_bps: float = Field(25, ge=0, le=10000)
    slippage_bps: float = Field(10, ge=0, le=10000)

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
        for provider in self.ai_providers:
            if not required.issubset(provider):
                raise ValueError(
                    "AI provider requires identity, endpoint, key environment name and explicit pricing"
                )
            if not provider["base_url"].startswith(("http://", "https://")):
                raise ValueError("AI provider endpoint must be HTTP(S)")
            if min(provider["input_per_million"], provider["output_per_million"]) < 0:
                raise ValueError("AI model prices cannot be negative")
        return self


settings = Settings()
