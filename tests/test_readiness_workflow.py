import base64
import json
from datetime import timedelta

import httpx
import pytest

from maximum_delta.config import Settings
from maximum_delta.db import append, records, stamp
from maximum_delta.documents import import_document, search_documents
from maximum_delta.research import ModelRouter, research, chat
from maximum_delta.thesis import monitor
from maximum_delta.backtesting import backtest
from maximum_delta.evaluation import shadows, confidence_report
from maximum_delta.quant import universe
from test_integration import seed
from test_agent_readiness import provider


def test_readiness_does_not_expose_keys(session, monkeypatch):
    monkeypatch.setenv("TEST_AGENT_KEY", "never-display-this-key")
    from maximum_delta.readiness import readiness
    from maximum_delta.portfolio import portfolio

    config = Settings(ai_providers=[provider(tiers=[1])])
    result = readiness(session, portfolio(session), [], ["missing history"], config)
    assert not result["review_ready"]
    assert not result["ai_configured"]
    assert result["providers"][0]["key_present"]
    assert "never-display-this-key" not in json.dumps(result)


@pytest.mark.parametrize("protocol", ["anthropic", "gemini"])
def test_native_provider_protocol(session, monkeypatch, protocol):
    monkeypatch.setenv("TEST_AGENT_KEY", "fixture")
    calls = []

    def handler(request):
        calls.append(request)
        body = json.loads(request.content)
        text = json.dumps({"candidate": "TEST", "unknowns": ["Insufficient evidence"]})
        if protocol == "anthropic":
            assert request.headers["x-api-key"] == "fixture"
            assert "system" in body and body["max_tokens"] == 2000
            return httpx.Response(
                200,
                json={
                    "content": [{"type": "text", "text": text}],
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": 10, "output_tokens": 10},
                },
            )
        assert request.headers["x-goog-api-key"] == "fixture"
        assert "systemInstruction" in body
        assert "fixture" not in str(request.url).split("?")[-1] or "?" not in str(
            request.url
        )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"finishReason": "STOP", "content": {"parts": [{"text": text}]}}
                ],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 10},
            },
        )

    config = Settings(ai_providers=[provider(protocol=protocol, tiers=[2])])
    router = ModelRouter(config, httpx.MockTransport(handler))
    assert (
        router.run(session, "Triage", {"candidate": "TEST"}, 1)["status"]
        == "unavailable"
    )
    assert calls == []
    assert (
        router.run(session, "Fundamental", {"candidate": "TEST"}, 2)["status"]
        == "complete"
    )


def test_document_upload_search_and_dedup(session, tmp_path, monkeypatch):
    seed(session, 5)
    monkeypatch.setattr("maximum_delta.documents.ARCHIVE", tmp_path / "archive")
    raw = b"<html><script>secret script</script><p>Auditor identifies a debt covenant breach.</p></html>"
    kwargs = dict(
        symbol="TEST",
        filename="../../report.html",
        content_base64=base64.b64encode(raw).decode(),
        source="https://example.invalid/filing",
        published_time=stamp(),
        title="Annual report",
    )
    first = import_document(session, **kwargs)
    second = import_document(session, **kwargs)
    assert first["id"] == second["id"]
    assert len(records(session, "document")) == 1
    hit = search_documents(session, "covenant", "TEST")[0]
    assert hit["document_id"] == first["id"] and hit["page"] == 1
    assert "secret script" not in hit["text"]
    assert (tmp_path / "archive" / first["original_sha256"]).read_bytes() == raw
    assert len(list((tmp_path / "archive").iterdir())) == 1


def test_document_rejects_bad_input_without_persisting(session, tmp_path, monkeypatch):
    seed(session, 5)
    monkeypatch.setattr("maximum_delta.documents.ARCHIVE", tmp_path / "archive")
    with pytest.raises(ValueError, match="encoding"):
        import_document(session, "TEST", "report.txt", "%%%!", "source", stamp())
    assert not records(session, "document")


