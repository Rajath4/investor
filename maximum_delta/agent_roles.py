ROLE_INSTRUCTIONS = {
    "Triage": "Assess whether supplied evidence supports further research; abstain if it does not.",
    "Fundamental": "Examine profitability, cash generation, leverage and financial durability.",
    "Earnings": "Examine earnings changes, revenue and margin drivers, and earnings quality.",
    "Industry": "Examine industry structure, competition and sector demand.",
    "Management": "Examine management execution, capital allocation and governance.",
    "Catalyst": "Identify evidenced catalysts, timing and dependencies; distinguish confirmed events from speculation.",
    "Valuation": "Assess valuation using supplied financial facts and comparisons; disclose missing inputs.",
    "Momentum/Technical": "Examine supplied price, volume and trend evidence without inventing indicators.",
    "Ownership/Flow": "Examine ownership changes and capital flows using supplied disclosures.",
    "Forensic": "Look for accounting inconsistencies, cash/earnings divergence and governance warning signs.",
    "News/Event": "Assess source dates, event materiality and whether news changes the thesis.",
    "Regulatory": "Assess evidenced regulatory developments and company exposure; disclose uncertainty.",
    "Bull": "Construct the strongest evidence-supported investment case and state its assumptions and counter-evidence.",
    "Bear": "Actively falsify the investment thesis, prioritizing downside evidence and failure conditions.",
}
AGENTS = [role for role in ROLE_INSTRUCTIONS if role != "Triage"]
