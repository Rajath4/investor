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

    best_opt = row["best"]
    assert best_opt["buy_qty"] > 0
    assert best_opt["buy_notional_inr"] > 0
    assert best_opt["keep_terminal_inr"] > 0
    assert best_opt["swap_terminal_inr"] > 0
    assert isinstance(row["alternatives"], list)
    assert len(row["alternatives"]) >= 1
    assert all(best_opt["net_edge_inr"] >= a["net_edge_inr"] for a in row["alternatives"])
