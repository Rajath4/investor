HUNTERS = {
    "Momentum": [("return_60d", 0.08, 1), ("above_ma60", 0.5, 1)],
    "Earnings acceleration": [("eps_acceleration", 0.05, 1)],
    "Growth": [("revenue_growth", 0.15, 1), ("eps_growth", 0.15, 1)],
    "Quality": [("roe", 0.15, 1), ("cash_conversion", 0.8, 1)],
    "Value": [("pe", 15, -1), ("fcf_yield", 0.05, 1)],
    "Turnaround": [("pat_turned_positive", 0.5, 1), ("debt_change", 0, -1)],
    "Catalyst": [("verified_catalyst", 0.5, 1)],
    "Breakout": [("breakout", 0.5, 1), ("volume_expansion", 1.5, 1)],
    "Long-term compounder": [
        ("roe", 0.18, 1),
        ("revenue_growth", 0.12, 1),
        ("cash_conversion", 1, 1),
    ],
    "Asymmetric": [("revenue_acceleration", 0.1, 1), ("debt_equity", 0.5, -1)],
    "Sector rotation": [("sector_relative_strength", 0.05, 1)],
    "ETF opportunity": [("is_etf", 0.5, 1), ("return_60d", 0.05, 1)],
}
