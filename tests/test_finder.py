from datetime import datetime, timedelta, timezone
import numpy as np

from maximum_delta.advisor.market_finder import build_swap_report, run_market_scan
from maximum_delta.advisor.outlook import build_outlook, compute_vol_stats, outlook_row
from maximum_delta.advisor.settings_store import AdvisorSettings


def _closes(n=400, drift=0.0008, vol=0.012, seed=1, start=100.0):
    rng = np.random.default_rng(seed)
    rets = rng.normal(drift, vol, n)
    return list(start * np.exp(np.cumsum(rets)))


def test_outlook_ranges_are_ordered_and_widen_with_horizon():
    stats = compute_vol_stats(_closes())
    out = build_outlook(stats, 0.18, position_value=100000)
    rows = {r["key"]: r for r in out["rows"]}
    assert list(rows) == ["1M", "3M", "6M", "1Y", "3Y"]
    for r in rows.values():
        assert r["bear"] < r["base"] < r["bull"]
        assert 0 < r["prob_gain"] < 1
        assert r["bear_inr"] < r["base_inr"] < r["bull_inr"]
    assert (rows["3Y"]["bull"] - rows["3Y"]["bear"]) > (rows["1M"]["bull"] - rows["1M"]["bear"])
    # 3Y likely return tracks the stated CAGR
    assert abs(rows["3Y"]["base"] - ((1.18) ** 3 - 1)) < 0.01


def test_outlook_handles_missing_history():
    out = build_outlook({}, 0.12)
    assert out["limited_history"] is True
    assert all(r["bear"] < r["bull"] for r in out["rows"])
    assert outlook_row(out, "1Y") is not None


def _fake_universe(n=30):
    rows = []
    for i in range(n):
        sym = f"NSE:T{i:02d}"
        rows.append(
            {
                "symbol": sym,
                "trading_symbol": f"T{i:02d}",
                "company_name": f"Test Co {i}",
                "sector": f"Sector{i % 6}",
                "instrument_type": "equity",
                "equity_tax_qualified": True,
            }
        )
    return rows


def _fake_chart(sym):
    i = int(sym.split("T")[-1])
    closes = _closes(n=400, drift=-0.001 + i * 0.00012, seed=i + 5)
    today = datetime.now(timezone.utc)
    bars = []
    for k, c in enumerate(closes):
        d = today - timedelta(days=len(closes) - 1 - k)
        bars.append(
            {
                "ts": d.isoformat(),
                "date": d.strftime("%Y-%m-%d"),
                "open": c,
                "high": c * 1.01,
                "low": c * 0.99,
                "close": c,
                "volume": 800000.0,
            }
        )
    return {"symbol": sym, "bars": bars, "long_name": f"Test Co {i}"}


def _fake_fund(sym):
    i = int(sym.split("T")[-1])
    return {
        "ratios": {
            "roce": 0.12 + i * 0.006,
            "roe": 0.11 + i * 0.006,
            "eps_growth": -0.05 + i * 0.015,
            "revenue_growth": 0.02 + i * 0.012,
            "cash_conversion": 0.9,
            "debt_equity": 0.3,
            "pe": 18 + i,
        }
    }


