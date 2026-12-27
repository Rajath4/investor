"""One small, cheap Gemini call that turns the finder's picks into a plain-English summary."""

import json
from pydantic import BaseModel, Field

from .committee import call_gemini_json
from .settings_store import AdvisorSettings


class FinderMemo(BaseModel):
    headline: str
    summary: str
    by_horizon: dict[str, str] = Field(default_factory=dict)
    cautions: list[str] = Field(default_factory=list)


def make_memo_fn(cfg: AdvisorSettings, transport=None):
    def memo_fn(session, picks: dict):
        compact = {
            h: [
                {
                    "stock": p["trading_symbol"],
                    "sector": p["sector"],
                    "likely_return": p["horizon_base"],
                    "worst": p["horizon_bear"],
                    "best": p["horizon_bull"],
                    "why": p["why_now"],
                    "valuation": p["reverse_dcf"]["label"],
                }
                for p in lst[:5]
            ]
            for h, lst in picks.items()
        }
        system = (
            "You are an Indian equity advisor writing a short market note for a long-term, high-conviction "
            "investor who dislikes churn. Using ONLY the supplied picks, give a one-line headline, a 2-3 sentence "
            "plain-English summary, a `by_horizon` dict with 1 crisp sentence each for '3M', '6M', '1Y', and '3Y', "
            f"and up to 3 short cautions. User's active calculation window: {cfg.investment_horizon}. "
            "Never promise returns. Return JSON matching: " + json.dumps(FinderMemo.model_json_schema())
        )
        raw, meta = call_gemini_json(
            session,
            preferred_model=cfg.gemini_fast_model,
            task_label="FinderMemo",
            target_key="market",
            system_prompt=system,
            user_payload=compact,
            cfg=cfg,
            transport=transport,
        )
        cost_inr = round(float(meta.get("cost_usd") or 0.0) * cfg.usd_to_inr, 3)
        if raw:
            try:
                memo = FinderMemo.model_validate(raw).model_dump()
                memo["mode"] = "gemini"
                return memo, cost_inr
            except Exception:
                pass
        top = picks.get(cfg.investment_horizon) or picks.get("1Y") or picks.get("6M") or picks.get("3M") or []
        names = ", ".join(p["trading_symbol"] for p in top[:3]) or "none"
        by_horizon = {}
        for hk, hlabel in (("3M", "3-month"), ("6M", "6-month"), ("1Y", "1-year"), ("3Y", "3-year")):
            hlst = picks.get(hk) or []
            if hlst:
                lead = ", ".join(p["trading_symbol"] for p in hlst[:3])
                by_horizon[hk] = f"Top {hlabel} ideas led by {lead}."
        return (
            {
                "headline": "Top ideas ranked by expected return and risk",
                "summary": f"Highest-ranked ideas for your {cfg.investment_horizon} window: {names}. Open any idea for its full outlook.",
                "by_horizon": by_horizon,
                "cautions": ["Ranges are statistical estimates, not promises."],
                "mode": "local",
            },
            0.0,
        )

    return memo_fn