def test_numeric_thesis_condition_triggers_once_and_rearms(session):
    append(
        session,
        "thesis_rule",
        "TEST",
        {
            "rules": [
                {
                    "label": "Debt too high",
                    "feature": "debt_equity",
                    "operator": "gt",
                    "threshold": 1,
                }
            ]
        },
    )
    candidate = {
        "symbol": "TEST",
        "stale": False,
        "data_timestamp": stamp(),
        "features": {"debt_equity": 2},
    }
    assert monitor(session, [candidate])[0]["status"] == "triggered"
    monitor(session, [candidate])
    assert len(records(session, "event")) == 1
    candidate["features"]["debt_equity"] = 0.5
    monitor(session, [candidate])
    candidate["features"]["debt_equity"] = 2
    monitor(session, [candidate])
    assert len(records(session, "event")) == 2
    candidate["stale"] = True
    assert monitor(session, [candidate])[0]["status"] == "unknown"


def test_hunter_backtest_excludes_future_fundamental(session):
    start = seed(session, 100)
    later = start + timedelta(days=90)
    append(
        session,
        "fundamental",
        "TEST",
        {
            "period_end": start.date().isoformat(),
            "revenue_growth": 0.3,
            "eps_growth": 0.3,
        },
        event_time=stamp(start),
        published_time=stamp(later),
    )
    result = backtest(
        session,
        start,
        start + timedelta(days=99),
        lookback=20,
        frequency=5,
        strategy="hunter:Growth",
    )["data"]
    assert result["trades"]
    assert all(trade["date"] > stamp(later) for trade in result["trades"])


def test_strict_universe_excludes_later_ingested_history(session):
    start = seed(session, 100)
    assert universe(session, start + timedelta(days=99))
    assert universe(session, start + timedelta(days=99), strict=True) == []


def test_shadows_report_missing_inputs_instead_of_substituting(session):
    start = seed(session, 80)
    result = shadows(session, start, start + timedelta(days=79))["data"]
    unavailable = {row["strategy"] for row in result["not_available"]}
    assert {"maximum_delta", "benchmark", "previous_portfolio"}.issubset(unavailable)
    assert {"quant_only", "momentum", "fundamental", "equal_weight"}.issubset(
        result["metrics"]
    )


def test_chat_matches_exchange_ticker_alias(session):
    seed(session, 5)
    # Existing short key is matched by company name as well as exact ticker.
    result = chat(session, "Compare Synthetic test fixture")
    assert "TEST" in result["answer"]
    assert "not currently held" in result["answer"]


def test_calibration_excludes_same_symbol_overlapping_windows(session):
    start = seed(session, 5)
    for day in (0, 1):
        decision = append(
            session,
            "decision",
            "portfolio",
            {
                "information_cutoff": stamp(start + timedelta(days=day)),
                "research": [
                    {
                        "key": "TEST",
                        "data": {
                            "status": "complete",
                            "analyses": [
                                {
                                    "result": {
                                        "claims": [
                                            {"direction": "bullish", "confidence": 0.8}
                                        ]
                                    }
                                }
                            ],
                        },
                    }
                ],
            },
            event_time=stamp(start + timedelta(days=day)),
        )
        append(
            session,
            "outcome",
            decision["id"],
            {
                "decision_id": decision["id"],
                "symbol": "TEST",
                "horizon_days": 30,
                "return_value": 0.1,
            },
        )
    result = confidence_report(session)
    assert result["buckets"][0]["observations"] == 1
    assert result["buckets"][0]["status"] == "insufficient_observations"


def test_configured_feed_import_is_atomic_and_scheduled(session):
    from maximum_delta.feeds import refresh_feeds

    ts = stamp()
    row = {
        "kind": "benchmark",
        "key": "NIFTY50TRI",
        "source": "fixture",
        "event_time": ts,
        "published_time": ts,
        "effective_time": ts,
        "data": {
            "open": 100,
            "high": 100,
            "low": 100,
            "close": 100,
            "volume": 0,
            "is_total_return": True,
        },
    }
    config = Settings(
        data_feeds=[
            {
                "name": "fixture",
                "url": "https://fixture.invalid/feed",
                "interval_hours": 24,
            }
        ]
    )
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            200, json={"rows": [row, {**row, "data": {**row["data"], "close": -1}}]}
        )

    result = refresh_feeds(session, config, httpx.MockTransport(handler))
    assert result["status"] == "failed"
    assert not records(session, "benchmark")
    assert refresh_feeds(session, config, httpx.MockTransport(handler))["feeds"] == []
    assert len(calls) == 1
    result = refresh_feeds(
        session,
        config,
        httpx.MockTransport(lambda request: httpx.Response(200, json={"rows": [row]})),
        force=True,
    )
    assert result["status"] == "complete"
    assert len(records(session, "benchmark")) == 1