def test_market_scan_produces_picks_and_swap_report(session):
    cfg = AdvisorSettings()
    run = run_market_scan(
        session,
        cfg,
        held_symbols=[],
        universe_loader=_fake_universe,
        fetch_chart=_fake_chart,
        fetch_fund=_fake_fund,
        fetch_news=lambda sym, name: [],
        fetch_macro=lambda: {"fetched_at": "2026-12-27T00:00:00+00:00", "buckets": {}, "headlines": []},
    )
    assert run["scanned_ok"] >= 25
    for h in ("3M", "6M", "1Y", "3Y"):
        picks = run["picks"][h]
        assert picks, h
        assert len(picks) <= 8
        assert all(p["horizon_bear"] < p["horizon_base"] < p["horizon_bull"] for p in picks)
        assert all(p["forensic"]["ruin_risk"] != "high" for p in picks)
        assert picks[0]["score"] >= picks[-1]["score"]

    old = (datetime.now(timezone.utc) - timedelta(days=500)).isoformat()
    weak_outlook = build_outlook(compute_vol_stats(_closes(seed=99, drift=0.0)), 0.02, position_value=50000)

    def holding(status):
        return {
            "symbol": "NSE:HELD",
            "trading_symbol": "HELD",
            "company_name": "Held Co",
            "quantity": 100,
            "current_price": 500.0,
            "market_value": 50000.0,
            "thesis_status": status,
            "forensic": {"ruin_risk": "low"},
            "ltcg": {"badge": "100% LTCG"},
            "outlook": weak_outlook,
            "lots": [{"quantity": 100, "price": 400.0, "date": old, "lot_id": "l1"}],
        }

    broken = build_swap_report(
        holdings=[holding("broken")], cash=80000.0, capital=130000.0, run=run, tax_summary={}, cfg=cfg
    )
    row = broken["1Y"]["rows"][0]
    assert row["verdict"] == "SWAP"
    assert row["best"]["friction_inr"] > 0
    assert broken["1Y"]["cash"]["verdict"] in ("DEPLOY", "WAIT")

    fine = build_swap_report(
        holdings=[holding("strong")], cash=0.0, capital=50000.0, run=run, tax_summary={}, cfg=cfg
    )
    assert fine["3M"]["rows"][0]["verdict"] in ("KEEP", "SWAP", "WAIT_THEN_SWAP")
    assert fine["3M"]["cash"] is None

    # Strategy metadata & STCG (3M/6M) vs LTCG (1Y/3Y) exit tax labels on every horizon
    assert broken["3M"]["strategy"]["exit_tax"] == "STCG"
    assert broken["6M"]["strategy"]["exit_tax"] == "STCG"
    assert broken["1Y"]["strategy"]["exit_tax"] == "LTCG"
    assert broken["3Y"]["strategy"]["exit_tax"] == "LTCG"
    assert broken["3M"]["exit_tax_type"] == "STCG"
    assert broken["3Y"]["exit_tax_type"] == "LTCG"
    assert broken["3M"]["strategy"]["name"] != broken["3Y"]["strategy"]["name"]

    # Older saved scan lacking "3Y" picks gets valid 3Y picks synthesized cleanly
    from maximum_delta.advisor.market_finder import ensure_all_horizon_picks

    legacy_run = {
        **run,
        "picks": {k: v for k, v in run["picks"].items() if k in ("3M", "6M", "1Y")},
    }
    assert "3Y" not in legacy_run["picks"]
    upgraded = ensure_all_horizon_picks(legacy_run)
    assert upgraded["picks"]["3Y"]
    assert all(p["horizon"] == "3Y" for p in upgraded["picks"]["3Y"])

    # Market pulse, risk/valuation pick metrics, swap ticket sizing & alternatives
    pulse = run["market_pulse"]
    assert pulse["regime"] in ("Bullish", "Mixed", "Weak")
    assert 0.0 <= pulse["breadth_above_ma200_pct"] <= 1.0
    assert isinstance(pulse["leading_sectors"], list)

    sample_pick = run["picks"]["1Y"][0]
    assert "max_drawdown" in sample_pick
    assert "pe" in sample_pick

    # Funnel trace & per-pick score_breakdown audit fields
    ft = run["funnel_trace"]
    assert ft["universe_total"] >= ft["passed_liquidity_gate"] >= 25
    assert isinstance(ft["rejected_counts"], dict)
    assert "1Y" in ft["by_horizon"]
    assert ft["by_horizon"]["1Y"]["selected_count"] == len(run["picks"]["1Y"])
    sb = sample_pick["score_breakdown"]
    assert sb["rank"] == 1
    assert sb["final_score"] == sample_pick["score"]
    for key in ("base_rank", "sharpe_rank", "quant_rank", "pre_rank", "weights"):
        assert key in sb

    best_opt = row["best"]
    assert best_opt["buy_qty"] > 0
    assert best_opt["buy_notional_inr"] > 0
    assert best_opt["keep_terminal_inr"] > 0
    assert best_opt["swap_terminal_inr"] > 0
    assert isinstance(row["alternatives"], list)
    assert len(row["alternatives"]) >= 1
    assert all(best_opt["net_edge_inr"] >= a["net_edge_inr"] for a in row["alternatives"])


