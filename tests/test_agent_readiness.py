import json

import httpx
import pytest
from pydantic import ValidationError

from maximum_delta.config import Settings
from maximum_delta.db import records
from maximum_delta.research import AGENTS, ROLE_INSTRUCTIONS, ModelRouter


def provider(**overrides):
    return {
        "name": "fixture",
        "api_key_env": "TEST_AGENT_KEY",
        "base_url": "https://fixture.invalid",
        "model": "fixture",
        "input_per_million": 1,
        "output_per_million": 1,
        **overrides,
    }


@pytest.mark.parametrize("price", [float("nan"), float("inf"), -1, True, "1"])
def test_invalid_model_prices_rejected(price):
    with pytest.raises(ValidationError):
        Settings(ai_providers=[provider(input_per_million=price)])


@pytest.mark.parametrize(
    "overrides",
    [
        {"model": ""},
        {"base_url": None},
        {"max_context": 0},
        {"max_context": "32000"},
    ],
)
def test_invalid_provider_configuration_rejected(overrides):
    with pytest.raises(ValidationError):
        Settings(ai_providers=[provider(**overrides)])


def test_nonfinite_budget_rejected():
    with pytest.raises(ValidationError):
        Settings(ai_daily_hard_limit=float("inf"))


@pytest.mark.parametrize(
    "usage", [[], {"prompt_tokens": -1}, {"completion_tokens": True}]
)
def test_malformed_provider_metadata_falls_back(session, monkeypatch, usage):
    monkeypatch.setenv("TEST_AGENT_KEY", "fixture-only")
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": json.dumps({"candidate": "TEST"})}}
                ],
                "usage": usage
                if len(calls) == 1
                else {"prompt_tokens": 20, "completion_tokens": 10},
            },
        )

    router = ModelRouter(
        Settings(ai_providers=[provider(), provider(name="fallback")]),
        httpx.MockTransport(handler),
    )
    result = router.run(session, "Bear", {"candidate": "TEST", "evidence": []})
    assert result["status"] == "complete"
    assert len(calls) == 2
    assert [r["data"]["status"] for r in records(session, "model_result")] == [
        "failed",
        "success",
    ]
    assert all(
        ROLE_INSTRUCTIONS["Bear"] in call["messages"][0]["content"] for call in calls
    )


def test_null_optional_usage_is_supported(session, monkeypatch):
    monkeypatch.setenv("TEST_AGENT_KEY", "fixture-only")
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"candidate":"TEST"}'}}],
                "usage": None,
            },
        )
    )
    result = ModelRouter(Settings(ai_providers=[provider()]), transport).run(
        session, "Bull", {"candidate": "TEST", "evidence": []}
    )
    assert result["status"] == "complete"
    assert records(session, "model_usage")[0]["data"]["cost_usd"] > 0


def test_each_specialist_has_distinct_instructions():
    assert len(AGENTS) == 13
    assert len({ROLE_INSTRUCTIONS[agent] for agent in AGENTS}) == 13
