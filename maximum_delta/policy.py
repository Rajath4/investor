from pydantic import BaseModel, ConfigDict, Field, model_validator
from .db import append, digest, latest, lock_portfolio


class Sleeve(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    target: float = Field(ge=0, le=1)
    min: float = Field(ge=0, le=1)
    max: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def ordered(self):
        if not self.min <= self.target <= self.max:
            raise ValueError("Sleeve requires min <= target <= max")
        return self


def default_sleeves():
    return {
        "high_growth_leaders": dict(target=0.55, min=0.40, max=0.65),
        "emerging_mid_small": dict(target=0.30, min=0.25, max=0.40),
        "event_special": dict(target=0.10, min=0.00, max=0.15),
        "cash": dict(target=0.05, min=0.00, max=0.15),
    }


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    version: str = Field("aggressive-v1", min_length=1, max_length=40)
    objective: str = Field("maximum_net_after_tax_return", min_length=1)
    benchmark: str = Field("NIFTY500TRI", min_length=1)
    risk_reference: str = Field("NIFTYMIDCAP150TRI", min_length=1)
    drawdown_budget: float = Field(0.25, ge=0.10, le=0.30)
    drawdown_hard_limit: float = Field(0.30, ge=0.10, le=0.30)
    drawdown_review: float = Field(0.10, ge=0, le=0.30)
    drawdown_reduce: float = Field(0.20, ge=0, le=0.30)
    equity_min: float = Field(0.80, ge=0, le=1)
    equity_max: float = Field(1.00, ge=0, le=1)
    cash_target: float = Field(0.05, ge=0, le=0.20)
    max_position: float = Field(0.15, gt=0, le=0.25)
    max_sector: float = Field(0.35, gt=0, le=1)
    max_theme: float = Field(0.40, gt=0, le=1)
    max_small_cap: float = Field(0.40, gt=0, le=1)
    min_positions: int = Field(8, ge=1, le=50)
    max_positions: int = Field(15, ge=1, le=50)
    min_position: float = Field(0.02, ge=0, le=0.15)
    target_volatility: float = Field(0.27, gt=0, le=1)
    volatility_floor: float = Field(0.25, gt=0, le=1)
    volatility_ceiling: float = Field(0.30, gt=0, le=1)
    max_participation: float = Field(0.10, gt=0, le=1)
    max_turnover: float = Field(1.50, gt=0, le=5)
    switch_hurdle: float = Field(0.02, ge=0)
    risk_aversion: float = Field(0.05, ge=0, le=5)
    uncertainty_penalty: float = Field(0.10, ge=0, le=5)
    sleeve_penalty: float = Field(0.05, ge=0, le=5)
    cash_penalty: float = Field(0.20, ge=0, le=5)
    sleeves: dict[str, Sleeve] = Field(
        default_factory=default_sleeves, validate_default=True
    )
    autonomy: str = Field("L1", pattern=r"^L[0-4]$")
    allowed_assets: list[str] = Field(default_factory=lambda: ["equity", "etf"])
    allow_leverage: bool = False
    allow_derivatives: bool = False

    @model_validator(mode="after")
    def coherent(self):
        if self.equity_min > self.equity_max:
            raise ValueError("equity_min must not exceed equity_max")
        if not self.drawdown_review < self.drawdown_reduce <= self.drawdown_hard_limit:
            raise ValueError("Drawdown thresholds must be review < reduce <= hard limit")
        if not self.drawdown_review <= self.drawdown_budget <= self.drawdown_hard_limit:
            raise ValueError("Drawdown budget must sit between review and hard limit")
        if not 1 - self.equity_max <= self.cash_target <= 1 - self.equity_min:
            raise ValueError("cash_target must fit the equity range")
        if self.min_positions > self.max_positions:
            raise ValueError("min_positions must not exceed max_positions")
        if not self.volatility_floor <= self.target_volatility <= self.volatility_ceiling:
            raise ValueError("Volatility target must sit inside its band")
        total = sum(s.target for s in self.sleeves.values())
        if abs(total - 1) > 1e-6:
            raise ValueError("Sleeve targets must sum to one")
        if "cash" not in self.sleeves:
            raise ValueError("Cash sleeve is required")
        if abs(self.sleeves["cash"].target - self.cash_target) > 1e-9:
            raise ValueError("Cash sleeve target must equal cash_target")
        if any(asset not in {"equity", "etf"} for asset in self.allowed_assets):
            raise ValueError("Only equity and ETF assets are supported")
        if not self.allowed_assets:
            raise ValueError("At least one asset class is required")
        if self.allow_leverage or self.allow_derivatives:
            raise ValueError("Leverage and derivatives require a separate mandate")
        return self


def policy_dict(policy):
    return policy.model_dump() if isinstance(policy, Policy) else Policy(**policy).model_dump()


def active_policy(session, cutoff=None):
    row = latest(session, "policy", "active", cutoff)
    if not row:
        policy = Policy()
        data = policy.model_dump()
        return {**data, "source": "default", "record_id": None, "hash": digest(data)}
    policy = Policy(**row["data"])
    return {
        **policy.model_dump(),
        "source": row["source"],
        "record_id": row["id"],
        "hash": row["content_hash"],
    }


def set_policy(session, data, source="User policy update"):
    lock_portfolio(session)
    policy = Policy(**data)
    record = append(session, "policy", "active", policy.model_dump(), source)
    return {
        **policy.model_dump(),
        "source": record["source"],
        "record_id": record["id"],
        "hash": record["content_hash"],
    }
