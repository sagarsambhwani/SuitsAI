"""Keep original page text. Windows are retrieval candidates, never inferred table joins."""
from dataclasses import dataclass
from io import BytesIO
import re
from pypdf import PdfReader

from .core import Document, Page

MAX_BYTES = 8_000_000


@dataclass(frozen=True)
class Passage:
    page: int
    start: int
    end: int
    text: str
    heading: str
    markers: tuple[str, ...]


def ingest(name, raw):
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Empty or oversized input")
    if name.lower().endswith(".pdf") and raw.startswith(b"%PDF-"):
        reader = PdfReader(BytesIO(raw))
        if reader.is_encrypted or len(reader.pages) > 200:
            raise ValueError("Encrypted or oversized PDF")
        pages = [Page(i, p.extract_text() or "") for i, p in enumerate(reader.pages, 1)]
    elif name.lower().endswith(".txt") and b"\x00" not in raw:
        pages = [Page(1, raw.decode("utf-8-sig"))]
    else:
        raise ValueError("Expected a digital PDF or UTF-8 .txt file")
    if sum(len(p.text) for p in pages) > 500_000:
        raise ValueError("Document too large")
    return Document.create(name, raw, pages)


def passages(doc):
    heading = ""
    for page in doc.read():
        text = page.text
        starts = [0]
        for line in re.finditer(r"(?m)^[ \t]*(?:\d{1,3}(?:\.\d+)*[.)]?\s+|(?:Section|Article|Clause) +\d|[*†‡])", text):
            if line.start() > starts[-1]:
                starts.append(line.start())
        starts.append(len(text))
        for a, b in zip(starts, starts[1:]):
            if not text[a:b].strip():
                continue
            first = text[a:b].strip().splitlines()[0]
            if re.match(r"^(?:\d|Section|Article|Clause)", first):
                heading = first[:130]
            # Overlap includes nearby headers, row labels, exceptions and footnote tokens.
            for center in range(a, b, 600):
                left, right = max(0, center - 120), min(len(text), center + 840)
                body = text[left:right]
                yield Passage(page.number, left, right, body, heading,
                              tuple(re.findall(r"[*†‡]+|\[\d+\]", body)))


def obligations(doc):
    for passage in passages(doc):
        text = " ".join(passage.text.split())
        cues = re.findall(r"\b(?:shall|must|mandatory|required|prohibited|within|unless|except)\b", text, re.I)
        quantities = re.findall(r"(?:T\s*\+\s*)?\d+(?:\.\d+)?\s*(?:%|(?:working |calendar )?(?:days?|months?|hours?|years?))", text, re.I)
        if cues or quantities:
            yield passage, cues, quantities
