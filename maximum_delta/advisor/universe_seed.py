"""Curated unrestricted Indian Opportunity Universe (Equities across Large/Mid/Small + ETFs + Cash).

Also provides collision-safe instrument registration for any Groww holding or user-added ticker.
"""

import hashlib
from ..db import append, latest, records, stamp

# Curated high-liquidity NSE universe spanning fast compounders, mid/small leaders,
# turnarounds, and strategic ETFs (Gold, Silver, Nasdaq, Nifty, Midcap, Liquid cash).
DEFAULT_UNIVERSE: list[dict] = [
    # High-Growth Compounders & Emerging Leaders
    {"symbol": "TRENT", "name": "Trent Ltd", "sector": "Consumer Retail", "segment": "large", "type": "equity"},
    {"symbol": "DIXON", "name": "Dixon Technologies (India) Ltd", "sector": "Electronics EMS", "segment": "mid", "type": "equity"},
    {"symbol": "POLYCAB", "name": "Polycab India Ltd", "sector": "Cables & Electricals", "segment": "mid", "type": "equity"},
    {"symbol": "KEI", "name": "KEI Industries Ltd", "sector": "Cables & Electricals", "segment": "mid", "type": "equity"},
    {"symbol": "KAYNES", "name": "Kaynes Technology India Ltd", "sector": "Electronics EMS", "segment": "small", "type": "equity"},
    {"symbol": "PERSISTENT", "name": "Persistent Systems Ltd", "sector": "IT Services", "segment": "mid", "type": "equity"},
    {"symbol": "COFORGE", "name": "Coforge Ltd", "sector": "IT Services", "segment": "mid", "type": "equity"},
    {"symbol": "KPITTECH", "name": "KPIT Technologies Ltd", "sector": "Auto Tech & ER&D", "segment": "mid", "type": "equity"},
    {"symbol": "NEWGEN", "name": "Newgen Software Technologies Ltd", "sector": "Enterprise Software", "segment": "small", "type": "equity"},
    {"symbol": "NETWEB", "name": "Netweb Technologies India Ltd", "sector": "AI & Computing Systems", "segment": "small", "type": "equity"},
    {"symbol": "CDSL", "name": "Central Depository Services (India) Ltd", "sector": "Capital Markets", "segment": "mid", "type": "equity"},
    {"symbol": "BSE", "name": "BSE Ltd", "sector": "Capital Markets", "segment": "mid", "type": "equity"},
    {"symbol": "MCX", "name": "Multi Commodity Exchange of India Ltd", "sector": "Capital Markets", "segment": "mid", "type": "equity"},
    {"symbol": "CAMS", "name": "Computer Age Management Services Ltd", "sector": "Capital Markets", "segment": "mid", "type": "equity"},
    {"symbol": "ANGELONE", "name": "Angel One Ltd", "sector": "Capital Markets", "segment": "small", "type": "equity"},
    {"symbol": "CHOLAFIN", "name": "Cholamandalam Investment & Finance", "sector": "NBFC & Lending", "segment": "large", "type": "equity"},
    {"symbol": "BAJFINANCE", "name": "Bajaj Finance Ltd", "sector": "NBFC & Lending", "segment": "large", "type": "equity"},
    {"symbol": "MAXHEALTH", "name": "Max Healthcare Institute Ltd", "sector": "Healthcare", "segment": "large", "type": "equity"},
    {"symbol": "NH", "name": "Narayana Hrudayalaya Ltd", "sector": "Healthcare", "segment": "mid", "type": "equity"},
    {"symbol": "SUNPHARMA", "name": "Sun Pharmaceutical Industries Ltd", "sector": "Pharma", "segment": "large", "type": "equity"},
    {"symbol": "DIVISLAB", "name": "Divi's Laboratories Ltd", "sector": "Pharma", "segment": "large", "type": "equity"},
    {"symbol": "JBCHEPHARM", "name": "J.B. Chemicals & Pharmaceuticals Ltd", "sector": "Pharma", "segment": "mid", "type": "equity"},
    {"symbol": "HAL", "name": "Hindustan Aeronautics Ltd", "sector": "Defence & Aerospace", "segment": "large", "type": "equity"},
    {"symbol": "BEL", "name": "Bharat Electronics Ltd", "sector": "Defence & Aerospace", "segment": "large", "type": "equity"},
    {"symbol": "SOLARINDS", "name": "Solar Industries India Ltd", "sector": "Defence & Explosives", "segment": "mid", "type": "equity"},
    {"symbol": "CGPOWER", "name": "CG Power and Industrial Solutions Ltd", "sector": "Capital Goods", "segment": "large", "type": "equity"},
    {"symbol": "CUMMINSIND", "name": "Cummins India Ltd", "sector": "Capital Goods", "segment": "mid", "type": "equity"},
    {"symbol": "ABB", "name": "ABB India Ltd", "sector": "Capital Goods", "segment": "large", "type": "equity"},
    {"symbol": "APARINDS", "name": "Apar Industries Ltd", "sector": "Power & Conductors", "segment": "mid", "type": "equity"},
    {"symbol": "ELECON", "name": "Elecon Engineering Company Ltd", "sector": "Capital Goods", "segment": "small", "type": "equity"},
    {"symbol": "GRAVITA", "name": "Gravita India Ltd", "sector": "Recycling & Metals", "segment": "small", "type": "equity"},
    {"symbol": "SUZLON", "name": "Suzlon Energy Ltd", "sector": "Renewable Energy", "segment": "mid", "type": "equity"},
    {"symbol": "VBL", "name": "Varun Beverages Ltd", "sector": "Consumer Beverages", "segment": "large", "type": "equity"},
    {"symbol": "INDHOTEL", "name": "The Indian Hotels Company Ltd", "sector": "Hospitality", "segment": "large", "type": "equity"},
    {"symbol": "PRESTIGE", "name": "Prestige Estates Projects Ltd", "sector": "Real Estate", "segment": "mid", "type": "equity"},
    {"symbol": "PGEL", "name": "PG Electroplast Ltd", "sector": "Electronics EMS", "segment": "small", "type": "equity"},
    # Core Liquid Large-Cap Leaders
    {"symbol": "ICICIBANK", "name": "ICICI Bank Ltd", "sector": "Banking", "segment": "large", "type": "equity"},
    {"symbol": "HDFCBANK", "name": "HDFC Bank Ltd", "sector": "Banking", "segment": "large", "type": "equity"},
    {"symbol": "SBIN", "name": "State Bank of India", "sector": "Banking", "segment": "large", "type": "equity"},
    {"symbol": "BHARTIARTL", "name": "Bharti Airtel Ltd", "sector": "Telecom", "segment": "large", "type": "equity"},
    {"symbol": "M&M", "name": "Mahindra & Mahindra Ltd", "sector": "Automobiles", "segment": "large", "type": "equity"},
    {"symbol": "TATAMOTORS", "name": "Tata Motors Ltd", "sector": "Automobiles", "segment": "large", "type": "equity"},
    {"symbol": "RELIANCE", "name": "Reliance Industries Ltd", "sector": "Energy & Retail", "segment": "large", "type": "equity"},
    {"symbol": "LT", "name": "Larsen & Toubro Ltd", "sector": "Infrastructure & EPC", "segment": "large", "type": "equity"},
    {"symbol": "TITAN", "name": "Titan Company Ltd", "sector": "Consumer Retail", "segment": "large", "type": "equity"},
    {"symbol": "INFY", "name": "Infosys Ltd", "sector": "IT Services", "segment": "large", "type": "equity"},
    {"symbol": "HCLTECH", "name": "HCL Technologies Ltd", "sector": "IT Services", "segment": "large", "type": "equity"},
    {"symbol": "NTPC", "name": "NTPC Ltd", "sector": "Power Utilities", "segment": "large", "type": "equity"},
    # Strategic ETFs & Cash-Yield Vehicles (Unrestricted Max-Return / Regime Rotation)
    {"symbol": "MON100", "name": "Motilal Oswal Nasdaq 100 ETF", "sector": "Global Tech ETF", "segment": "etf", "type": "etf", "equity_tax": False},
    {"symbol": "GOLDBEES", "name": "Nippon India ETF Gold BeES", "sector": "Precious Metals ETF", "segment": "etf", "type": "etf", "equity_tax": False},
    {"symbol": "SILVERBEES", "name": "Nippon India Silver ETF", "sector": "Precious Metals ETF", "segment": "etf", "type": "etf", "equity_tax": False},
    {"symbol": "NIFTYBEES", "name": "Nippon India ETF Nifty 50 BeES", "sector": "Broad Market ETF", "segment": "etf", "type": "etf", "equity_tax": True},
    {"symbol": "JUNIORBEES", "name": "Nippon India ETF Nifty Next 50 BeES", "sector": "Large Growth ETF", "segment": "etf", "type": "etf", "equity_tax": True},
    {"symbol": "MID150BEES", "name": "Nippon India ETF Nifty Midcap 150", "sector": "Midcap Growth ETF", "segment": "etf", "type": "etf", "equity_tax": True},
    {"symbol": "CPSEETF", "name": "CPSE ETF", "sector": "PSU & Energy ETF", "segment": "etf", "type": "etf", "equity_tax": True},
    {"symbol": "BANKBEES", "name": "Nippon India ETF Bank BeES", "sector": "Sector ETF", "segment": "etf", "type": "etf", "equity_tax": True},
    {"symbol": "LIQUIDBEES", "name": "Nippon India ETF Liquid BeES (Cash Yield)", "sector": "Cash Equivalent ETF", "segment": "etf", "type": "etf", "equity_tax": False},
]

