"""Local company-document ingestion, Postgres FTS / BM25 retrieval, and Q-o-Q deltas."""

import os
import base64
import binascii
from difflib import SequenceMatcher
import hashlib
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import re
import unicodedata
from sqlalchemy import text as sql_text

from .db import latest, records, stamp
from .market import ingest

ARCHIVE = Path(
    os.environ.get(
        "DOCUMENT_ARCHIVE",
        str(Path(__file__).resolve().parents[1] / "data" / "documents"),
    )
)
MAX_BYTES = 20_000_000

ROLE_QUERIES = {
    "Triage": "revenue profit guidance risk growth balance sheet debt cash flow",
    "Fundamental": "profitability ROE ROCE margin debt equity operating cash flow capex balance sheet",
    "Earnings": "revenue EBITDA PAT EPS margin guidance order book volume realization",
    "Industry": "market share competition industry demand supply pricing peer sector",
    "Management": "capital allocation dividend buyback promoter governance strategy execution",
    "Catalyst": "expansion commissioning new plant approval contract launch capex guidance",
    "Valuation": "valuation PE EV EBITDA book value dividend yield ROE multiple",
    "Momentum/Technical": "volume price delivery performance benchmark index",
    "Ownership/Flow": "shareholding promoter pledge institutional FII DII mutual fund insider",
    "Forensic": "auditor qualification contingent liability related party pledge litigation restatement receivable inventory cash flow",
    "News/Event": "announcement regulatory notice acquisition merger board meeting event",
    "Regulatory": "SEBI RBI penalty compliance license regulation government policy tariff",
    "Bull": "growth opportunity expansion margin improvement market leader order book moat",
    "Bear": "risk decline pressure debt litigation competition margin contraction pledge loss",
}


class TextHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        if tag in ("p", "div", "br", "tr", "li", "h1", "h2", "h3"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def normalize(text):
    return "\n".join(
        line.strip()
        for line in unicodedata.normalize("NFKC", text).splitlines()
        if line.strip()
    )


def extract(raw, filename):
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(BytesIO(raw))
            if reader.is_encrypted:
                raise ValueError(
                    "Encrypted PDFs are unsupported; provide an unlocked source copy"
                )
            if len(reader.pages) > 1000:
                raise ValueError("Document exceeds 1000 pages")
            pages = [
                {"page": i + 1, "text": normalize(page.extract_text() or "")}
                for i, page in enumerate(reader.pages)
            ]
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(
                "PDF could not be extracted; use a valid text-based PDF"
            ) from exc
    elif suffix in (".txt", ".md", ".html", ".htm"):
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Text documents must use UTF-8 encoding") from exc
        if suffix in (".html", ".htm"):
            parser = TextHTML()
            parser.feed(text)
            text = "".join(parser.parts)
        pages = [{"page": 1, "text": normalize(text)}]
    else:
        raise ValueError("Supported documents: PDF, UTF-8 text, Markdown and HTML")
    if not any(page["text"] for page in pages):
        raise ValueError(
            "No extractable text; scanned documents require OCR before import"
        )
    if sum(len(p["text"].encode()) for p in pages) > 2_000_000:
        raise ValueError("Extracted document exceeds 2 MB")
    return pages


def import_document(
    session, symbol, filename, content_base64, source, published_time, title=""
):
    if not latest(session, "instrument", symbol.upper()):
        raise ValueError("Import security master before company documents")
    if len(content_base64) > (MAX_BYTES * 4 // 3 + 4):
        raise ValueError("Document exceeds 20 MB")
    try:
        raw = base64.b64decode(content_base64, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid document encoding") from exc
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("Document must contain between 1 byte and 20 MB")
    pages = extract(raw, filename)
    sha = hashlib.sha256(raw).hexdigest()
    timestamp = stamp(published_time)
    chunks = [
        {
            "page": page["page"],
            "offset": offset,
            "text": page["text"][offset : offset + 3000],
        }
        for page in pages
        for offset in range(0, len(page["text"]), 2600)
    ]
    result = ingest(
        session,
        [
            {
                "kind": "document",
                "key": symbol.upper(),
                "source": source,
                "event_time": timestamp,
                "published_time": timestamp,
                "effective_time": timestamp,
                "data": {
                    "title": title or Path(filename).name,
                    "filename": Path(filename).name,
                    "text": "\n\n".join(page["text"] for page in pages),
                    "pages": len(pages),
                    "passages": chunks,
                    "original_sha256": sha,
                    "extraction": "pypdf"
                    if filename.lower().endswith(".pdf")
                    else "local-text-v1",
                },
            }
        ],
    )[0]
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    target = ARCHIVE / sha
    if not target.exists():
        target.write_bytes(raw)
    return {
        "id": result["id"],
        "symbol": result["key"],
        "pages": len(pages),
        "passages": len(chunks),
        "original_sha256": sha,
    }


def search_documents(session, query, symbol=None, cutoff=None, limit=12):
    """Search indexed doc_chunks using Postgres tsvector when available, else BM25-like scoring."""
    cutoff_ts = stamp(cutoff or stamp())
    terms = set(re.findall(r"\w+", query.lower()))
    if (
        session.bind is not None
        and session.bind.dialect.name == "postgresql"
        and terms
    ):
        try:
            q_expr = " | ".join(sorted(terms)[:12])
            stmt = sql_text(
                """
                SELECT document_id, symbol, source, published_at, title, page, "offset", text,
                       ts_rank_cd(to_tsvector('english', coalesce(title, '') || ' ' || text),
                                  to_tsquery('english', :q)) AS score
                FROM doc_chunks
                WHERE (:sym IS NULL OR symbol = :sym)
                  AND published_at <= :cutoff
                  AND to_tsvector('english', coalesce(title, '') || ' ' || text) @@ to_tsquery('english', :q)
                ORDER BY score DESC, document_id, "offset"
                LIMIT :lim
                """
            )
            rows = session.execute(
                stmt,
                {"q": q_expr, "sym": symbol, "cutoff": cutoff_ts, "lim": limit},
            ).mappings()
            results = [
                {
                    "document_id": r["document_id"],
                    "symbol": r["symbol"],
                    "source": r["source"],
                    "published_time": (
                        r["published_at"].isoformat()
                        if hasattr(r["published_at"], "isoformat")
                        else str(r["published_at"])
                    ),
                    "title": r["title"],
                    "page": r["page"],
                    "offset": r["offset"],
                    "text": r["text"],
                    "score": float(r["score"]),
                }
                for r in rows
            ]
            if results:
                return results
        except Exception:
            pass

    hits = []
    for doc in records(session, "document", symbol, cutoff=cutoff_ts):
        passages = doc["data"].get("passages") or [
            {"page": None, "offset": i * 2600, "text": chunk}
            for i, chunk in enumerate(doc["data"].get("chunks", [doc["data"]["text"]]))
        ]
        for passage in passages:
            words = re.findall(r"\w+", passage["text"].lower())
            score = sum(words.count(term) for term in terms) / max(1, len(words)) ** 0.5
            if terms and score == 0:
                continue
            hits.append(
                {
                    "document_id": doc["id"],
                    "symbol": doc["key"],
                    "source": doc["source"],
                    "published_time": doc["published_time"],
                    "title": doc["data"].get("title", doc["key"]),
                    **passage,
                    "score": score,
                }
            )
    return sorted(
        hits, key=lambda hit: (-hit["score"], hit["document_id"], hit["offset"])
    )[:limit]


def role_passages(session, symbol: str, role: str, cutoff=None, limit: int = 4) -> list[dict]:
    """Retrieve the highest-signal document passages for a specific analyst role."""
    query = ROLE_QUERIES.get(role, ROLE_QUERIES["Triage"])
    hits = search_documents(session, query, symbol=symbol, cutoff=cutoff, limit=limit)
    if hits:
        return hits
    # Fallback to first few passages if role keywords didn't match at all.
    docs = records(session, "document", symbol, cutoff=cutoff or stamp())
    if not docs:
        return []
    latest_doc = docs[-1]
    passages = latest_doc["data"].get("passages") or [
        {"page": 1, "offset": 0, "text": latest_doc["data"]["text"][:3000]}
    ]
    return [
        {
            "document_id": latest_doc["id"],
            "symbol": symbol,
            "source": latest_doc["source"],
            "published_time": latest_doc["published_time"],
            "title": latest_doc["data"].get("title", symbol),
            **p,
            "score": 0.0,
        }
        for p in passages[:2]
    ]


def document_delta(session, symbol: str, cutoff=None, max_chars: int = 6000) -> dict | None:
    """Zero-token local diff between the two most recent documents for a security."""
    docs = records(session, "document", symbol, cutoff=cutoff or stamp())
    if len(docs) < 2:
        return None
    prev_doc, curr_doc = docs[-2], docs[-1]
    prev_lines = [l.strip() for l in prev_doc["data"]["text"].splitlines() if len(l.strip()) > 15]
    curr_lines = [l.strip() for l in curr_doc["data"]["text"].splitlines() if len(l.strip()) > 15]
    prev_set = set(prev_lines)
    added = [l for l in curr_lines if l not in prev_set]
    curr_set = set(curr_lines)
    removed = [l for l in prev_lines if l not in curr_set]
    ratio = SequenceMatcher(None, "\n".join(prev_lines[:200]), "\n".join(curr_lines[:200])).ratio()
    summary_lines = ["ADDED / NEW LINES:"] + added[:40]
    if removed:
        summary_lines += ["", "REMOVED / CHANGED FROM PRIOR FILING:"] + removed[:20]
    text_out = "\n".join(summary_lines)[:max_chars]
    return {
        "previous_document_id": prev_doc["id"],
        "current_document_id": curr_doc["id"],
        "previous_published": prev_doc["published_time"],
        "current_published": curr_doc["published_time"],
        "similarity": round(ratio, 3),
        "added_line_count": len(added),
        "removed_line_count": len(removed),
        "delta_text": text_out,
    }
