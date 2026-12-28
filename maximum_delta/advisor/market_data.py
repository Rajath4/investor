"""Zero-cost automated local market, fundamental, benchmark & news pipeline for NSE/BSE.

Sources (100% free, cached on local disk under `./data/cache/market/`):
1. Yahoo Finance v8 Chart API — split/bonus-adjusted daily OHLCV history (3Y) + Nifty 500 benchmark.
2. Screener.in public company page parser — Indian ROCE, ROE, P/E, Market Cap, Promoter %, Pledge %,
   3Y Sales/Profit CAGR, Debt/Equity, Quarterly Revenue/PAT acceleration, and CFO/PAT cash conversion.
3. Google News / Exchange RSS feed — latest dated company & earnings headlines for AI Committee grounding.

Gracefully handles offline/sandbox environments by falling back to cached local records.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
from pathlib import Path
import re
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
import httpx

from ..db import append, latest, now, records, stamp
from .universe_seed import canonical_key, ensure_instrument

logger = logging.getLogger("maximum_delta.advisor.market_data")
CACHE_ROOT = Path(__file__).resolve().parents[2] / "data" / "cache" / "market"

YAHOO_USER_AGENT = "Mozilla/5.0"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _disk_get(namespace: str, key: str, ttl_seconds: int) -> dict | str | None:
    folder = CACHE_ROOT / namespace
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(key.encode()).hexdigest()[:24]
    path = folder / f"{digest}.json"
    if not path.exists():
        return None
    age = datetime.now(timezone.utc).timestamp() - path.stat().st_mtime
    if age > ttl_seconds:
        return None
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _disk_put(namespace: str, key: str, payload: dict | str):
    folder = CACHE_ROOT / namespace
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(key.encode()).hexdigest()[:24]
    path = folder / f"{digest}.json"
    try:
        path.write_text(json.dumps(payload))
    except Exception:
        pass


def _yahoo_ticker_candidates(canon: str) -> list[str]:
    if canon == "NIFTY500TRI":
        return ["^CRSLDX"]
    if canon == "NIFTYMIDCAP150TRI":
        return ["MID150BEES.NS"]
    ex, sym = canon.split(":", 1) if ":" in canon else ("NSE", canon)
    if sym.startswith("INE") and len(sym) == 12:
        return []
    primary = f"{sym}.BO" if ex == "BSE" else f"{sym}.NS"
    alt = f"{sym}.NS" if ex == "BSE" else f"{sym}.BO"
    return [primary, alt]


def fetch_yahoo_chart(
    canon: str,
    range_str: str = "3y",
    ttl_seconds: int = 14400,
    allow_fallback: bool = True,
) -> dict | None:
    """Fetch 3Y daily OHLCV bars from Yahoo Finance v8 chart endpoint (with NSE -> BSE fallback)."""
    candidates = _yahoo_ticker_candidates(canon)
    if not candidates:
        return None
    cache_key = f"{canon}:{range_str}:1d"
    cached = _disk_get("yf_chart", cache_key, ttl_seconds=ttl_seconds)
    if isinstance(cached, dict):
        return cached

    headers = {"User-Agent": YAHOO_USER_AGENT, "Accept": "application/json"}
    for yf_sym in candidates:
        urls = [
            f"https://query1.finance.yahoo.com/v8/finance/chart/{quote_plus(yf_sym)}?range={range_str}&interval=1d&includeAdjustedClose=true",
            f"https://query2.finance.yahoo.com/v8/finance/chart/{quote_plus(yf_sym)}?range={range_str}&interval=1d&includeAdjustedClose=true",
        ]
        for url in urls:
            try:
                with httpx.Client(timeout=10, follow_redirects=True) as client:
                    resp = client.get(url, headers=headers)
                    if resp.status_code != 200:
                        continue
                    body = resp.json()
                result = ((body.get("chart") or {}).get("result") or [None])[0]
                if not result or not result.get("timestamp"):
                    continue
                timestamps = result["timestamp"]
                quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
                adj_list = ((result.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose") or []
                opens = quote.get("open") or []
                highs = quote.get("high") or []
                lows = quote.get("low") or []
                closes = quote.get("close") or []
                volumes = quote.get("volume") or []
                meta = result.get("meta") or {}

                bars = []
                for idx, ts_epoch in enumerate(timestamps):
                    try:
                        c_raw = closes[idx]
                        o_raw = opens[idx] if idx < len(opens) else c_raw
                        h_raw = highs[idx] if idx < len(highs) else c_raw
                        l_raw = lows[idx] if idx < len(lows) else c_raw
                        v_raw = volumes[idx] if idx < len(volumes) else 0
                        if c_raw is None or c_raw <= 0:
                            continue
                        adj_c = adj_list[idx] if idx < len(adj_list) and adj_list[idx] else c_raw
                        factor = float(adj_c) / float(c_raw) if c_raw and adj_c and adj_c > 0 else 1.0
                        c_val = round(float(c_raw) * factor, 4)
                        o_val = round(float(o_raw or c_raw) * factor, 4)
                        h_val = round(max(float(h_raw or c_raw) * factor, o_val, c_val), 4)
                        l_val = round(min(float(l_raw or c_raw) * factor, o_val, c_val), 4)
                        if min(o_val, h_val, l_val, c_val) <= 0:
                            continue
                        dt = datetime.fromtimestamp(int(ts_epoch), tz=timezone.utc).replace(
                            hour=10, minute=30, second=0, microsecond=0
                        )
                        bars.append(
                            {
                                "ts": dt.isoformat(),
                                "date": dt.strftime("%Y-%m-%d"),
                                "open": o_val,
                                "high": h_val,
                                "low": l_val,
                                "close": c_val,
                                "volume": max(0.0, float(v_raw or 0)),
                            }
                        )
                    except (TypeError, ValueError, IndexError):
                        continue

                if bars:
                    payload = {
                        "symbol": canon,
                        "yf_symbol": yf_sym,
                        "long_name": meta.get("longName") or meta.get("shortName"),
                        "regular_price": meta.get("regularMarketPrice"),
                        "bars": bars,
                    }
                    _disk_put("yf_chart", cache_key, payload)
                    return payload
            except Exception as exc:
                logger.debug("yahoo_chart_error symbol=%s err=%s", canon, type(exc).__name__)
    # Fallback to Screener.in 3-year daily price chart for newly listed/renamed NSE/BSE stocks (e.g. SWANDEF)
    if not allow_fallback:
        return None
    return fetch_screener_chart(canon, ttl_seconds=ttl_seconds)


def fetch_screener_chart(canon: str, ttl_seconds: int = 14400) -> dict | None:
    """Fallback daily price & volume history from Screener.in chart API for Indian stocks not on Yahoo."""
    _, sym = canon.split(":", 1) if ":" in canon else ("NSE", canon)
    if sym.startswith("INE") and len(sym) == 12:
        return None
    cache_key = f"screener_chart:{sym}"
    cached = _disk_get("yf_chart", cache_key, ttl_seconds=ttl_seconds)
    if isinstance(cached, dict):
        return cached
    headers = {"User-Agent": YAHOO_USER_AGENT, "Accept": "application/json"}
    try:
        with httpx.Client(timeout=10, follow_redirects=True) as client:
            sr = client.get(
                f"https://www.screener.in/api/company/search/?q={quote_plus(sym)}",
                headers=headers,
            )
            if sr.status_code != 200:
                return None
            matches = sr.json()
            if not isinstance(matches, list) or not matches:
                return None
            comp = next(
                (
                    m
                    for m in matches
                    if f"/{sym.upper()}/" in str(m.get("url", "")).upper()
                ),
                matches[0],
            )
            cid = comp.get("id")
            if not cid:
                return None
            cr = client.get(
                f"https://www.screener.in/api/company/{cid}/chart/?q=Price-DMA50-DMA200-Volume&days=1095",
                headers=headers,
            )
            if cr.status_code != 200:
                return None
            datasets = cr.json().get("datasets") or []
        price_ds = next((d for d in datasets if d.get("metric") == "Price"), None)
        vol_ds = next((d for d in datasets if d.get("metric") == "Volume"), None)
        if not price_ds or not price_ds.get("values"):
            return None
        vol_by_date = {
            row[0]: float(row[1] or 0)
            for row in (vol_ds.get("values") if vol_ds else [])
            if isinstance(row, list) and len(row) >= 2
        }
        bars = []
        for row in price_ds["values"]:
            if not isinstance(row, list) or len(row) < 2:
                continue
            d_str, p_str = str(row[0]), row[1]
            try:
                p_val = round(float(p_str), 4)
                if p_val <= 0:
                    continue
                dt = datetime.strptime(d_str, "%Y-%m-%d").replace(
                    hour=10, minute=30, tzinfo=timezone.utc
                )
                bars.append(
                    {
                        "ts": dt.isoformat(),
                        "date": d_str,
                        "open": p_val,
                        "high": p_val,
                        "low": p_val,
                        "close": p_val,
                        "volume": vol_by_date.get(d_str, 0.0),
                    }
                )
            except (ValueError, TypeError):
                continue
        if bars:
            payload = {
                "symbol": canon,
                "yf_symbol": f"Screener:{sym}",
                "long_name": comp.get("name") or sym,
                "regular_price": bars[-1]["close"],
                "bars": bars,
            }
            _disk_put("yf_chart", cache_key, payload)
            return payload
    except Exception as exc:
        logger.debug("screener_chart_error symbol=%s err=%s", canon, type(exc).__name__)
    return None


def _clean_num(text: str | None) -> float | None:
    if not text:
        return None
    cleaned = re.sub(r"[₹,%Cr\s,]", "", text).strip()
    if cleaned in ("", "-", "NA", "N/A"):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def fetch_screener_fundamentals(canon: str, ttl_seconds: int = 86400 * 3) -> dict | None:
    """Fetch rich Indian equity ratios, quarterly growth & cash conversion from Screener.in public page."""
    _, sym = canon.split(":", 1) if ":" in canon else ("NSE", canon)
    cached = _disk_get("screener", sym, ttl_seconds=ttl_seconds)
    if isinstance(cached, dict):
        return cached

    headers = {"User-Agent": USER_AGENT, "Accept": "text/html"}
    html = None
    for path in (f"https://www.screener.in/company/{quote_plus(sym)}/consolidated/", f"https://www.screener.in/company/{quote_plus(sym)}/"):
        try:
            with httpx.Client(timeout=10, follow_redirects=True) as client:
                resp = client.get(path, headers=headers)
                if resp.status_code == 200 and "top-ratios" in resp.text:
                    html = resp.text
                    break
        except Exception:
            continue
    if not html:
        return None

    try:
        soup = BeautifulSoup(html, "html.parser")
        ratios: dict[str, float] = {}
        for li in soup.select("#top-ratios li"):
            name_el = li.select_one(".name")
            val_el = li.select_one(".number")
            if not name_el or not val_el:
                continue
            label = re.sub(r"\s+", " ", name_el.get_text(" ", strip=True)).lower()
            num = _clean_num(val_el.get_text(strip=True))
            if num is None:
                continue
            if "market cap" in label:
                # Screener reports Market Cap in ₹ Crores -> convert to INR
                ratios["market_cap"] = num * 1e7
            elif "stock p/e" in label:
                ratios["pe"] = num
            elif "roce" in label:
                ratios["roce"] = num / 100.0
            elif "roe" in label:
                ratios["roe"] = num / 100.0
            elif "dividend yield" in label:
                ratios["dividend_yield"] = num / 100.0
            elif "book value" in label:
                ratios["book_value"] = num

        # Parse Compounded Sales / Profit Growth ranges tables if present
        for table in soup.select("table.ranges-table"):
            heading = table.get_text(" ", strip=True).lower()
            for tr in table.select("tr"):
                tds = [td.get_text(strip=True) for td in tr.select("td")]
                if len(tds) == 2 and "3 years" in tds[0].lower():
                    val = _clean_num(tds[1])
                    if val is not None:
                        if "compounded sales growth" in heading:
                            ratios["sales_cagr_3y"] = val / 100.0
                        elif "compounded profit growth" in heading:
                            ratios["profit_cagr_3y"] = val / 100.0

        # Parse Quarterly Results table for latest YoY & QoQ revenue/PAT growth
        q_section = soup.select_one("#quarters table")
        if q_section:
            rows_map: dict[str, list[float]] = {}
            for tr in q_section.select("tbody tr"):
                cells = [c.get_text(strip=True) for c in tr.select("td")]
                if len(cells) >= 5:
                    row_title = cells[0].lower().replace("+", "").strip()
                    vals = [_clean_num(x) for x in cells[1:]]
                    clean_vals = [v for v in vals if v is not None]
                    if clean_vals:
                        rows_map[row_title] = clean_vals
            rev_series = next((v for k, v in rows_map.items() if k.startswith("sales") or k.startswith("revenue")), None)
            pat_series = next((v for k, v in rows_map.items() if k.startswith("net profit")), None)
            opm_series = next((v for k, v in rows_map.items() if "opm" in k or "financing margin" in k), None)
            if rev_series and len(rev_series) >= 5 and rev_series[-5] > 0:
                ratios["revenue"] = rev_series[-1] * 1e7
                ratios["revenue_growth"] = rev_series[-1] / rev_series[-5] - 1.0
                if len(rev_series) >= 6 and rev_series[-6] > 0:
                    prev_g = rev_series[-2] / rev_series[-6] - 1.0
                    ratios["revenue_acceleration"] = ratios["revenue_growth"] - prev_g
            if pat_series and len(pat_series) >= 5:
                ratios["pat"] = pat_series[-1] * 1e7
                if pat_series[-5] > 0:
                    ratios["eps_growth"] = pat_series[-1] / pat_series[-5] - 1.0
                    if len(pat_series) >= 6 and pat_series[-6] > 0:
                        prev_pg = pat_series[-2] / pat_series[-6] - 1.0
                        ratios["eps_acceleration"] = ratios["eps_growth"] - prev_pg
                elif pat_series[-5] <= 0 < pat_series[-1]:
                    ratios["pat_turned_positive"] = 1.0
            if opm_series:
                ratios["margin"] = opm_series[-1] / 100.0
                if len(opm_series) >= 5:
                    ratios["margin_delta_yoy"] = (opm_series[-1] - opm_series[-5]) / 100.0

        # Parse Cash Flows & Balance Sheet for CFO/PAT cash conversion and Debt
        cf_section = soup.select_one("#cash-flow table")
        pl_section = soup.select_one("#profit-loss table")
        bs_section = soup.select_one("#balance-sheet table")
        annual_cfo = None
        annual_pat = None
        if cf_section:
            for tr in cf_section.select("tbody tr"):
                cells = [c.get_text(strip=True) for c in tr.select("td")]
                if len(cells) >= 3 and "operating activity" in cells[0].lower():
                    nums = [_clean_num(x) for x in cells[1:] if _clean_num(x) is not None]
                    if nums:
                        annual_cfo = nums[-1] * 1e7
        if pl_section:
            for tr in pl_section.select("tbody tr"):
                cells = [c.get_text(strip=True) for c in tr.select("td")]
                if len(cells) >= 3 and cells[0].lower().replace("+", "").strip().startswith("net profit"):
                    nums = [_clean_num(x) for x in cells[1:] if _clean_num(x) is not None]
                    if nums:
                        annual_pat = nums[-1] * 1e7
        if annual_cfo is not None:
            ratios["operating_cash_flow"] = annual_cfo
            if annual_pat and annual_pat > 0:
                ratios["cash_conversion"] = annual_cfo / annual_pat
        if bs_section:
            borrowings = None
            reserves = None
            eq_cap = None
            for tr in bs_section.select("tbody tr"):
                cells = [c.get_text(strip=True) for c in tr.select("td")]
                if len(cells) >= 3:
                    key_l = cells[0].lower().replace("+", "").strip()
                    nums = [_clean_num(x) for x in cells[1:] if _clean_num(x) is not None]
                    if not nums:
                        continue
                    if key_l.startswith("borrowings"):
                        borrowings = nums[-1] * 1e7
                    elif key_l.startswith("reserves"):
                        reserves = nums[-1] * 1e7
                    elif "equity capital" in key_l:
                        eq_cap = nums[-1] * 1e7
            if borrowings is not None:
                ratios["debt"] = borrowings
                equity_val = (reserves or 0.0) + (eq_cap or 0.0)
                if equity_val > 0:
                    ratios["equity"] = equity_val
                    ratios["debt_equity"] = borrowings / equity_val

        # Shareholding pattern (Promoter %, Institutional % & QoQ Flow Delta, Pledging)
        sh_section = soup.select_one("#shareholding table")
        if sh_section:
            curr_inst = 0.0
            prev_inst = 0.0
            has_prev_inst = False
            for tr in sh_section.select("tbody tr"):
                cells = [c.get_text(strip=True) for c in tr.select("td")]
                if len(cells) >= 3:
                    k = cells[0].lower().replace("+", "").strip()
                    nums = [_clean_num(x) for x in cells[1:] if _clean_num(x) is not None]
                    if not nums:
                        continue
                    if k.startswith("promoters"):
                        ratios["promoter_ownership"] = nums[-1] / 100.0
                        if len(nums) >= 2:
                            ratios["promoter_delta_qoq"] = (nums[-1] - nums[-2]) / 100.0
                    elif k.startswith("fiis") or k.startswith("diis"):
                        ratios["institutional_ownership"] = ratios.get("institutional_ownership", 0.0) + nums[-1] / 100.0
                        curr_inst += nums[-1] / 100.0
                        if len(nums) >= 2:
                            prev_inst += nums[-2] / 100.0
                            has_prev_inst = True
                    elif "pledged" in k:
                        ratios["pledging"] = max(0.0, nums[-1] / 100.0)
            if has_prev_inst:
                ratios["inst_delta_qoq"] = round(curr_inst - prev_inst, 4)

        # Derive Price-to-Book (P/B) & PEG ratio when inputs exist
        for li in soup.select("#top-ratios li"):
            ne = li.select_one(".name")
            ve = li.select_one(".number")
            if ne and ve and "current price" in ne.get_text(" ", strip=True).lower():
                cp = _clean_num(ve.get_text(strip=True))
                if cp and ratios.get("book_value") and ratios["book_value"] > 0:
                    ratios["pb"] = round(cp / ratios["book_value"], 2)
                break
        if ratios.get("pe") and ratios["pe"] > 0:
            peg_g = ratios.get("eps_growth") or ratios.get("profit_cagr_3y")
            if isinstance(peg_g, (int, float)) and peg_g > 0.03:
                ratios["peg"] = round(ratios["pe"] / (peg_g * 100.0), 2)

        # About / Pros & Cons text snippets for Committee context
        about_el = soup.select_one(".company-profile .about p")
        pros = [li.get_text(" ", strip=True) for li in soup.select(".pros ul li")][:5]
        cons = [li.get_text(" ", strip=True) for li in soup.select(".cons ul li")][:5]

        if ratios:
            payload = {
                "symbol": canon,
                "ratios": ratios,
                "about": about_el.get_text(" ", strip=True) if about_el else "",
                "pros": pros,
                "cons": cons,
                "fetched_at": stamp(),
            }
            _disk_put("screener", sym, payload)
            return payload
    except Exception as exc:
        logger.debug("screener_parse_error symbol=%s err=%s", canon, type(exc).__name__)
    return None


def classify_catalyst_tags(items: list[dict]) -> list[str]:
    """Deterministically tag news headlines with high-impact equity catalyst categories."""
    if not items:
        return []
    blob = " | ".join(str(i.get("title") or "").lower() for i in items)
    rules = [
        ("Order Win", ("order", "contract", "bagged", "awarded", "tender", "l1 bidder", " mou ")),
        ("Policy / PLI", ("pli", "government", "ministry", "budget", "subsidy", "cabinet", "tariff", "duty", "defence", "railway")),
        ("Trade / Export", ("export", "fta", "trade deal", "usfda", "approval", "global deal", "bilateral")),
        ("Earnings Beat", ("profit jump", "profit rises", "profit surges", "revenue surges", "record profit", "record revenue", "guidance", "upgrade", "strong q")),
        ("Capex / M&A", ("capex", "plant", "facility", "acquires", "acquisition", "merger", "expansion", "joint venture", "capacity")),
        ("Risk Alert", ("sebi", "penalty", "probe", "raid", "downgrade", "promoter sells", "pledge", "recall", "ban ", "fraud", "lawsuit", "loss widens")),
    ]
    tags: list[str] = []
    for label, keywords in rules:
        if any(kw in blob for kw in keywords):
            tags.append(label)
            if len(tags) >= 3:
                break
    return tags


def _fetch_rss_query(query: str, limit: int = 6, timeout: float = 8.0) -> list[dict]:
    url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
    items: list[dict] = []
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": USER_AGENT})
            if resp.status_code == 200:
                root = ET.fromstring(resp.content)
                for item in root.findall(".//item")[:limit]:
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub = (item.findtext("pubDate") or "").strip()
                    if title:
                        items.append({"title": title[:260], "url": link, "pub_date": pub})
    except Exception:
        pass
    return items


def fetch_company_news_rss(canon: str, company_name: str, ttl_seconds: int = 21600) -> list[dict]:
    """Fetch recent Indian company catalysts (orders, policy, trade, earnings, risks) via Google News RSS."""
    _, sym = canon.split(":", 1) if ":" in canon else ("NSE", canon)
    cached = _disk_get("news_rss", sym, ttl_seconds=ttl_seconds)
    if isinstance(cached, dict) and isinstance(cached.get("items"), list):
        return cached["items"]

    query = (
        f'"{company_name}" OR "{sym} share" '
        "(order OR contract OR policy OR PLI OR deal OR export OR USFDA OR acquisition OR earnings OR SEBI)"
    )
    items = _fetch_rss_query(query, limit=6, timeout=8.0)
    _disk_put("news_rss", sym, {"items": items})
    return items


def fetch_india_macro_catalysts(ttl_seconds: int = 21600) -> dict:
    """Fetch Indian govt policy, trade deals, tariffs, RBI/macro & sector leadership news (cached 6h)."""
    cached = _disk_get("macro_rss", "india_catalysts", ttl_seconds=ttl_seconds)
    if isinstance(cached, dict) and isinstance(cached.get("headlines"), list):
        return cached

    queries = {
        "policy": "India government policy PLI capex defence infrastructure budget stock market when:14d",
        "trade": "India trade deal FTA tariffs US China exports manufacturing sectors when:14d",
        "macro": "RBI interest rate India GDP inflation rupee FII DII flows Nifty Sensex when:14d",
        "sectors": "India stock market sector rally order book earnings defence EMS pharma metals when:14d",
    }
    buckets: dict[str, list[dict]] = {k: [] for k in queries}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(_fetch_rss_query, q, 5, 8.0): k for k, q in queries.items()}
        for fut in as_completed(futs):
            bkey = futs[fut]
            try:
                rows = fut.result() or []
            except Exception:
                rows = []
            buckets[bkey] = [{**r, "bucket": bkey} for r in rows]

    seen: set[str] = set()
    headlines: list[dict] = []
    # Interleave across buckets so every category is represented in top 16
    for idx in range(5):
        for bkey in ("policy", "trade", "macro", "sectors"):
            rows = buckets.get(bkey) or []
            if idx >= len(rows):
                continue
            item = rows[idx]
            norm = re.sub(r"\W+", " ", item["title"].lower()).strip()[:60]
            if norm and norm not in seen:
                seen.add(norm)
                headlines.append(item)
                if len(headlines) >= 16:
                    break
        if len(headlines) >= 16:
            break

    payload = {
        "fetched_at": stamp(),
        "buckets": buckets,
        "headlines": headlines,
    }
    if headlines:
        _disk_put("macro_rss", "india_catalysts", payload)
    return payload


def ingest_fetched_bundle(session, canon: str, chart: dict | None, fund: dict | None, news: list[dict] | None) -> dict:
    """Persist fetched price bars, fundamentals, and news evidence into the append-only store."""
    ensure_instrument(
        session,
        canon,
        company_name=(chart or {}).get("long_name"),
        market_cap=((fund or {}).get("ratios") or {}).get("market_cap"),
    )
    now_iso = stamp()
    prices_added = 0
    if chart and chart.get("bars"):
        existing_last = latest(session, "price", canon)
        last_date = existing_last["event_time"][:10] if existing_last else ""
        for bar in chart["bars"]:
            # Always ingest missing dates plus refresh the latest bar
            if bar["date"] < last_date:
                continue
            ts = bar["ts"] if bar["ts"] <= now_iso else now_iso
            append(
                session,
                "price",
                canon,
                {
                    "open": bar["open"],
                    "high": bar["high"],
                    "low": bar["low"],
                    "close": bar["close"],
                    "volume": bar["volume"],
                },
                source=f"Yahoo Finance ({chart.get('yf_symbol', canon)})",
                event_time=ts,
                published_time=ts,
                effective_time=ts,
            )
            prices_added += 1

    fund_added = False
    if fund and fund.get("ratios"):
        r = fund["ratios"]
        period_end = datetime.now(timezone.utc).strftime("%Y-%m-01")
        existing_f = latest(session, "fundamental", canon)
        # Only append if missing or older than 24h
        if not existing_f or (
            now() - datetime.fromisoformat(existing_f["event_time"]) > timedelta(hours=24)
        ):
            clean_data = {"period_end": period_end, "frequency": "quarterly"}
            for k, v in r.items():
                if isinstance(v, (int, float)):
                    clean_data[k] = float(v)
            append(
                session,
                "fundamental",
                canon,
                clean_data,
                source=f"https://www.screener.in/company/{canon.split(':')[-1]}/",
                event_time=now_iso,
                published_time=now_iso,
                effective_time=now_iso,
            )
            fund_added = True
        if fund.get("about") or fund.get("pros") or fund.get("cons"):
            summary_excerpt = " | ".join(
                filter(
                    None,
                    [
                        fund.get("about", ""),
                        ("Strengths: " + "; ".join(fund["pros"])) if fund.get("pros") else "",
                        ("Watchpoints: " + "; ".join(fund["cons"])) if fund.get("cons") else "",
                    ],
                )
            )[:1200]
            if summary_excerpt:
                append(
                    session,
                    "evidence",
                    canon,
                    {
                        "claim": f"Fundamental profile for {canon}: ROCE {r.get('roce', 0)*100:.1f}%, ROE {r.get('roe', 0)*100:.1f}%, P/E {r.get('pe', 'NA')}",
                        "excerpt": summary_excerpt,
                        "reliability": 0.85,
                    },
                    source=f"https://www.screener.in/company/{canon.split(':')[-1]}/",
                    event_time=now_iso,
                    published_time=now_iso,
                    effective_time=now_iso,
                )

    news_added = 0
    for item in news or []:
        title = item.get("title", "").strip()
        if not title:
            continue
        append(
            session,
            "evidence",
            canon,
            {
                "claim": title,
                "excerpt": f"Published headline ({item.get('pub_date', 'recent')}): {title}",
                "reliability": 0.75,
            },
            source=item.get("url") or "Google News India RSS",
            event_time=now_iso,
            published_time=now_iso,
            effective_time=now_iso,
        )
        news_added += 1

    return {"symbol": canon, "prices_added": prices_added, "fundamental_updated": fund_added, "news_added": news_added}


def refresh_benchmarks(session):
    """Fetch Nifty 500 TRI proxy (`^CRSLDX`) and Midcap 150 proxy (`MID150BEES.NS`) cleanly."""
    now_iso = stamp()
    for bench_key in ("NIFTY500TRI", "NIFTYMIDCAP150TRI"):
        chart = fetch_yahoo_chart(bench_key, range_str="3y")
        if not chart or not chart.get("bars"):
            continue
        last_b = latest(session, "benchmark", bench_key)
        last_date = last_b["event_time"][:10] if last_b else ""
        for bar in chart["bars"]:
            if bar["date"] < last_date:
                continue
            ts = bar["ts"] if bar["ts"] <= now_iso else now_iso
            append(
                session,
                "benchmark",
                bench_key,
                {
                    "open": bar["open"],
                    "high": bar["high"],
                    "low": bar["low"],
                    "close": bar["close"],
                    "volume": bar["volume"],
                    "total_return": True,
                },
                source=f"Yahoo Finance Benchmark ({chart.get('yf_symbol')})",
                event_time=ts,
                published_time=ts,
                effective_time=ts,
            )


def refresh_universe_data(
    session,
    symbols: list[str],
    *,
    fetch_fundamentals: bool = True,
    news_symbols: set[str] | None = None,
    progress_cb=None,
) -> dict:
    """Parallel zero-cost fetch + sequential transactional DB commit."""
    canon_list = sorted({canonical_key(s) for s in symbols if s})
    if not canon_list:
        return {"refreshed": 0, "details": []}

    inst_map = {r["key"]: r["data"] for r in records(session, "instrument")}
    news_targets = {canonical_key(s) for s in (news_symbols or set())}

    def _fetch_one(canon: str):
        inst = inst_map.get(canon, {})
        is_etf = inst.get("instrument_type") == "etf"
        chart = fetch_yahoo_chart(canon, range_str="3y")
        fund = (
            fetch_screener_fundamentals(canon)
            if (fetch_fundamentals and not is_etf)
            else None
        )
        news = (
            fetch_company_news_rss(canon, inst.get("company_name") or canon.split(":")[-1])
            if canon in news_targets
            else []
        )
        return canon, chart, fund, news

    fetched_results = []
    total = len(canon_list)
    done_count = 0
    with ThreadPoolExecutor(max_workers=min(8, max(1, total))) as pool:
        futures = {pool.submit(_fetch_one, c): c for c in canon_list}
        for fut in as_completed(futures):
            done_count += 1
            try:
                res = fut.result()
                fetched_results.append(res)
            except Exception as exc:
                logger.debug("parallel_fetch_failed sym=%s err=%s", futures[fut], exc)
            if progress_cb and (done_count == total or done_count % 6 == 0):
                progress_cb(
                    done_count,
                    total,
                    f"Fetched live market & fundamental data ({done_count}/{total})",
                )

    details = []
    for canon, chart, fund, news in fetched_results:
        if chart or fund or news:
            details.append(ingest_fetched_bundle(session, canon, chart, fund, news))
            # Always guarantee at least one traceable price-derived evidence record for ETFs/equities
            if not latest(session, "evidence", canon) and chart and chart.get("bars"):
                last_bar = chart["bars"][-1]
                ts = stamp()
                append(
                    session,
                    "evidence",
                    canon,
                    {
                        "claim": f"{canon} latest verified market close ₹{last_bar['close']:,.2f} on {last_bar['date']}",
                        "excerpt": f"Daily EOD history ({len(chart['bars'])} sessions) verified via {chart.get('yf_symbol')}.",
                        "reliability": 0.8,
                    },
                    source=f"Yahoo Finance ({chart.get('yf_symbol')})",
                    event_time=ts,
                    published_time=ts,
                    effective_time=ts,
                )

    try:
        refresh_benchmarks(session)
    except Exception:
        pass

    session.flush()
    return {
        "refreshed": len(details),
        "requested": total,
        "details": details,
    }