def test_finder_focus_horizon_and_ai_reverify(session, monkeypatch):
    import json
    import httpx
    from maximum_delta.advisor.market_finder import reverify_market_scan_ai

    monkeypatch.setenv("GEMINI_API_KEY", "test-finder-key")
    cfg = AdvisorSettings(investment_horizon="6M")
    run = run_market_scan(
        session,
        cfg,
        held_symbols=[],
        focus_horizon="6M",
        universe_loader=_fake_universe,
        fetch_chart=_fake_chart,
        fetch_fund=_fake_fund,
        fetch_news=lambda sym, name: [{"title": f"{name} bagged Rs 500 Cr defence order under PLI scheme", "url": "https://example.com/news", "pub_date": "2026-12-26"}],
        fetch_macro=lambda: {
            "fetched_at": "2026-12-27T00:00:00+00:00",
            "buckets": {},
            "headlines": [{"bucket": "policy", "title": "India expands PLI incentives for defence and EMS exports", "url": "https://example.com/policy", "pub_date": "2026-12-26"}],
        },
    )
    assert run["focus_horizon"] == "6M"
    pick0 = run["picks"]["6M"][0]["trading_symbol"]
    pick1 = run["picks"]["6M"][1]["trading_symbol"]

    seen = []

    def _mock_gemini(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        seen.append((str(request.url), body))
        fake = {
            "headline": "High-conviction 6M momentum leaders",
            "summary": "Focused on accelerating earnings and clean balance sheets.",
            "swap_verdict": f"Swap weak holdings into {pick0} after tax.",
            "by_horizon": {"3M": "Momentum led.", "6M": f"{pick0} leads.", "1Y": "GARP led.", "3Y": "ROCE led."},
            "vetted_picks": [
                {
                    "trading_symbol": pick0,
                    "ai_verdict": "Top Buy",
                    "ai_conviction": 8.9,
                    "ai_thesis": "Strong earnings acceleration with clean cash flows.",
                    "key_risk": "Short-term pullback",
                },
                {
                    "trading_symbol": pick1,
                    "ai_verdict": "Avoid Trap",
                    "ai_conviction": 4.2,
                    "ai_thesis": "Extended multiple after sharp run-up.",
                    "key_risk": "Valuation compression",
                },
            ],
            "cautions": ["Mind STCG tax on sub-1Y exits."],
        }
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": json.dumps(fake)}]}}],
                "usageMetadata": {"promptTokenCount": 400, "candidatesTokenCount": 180},
            },
        )

    updated = reverify_market_scan_ai(
        session,
        cfg,
        focus_horizon="6M",
        model_override="gemini-3.1-pro-preview",
        thinking_level_override="high",
        holdings_summary=[{"symbol": "NSE:HELD", "market_value_inr": 50000, "thesis_status": "broken"}],
        fetch_news=lambda sym, name: [{"title": f"{name} wins export contract and expands capex plant", "url": "https://example.com/n2", "pub_date": "2026-12-27"}],
        fetch_macro=lambda: {
            "fetched_at": "2026-12-27T00:00:00+00:00",
            "buckets": {},
            "headlines": [{"bucket": "trade", "title": "India signs trade deal cutting tariffs for EMS exports", "url": "https://example.com/trade", "pub_date": "2026-12-27"}],
        },
        transport=httpx.MockTransport(_mock_gemini),
    )
    assert "gemini-3.1-pro-preview" in seen[0][0]
    assert seen[0][1]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "HIGH"}
    assert updated["memo"]["model_used"] == "gemini-3.1-pro-preview"
    assert updated["memo"]["thinking_level"] == "high"
    assert pick0 in updated["memo"]["swap_verdict"]

    p_map = {p["trading_symbol"]: p for p in updated["picks"]["6M"]}
    assert p_map[pick0]["ai_verdict"] == "Top Buy"
    assert p_map[pick0]["ai_conviction"] == 8.9
    assert p_map[pick1]["ai_verdict"] == "Avoid Trap"
    assert p_map[pick1]["key_risk"] == "Valuation compression"

    # Verify Swap Report excludes Avoid Trap and puts Top Buy first
    from maximum_delta.advisor.outlook import build_outlook, compute_vol_stats
    sw = build_swap_report(
        holdings=[
            {
                "symbol": "NSE:HELD",
                "trading_symbol": "HELD",
                "company_name": "Held Co",
                "quantity": 100,
                "current_price": 500.0,
                "market_value": 50000.0,
                "cost_basis": 40000.0,
                "thesis_status": "broken",
                "forensic": {"ruin_risk": "low"},
                "ltcg": {"badge": "100% LTCG"},
                "outlook": build_outlook(compute_vol_stats(_closes(seed=99, drift=0.0)), 0.02, position_value=50000),
                "lots": [{"quantity": 100, "price": 400.0, "date": (datetime.now(timezone.utc) - timedelta(days=500)).isoformat(), "lot_id": "l1"}],
            }
        ],
        cash=0.0,
        capital=50000.0,
        run=updated,
        tax_summary={},
        cfg=cfg,
    )
    assert sw["6M"]["rows"][0]["best"]["trading_symbol"] == pick0
    assert all(a["trading_symbol"] != pick1 for a in sw["6M"]["rows"][0]["alternatives"])
    assert any(t["trading_symbol"] == pick1 for t in sw["6M"]["rows"][0]["excluded_traps"])
    assert sw["6M"]["rows"][0]["evaluated_count"] >= 2
    # Verify news/policy catalysts flowed into the prompt & saved picks
    sent_payload = json.loads(seen[0][1]["contents"][0]["parts"][0]["text"])
    assert sent_payload["india_macro_policy_trade_news"][0]["bucket"] == "trade"
    assert "Order Win" in p_map[pick0]["catalyst_tags"] or "Trade / Export" in p_map[pick0]["catalyst_tags"]
    assert p_map[pick0]["recent_news"][0]["url"] == "https://example.com/n2"


def test_classify_catalyst_tags():
    from maximum_delta.advisor.market_data import classify_catalyst_tags

    tags = classify_catalyst_tags([
        {"title": "ABC bagged Rs 1,200 Cr railway order under government PLI scheme"},
        {"title": "Company receives USFDA approval for export facility expansion"},
    ])
    assert "Order Win" in tags
    assert "Policy / PLI" in tags
    assert "Trade / Export" in tags

    risk_tags = classify_catalyst_tags([{"title": "SEBI imposes penalty and launches probe"}])
    assert risk_tags == ["Risk Alert"]
