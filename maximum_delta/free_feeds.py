"""Zero-cost Indian public market data helpers with local disk caching.

Supports official NSE daily Bhavcopy CSV parsing, corporate-action CSV parsing,
and Nifty TRI benchmark CSV ingestion. Disk cache lives under `./data/cache/` so
repeated runs cost zero bandwidth.
"""

import csv
from datetime import datetime, timezone
import hashlib
from io import StringIO
from pathlib import Path
import httpx
from .db import records
from .market import ingest

CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "cache"


def _cache_get(url: str, ttl_seconds: int = 86400) -> bytes | None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(url.encode()).hexdigest()
    path = CACHE_DIR / f"{key}.cache"
    if path.exists():
        age = datetime.now(timezone.utc).timestamp() - path.stat().st_mtime
        if age < ttl_seconds:
            return path.read_bytes()
    return None


def _cache_put(url: str, data: bytes):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(url.encode()).hexdigest()
    (CACHE_DIR / f"{key}.cache").write_bytes(data)


def parse_bhavcopy_csv(csv_text: str, tracked_symbols: set[str] | None = None, source: str = "NSE Bhavcopy") -> list[dict]:
    """Parse classic or UDiFF NSE daily bhavcopy CSV into Maximum Delta price import rows."""
    reader = csv.DictReader(StringIO(csv_text.lstrip("\ufeff")))
    rows = []
    for raw in reader:
        r = {k.strip().upper(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k}
        sym = r.get("TCKRSYMB") or r.get("SYMBOL") or ""
        series = r.get("SCTYSRS") or r.get("SERIES") or "EQ"
        if series not in ("EQ", "BE", "BZ", "ETF", ""):
            continue
        if not sym:
            continue
        canon = f"NSE:{sym.upper()}"
        if tracked_symbols is not None and canon not in tracked_symbols:
            continue
        date_str = r.get("TRADDT") or r.get("TIMESTAMP") or r.get("DATE1") or ""
        if not date_str:
            continue
        try:
            if "-" in date_str and len(date_str) == 10:
                dt = datetime.strptime(date_str, "%Y-%m-%d")
            else:
                dt = datetime.strptime(date_str, "%d-%b-%Y")
            ts = dt.replace(hour=10, minute=30, tzinfo=timezone.utc).isoformat()
            open_p = float(r.get("OPNPRIC") or r.get("OPEN") or 0)
            high_p = float(r.get("HGHPRIC") or r.get("HIGH") or 0)
            low_p = float(r.get("LWPRIC") or r.get("LOW") or 0)
            close_p = float(r.get("CLSPRIC") or r.get("CLOSE") or 0)
            vol = float(r.get("TTLTRADGVOL") or r.get("TOTTRDQTY") or r.get("VOLUME") or 0)
        except (ValueError, TypeError):
            continue
        if min(open_p, high_p, low_p, close_p) <= 0 or vol < 0:
            continue
        rows.append(
            {
                "kind": "price",
                "key": canon,
                "event_time": ts,
                "published_time": ts,
                "effective_time": ts,
                "source": source,
                "data": {
                    "open": open_p,
                    "high": max(high_p, open_p, close_p),
                    "low": min(low_p, open_p, close_p),
                    "close": close_p,
                    "volume": vol,
                },
            }
        )
    return rows


def import_bhavcopy(session, csv_text: str, only_tracked: bool = True, source: str = "NSE Bhavcopy") -> dict:
    tracked = (
        {r["key"] for r in records(session, "instrument")} if only_tracked else None
    )
    rows = parse_bhavcopy_csv(csv_text, tracked_symbols=tracked, source=source)
    if not rows:
        return {"imported": 0, "matched_rows": 0, "note": "No matching tracked NSE EQ symbols found in file."}
    imported = ingest(session, rows)
    return {"imported": len(imported), "matched_rows": len(rows)}


def fetch_url_cached(url: str, headers: dict | None = None, ttl_seconds: int = 86400) -> bytes:
    cached = _cache_get(url, ttl_seconds=ttl_seconds)
    if cached is not None:
        return cached
    req_headers = {
        "User-Agent": "Mozilla/5.0 (compatible; MaximumDelta/0.1; local-personal-tool)",
        "Accept": "text/csv,application/json,*/*",
    }
    if headers:
        req_headers.update(headers)
    with httpx.Client(timeout=20, follow_redirects=True) as client:
        resp = client.get(url, headers=req_headers)
        resp.raise_for_status()
        data = resp.content
    _cache_put(url, data)
    return data


def import_benchmark_tri_csv(session, csv_text: str, symbol: str = "NIFTY500TRI", source: str = "NSE Indices TRI") -> dict:
    """Import index TRI history CSV (columns: Date, Close / Open / High / Low)."""
    reader = csv.DictReader(StringIO(csv_text.lstrip("\ufeff")))
    rows = []
    for raw in reader:
        r = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items() if k}
        d_str = r.get("date") or r.get("historicaldate") or ""
        close_s = r.get("close") or r.get("total_returns_index") or r.get("tri") or ""
        if not d_str or not close_s:
            continue
        try:
            close_p = float(close_s.replace(",", ""))
            open_p = float((r.get("open") or close_s).replace(",", ""))
            high_p = float((r.get("high") or str(max(open_p, close_p))).replace(",", ""))
            low_p = float((r.get("low") or str(min(open_p, close_p))).replace(",", ""))
            for fmt in ("%Y-%m-%d", "%d %b %Y", "%d-%b-%Y", "%d/%m/%Y"):
                try:
                    dt = datetime.strptime(d_str, fmt)
                    break
                except ValueError:
                    dt = None
            if dt is None:
                continue
            ts = dt.replace(hour=10, minute=30, tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
        if close_p <= 0:
            continue
        rows.append(
            {
                "kind": "benchmark",
                "key": symbol.upper(),
                "event_time": ts,
                "published_time": ts,
                "effective_time": ts,
                "source": source,
                "data": {
                    "open": open_p,
                    "high": max(high_p, open_p, close_p),
                    "low": min(low_p, open_p, close_p),
                    "close": close_p,
                    "volume": 0.0,
                    "total_return": True,
                },
            }
        )
    if not rows:
        return {"imported": 0, "note": "No valid TRI rows parsed."}
    imported = ingest(session, rows)
    return {"imported": len(imported), "symbol": symbol.upper()}