def test_pdf_extraction_retains_page_trace(session, tmp_path, monkeypatch):
    from io import BytesIO
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

    seed(session, 5)
    monkeypatch.setattr("maximum_delta.documents.ARCHIVE", tmp_path / "pdfs")
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): writer._add_object(font)}
            )
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 50 700 Td (Audited revenue increased.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    result = import_document(
        session,
        "TEST",
        "annual.pdf",
        base64.b64encode(output.getvalue()).decode(),
        "fixture",
        stamp(),
    )
    assert result["pages"] == 1
    hit = search_documents(session, "revenue", "TEST")[0]
    assert hit["page"] == 1 and "Audited revenue" in hit["text"]


def test_complete_research_to_approval_pipeline_with_mock_provider(
    session, monkeypatch
):
    from maximum_delta.portfolio import add_transaction
    from maximum_delta.service import review, decision_response
    from maximum_delta.agent_roles import AGENTS

    seed(session)
    monkeypatch.setenv("TEST_AGENT_KEY", "fixture")
    calls = []

    def handler(request):
        body = json.loads(request.content)
        payload = json.loads(body["messages"][1]["content"])
        calls.append(payload["agent"])
        content = {
            "candidate": payload["candidate"],
            "claims": [
                {
                    "claim": "Fixture-only sourced observation",
                    "direction": "bearish" if payload["agent"] == "Bear" else "bullish",
                    "confidence": 0.7,
                    "evidence_ids": [payload["evidence"][0]["id"]],
                    "time_horizon": "1 month",
                }
            ],
            "risks": ["Fixture risk"],
            "unknowns": ["Future returns"],
        }
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(content)}}]}
        )

    router = ModelRouter(
        Settings(ai_providers=[provider()], research_mode="full"),
        httpx.MockTransport(handler),
    )
    result = research(session, "TEST", router)
    assert result["data"]["status"] == "complete"
    assert calls == ["Triage"] + AGENTS
    assert research(session, "TEST", router)["id"] == result["id"]
    assert len(calls) == 14
    thesis = records(session, "thesis")[-1]["data"]
    assert thesis["bull_case"]["claims"][0]["direction"] == "bullish"
    assert thesis["bear_case"]["claims"][0]["direction"] == "bearish"
    add_transaction(
        session,
        {
            "reference": "capital",
            "type": "contribution",
            "timestamp": stamp(),
            "amount": 300000,
        },
    )
    decision = review(session, include_research=False)
    assert decision["data"]["status"] == "reviewed"
    assert (
        decision_response(session, decision["id"], "approve")["data"]["action"]
        == "approve"
    )
    assert len(records(session, "ledger")) == 1


def test_candles_normalize_exchange_time_and_reject_unfinished_bar():
    from datetime import datetime, timezone
    from maximum_delta.data_refresh import candle_rows

    # 03:45 UTC and 09:15 IST refer to the same session.
    rows = candle_rows(
        "TEST",
        {"candles": [["2025-01-02T03:45:00+00:00", 100, 101, 99, 100, 1000]]},
        datetime(2025, 1, 2, 11, tzinfo=timezone.utc),
    )
    assert rows[0]["event_time"] == "2025-01-02T10:30:00+00:00"
    assert not candle_rows(
        "TEST",
        {"candles": [["2025-01-02T09:15:00", 100, 101, 99, 100, 1000]]},
        datetime(2025, 1, 2, 9, tzinfo=timezone.utc),
    )