SEED_BY_SYMBOL = {item["symbol"]: item for item in DEFAULT_UNIVERSE}


def synthetic_isin(exchange: str, symbol: str) -> str:
    """Deterministic placeholder ISIN when a public feed omits ISIN (upgraded on Groww sync)."""
    h = hashlib.sha1(f"{exchange}:{symbol}".encode()).hexdigest()[:9].upper()
    return f"INE{h}"


def canonical_key(symbol_or_key: str, default_exchange: str = "NSE") -> str:
    cleaned = (symbol_or_key or "").strip().upper()
    if ":" in cleaned:
        ex, sym = cleaned.split(":", 1)
        ex = ex if ex in ("NSE", "BSE") else default_exchange
        return f"{ex}:{sym.strip()}"
    return f"{default_exchange}:{cleaned}"


def ensure_instrument(
    session,
    symbol_or_key: str,
    *,
    isin: str | None = None,
    company_name: str | None = None,
    sector: str | None = None,
    segment: str | None = None,
    instrument_type: str | None = None,
    equity_tax_qualified: bool | None = None,
    market_cap: float | None = None,
    source: str = "Advisor Universe",
) -> str:
    """Idempotently register or enrich an instrument without ISIN/key collisions."""
    canon = canonical_key(symbol_or_key)
    exchange, trading_sym = canon.split(":", 1)
    seed = SEED_BY_SYMBOL.get(trading_sym, {})

    existing_all = records(session, "instrument")
    by_isin = {
        r["data"].get("isin", "").upper(): r
        for r in existing_all
        if r["data"].get("isin")
    }
    if isin and isin.upper() in by_isin:
        matched = by_isin[isin.upper()]
        return matched["key"]

    current = latest(session, "instrument", canon)
    cur_data = current["data"] if current else {}

    resolved_isin = (
        (isin or "").strip().upper()
        or cur_data.get("isin")
        or synthetic_isin(exchange, trading_sym)
    )
    # Guard against accidental synthetic ISIN collision with a different key.
    if resolved_isin in by_isin and by_isin[resolved_isin]["key"] != canon:
        resolved_isin = synthetic_isin(exchange, trading_sym + "_ALT")

    resolved_type = instrument_type or cur_data.get("instrument_type") or seed.get("type", "equity")
    resolved_eq_tax = (
        equity_tax_qualified
        if equity_tax_qualified is not None
        else cur_data.get(
            "equity_tax_qualified",
            seed.get("equity_tax", resolved_type == "equity"),
        )
    )
    resolved_seg = segment or cur_data.get("segment") or seed.get("segment", "mid")
    payload = {
        "isin": resolved_isin,
        "symbol": trading_sym,
        "exchange": exchange,
        "company_name": company_name or cur_data.get("company_name") or seed.get("name") or trading_sym,
        "sector": (
            sector
            if sector and sector != "Unknown"
            else cur_data.get("sector")
            if cur_data.get("sector") and cur_data.get("sector") != "Unknown"
            else seed.get("sector", "Diversified")
        ),
        "segment": resolved_seg,
        "small_cap": resolved_seg == "small",
        "instrument_type": resolved_type,
        "equity_tax_qualified": bool(resolved_eq_tax),
        "listing_date": cur_data.get("listing_date") or "2005-01-01",
        "status": "active",
    }
    if market_cap is not None or cur_data.get("market_cap") is not None:
        payload["market_cap"] = float(
            market_cap if market_cap is not None else cur_data["market_cap"]
        )

    if not current or current["data"] != payload:
        ts = stamp()
        rev = (current["revision"] + 1) if current else 1
        append(
            session,
            "instrument",
            canon,
            payload,
            source=source,
            event_time=ts,
            published_time=ts,
            effective_time=ts,
            revision=rev,
        )
    return canon


def seed_default_universe(session, extra_symbols: list[str] | None = None) -> list[str]:
    """Ensure the curated Indian Stocks + ETFs universe and any watchlist symbols exist."""
    keys = []
    for item in DEFAULT_UNIVERSE:
        key = ensure_instrument(
            session,
            f"NSE:{item['symbol']}",
            company_name=item["name"],
            sector=item["sector"],
            segment=item["segment"],
            instrument_type=item["type"],
            equity_tax_qualified=item.get("equity_tax", item["type"] == "equity"),
            source="Curated Indian Growth & ETF Universe",
        )
        keys.append(key)
    for sym in extra_symbols or []:
        if sym and sym.strip():
            keys.append(ensure_instrument(session, sym, source="User Watchlist"))
    return sorted(set(keys))
