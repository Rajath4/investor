"""Local company-document ingestion and source-linked passage retrieval."""

import os
import base64
import binascii
import hashlib
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import re
import unicodedata

from .db import latest, records, stamp
from .market import ingest

ARCHIVE = Path(os.environ.get("DOCUMENT_ARCHIVE", str(Path(__file__).resolve().parents[1] / "data" / "documents")))
MAX_BYTES = 20_000_000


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
    # Content-addressed names never use user-supplied filesystem paths.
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
    terms = set(re.findall(r"\w+", query.lower()))
    hits = []
    for doc in records(session, "document", symbol, cutoff=cutoff or stamp()):
        passages = doc["data"].get("passages") or [
            {"page": None, "offset": i * 2600, "text": text}
            for i, text in enumerate(doc["data"].get("chunks", [doc["data"]["text"]]))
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
