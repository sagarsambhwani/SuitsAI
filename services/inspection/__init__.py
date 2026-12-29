"""Read-only, single-process PDF observations. Nothing here makes a review decision."""
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
from math import isfinite

import pymupdf
import pypdf

# Same file and page ceilings as services.review.documents.ingest.
MAX_BYTES = 8_000_000
MAX_PAGES = 200
MAX_CHARS = 500_000


def _probe(errors, stage, fn):
    """An unavailable measurement must be distinct from an observed zero."""
    try:
        return fn()
    except MemoryError:
        raise
    except Exception as exc:
        # PDF backends raise a variety of exceptions. Messages can contain source text.
        errors[stage] = type(exc).__name__
        return None


def _box(coords):
    x0, y0, x1, y1 = coords
    if not all(map(isfinite, coords)) or x0 >= x1 or y0 >= y1:
        raise ValueError("Invalid region")
    return [x0, y0, x1, y1]


def _text(page):
    # Keep image bytes out of the text dictionary.
    data = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
    regions, lines, content = [], [], []
    for block in data["blocks"]:
        if block["type"] != 0:
            continue
        before = len(lines)
        for line in block["lines"]:
            value = "".join(s["text"] for s in line["spans"])
            if value.strip():
                lines.append(pymupdf.Rect(_box(line["bbox"])))
                content.append(value)
        if len(lines) > before:
            regions.append(_box(block["bbox"]))
    return "".join(content), regions, lines


def _images(page, lines):
    images = []
    for info in page.get_image_info():
        box = _box(info["bbox"])
        rect = pymupdf.Rect(box)
        images.append(dict(box=box, pixels=[info["width"], info["height"]],
                           overlaps_text=None if lines is None else
                           any(rect.intersects(line) for line in lines)))
    return images


def _tables(page):
    result = page.find_tables()
    if result is None:
        raise RuntimeError("No measurement returned")
    return [dict(box=_box(t.bbox), rows=t.row_count, columns=t.col_count)
            for t in result.tables]


def _marks(page):
    return dict(Counter(kind for kind, *_ in page.get_bboxlog()))


def _nonspace(text):
    return "".join(text.split())


def inspect_page(number, reader, pdf, *, comparable=True):
    """All boxes use the unrotated page frame. Each backend can fail independently."""
    errors = {}
    entry = dict(page=number, errors=errors, pypdf_chars=None, pypdf_nonspace=None,
                 pymupdf_nonspace=None, text_boxes=None, images=None, tables=None,
                 marks=None, rotation=None, bounds=None, difference=None)
    first = None
    if reader is not None:
        first = _probe(errors, "pypdf_text", lambda: reader.pages[number - 1].extract_text() or "")
        if first is not None:
            entry["pypdf_chars"] = len(first)
            first = _nonspace(first)
            entry["pypdf_nonspace"] = len(first)

    if pdf is None:
        return entry
    page = _probe(errors, "page", lambda: pdf[number - 1])
    if page is None:
        return entry
    entry["rotation"] = page.rotation
    entry["bounds"] = _probe(errors, "bounds", lambda: _box(page.rect * page.derotation_matrix))
    text = _probe(errors, "pymupdf_text", lambda: _text(page))
    lines = None
    if text is not None:
        raw, entry["text_boxes"], lines = text
        second = _nonspace(raw)
        entry["pymupdf_nonspace"] = len(second)
        if comparable and first is not None:
            a, b = Counter(first), Counter(second)
            entry["difference"] = dict(same_sequence=first == second,
                                       pypdf_only=(a - b).total(), pymupdf_only=(b - a).total())
    entry["images"] = _probe(errors, "images", lambda: _images(page, lines))
    entry["marks"] = _probe(errors, "marks", lambda: _marks(page))

    def grids():
        # find_tables normally handles rotation internally and can return rotated boxes.
        # The PDF is a private, unsaved in-memory copy. Keep one coordinate frame.
        if not entry["rotation"]:
            return _tables(page)
        try:
            page.set_rotation(0)
            return _tables(page)
        finally:
            page.set_rotation(entry["rotation"])

    entry["tables"] = _probe(errors, "tables", grids)
    return entry


def capture_source(raw):
    """Inventory a trusted PDF. Reject ambiguous identities and oversized inputs."""
    if not 0 < len(raw) <= MAX_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("Expected a PDF up to 8 MB")
    errors = {}
    report = dict(schema=1, sha256=sha256(raw).hexdigest(), size=len(raw),
                  versions=dict(pymupdf=pymupdf.__version__, pypdf=pypdf.__version__),
                  errors=errors, pages=[])
    with ExitStack() as stack:
        def open_text():
            reader = pypdf.PdfReader(BytesIO(raw))
            stack.callback(reader.close)
            return reader, reader.is_encrypted

        def open_layout():
            doc = stack.enter_context(pymupdf.open(stream=raw, filetype="pdf"))
            return doc, bool(doc.needs_pass or doc.is_encrypted)

        first = _probe(errors, "pypdf_open", open_text)
        second = _probe(errors, "pymupdf_open", open_layout)
        if any(item and item[1] for item in (first, second)):
            raise ValueError("Encrypted PDF")
        reader = first[0] if first else None
        pdf = second[0] if second else None
        n = _probe(errors, "pypdf_count", lambda: len(reader.pages)) if reader is not None else None
        m = _probe(errors, "pymupdf_count", lambda: len(pdf)) if pdf is not None else None
        count = max(n or 0, m or 0)
        if not 1 <= count <= MAX_PAGES:
            raise ValueError("Unreadable PDF or invalid page count")
        report["page_counts"] = {"pypdf": n, "pymupdf": m}
        if n != m:
            errors["page_count"] = "UnverifiedPageSequence"
        chars = 0
        for number in range(1, count + 1):
            entry = inspect_page(number, reader if number <= (n or 0) else None,
                                 pdf if number <= (m or 0) else None, comparable=n == m)
            chars += entry["pypdf_chars"] or 0
            if chars > MAX_CHARS:
                raise ValueError("Document too large")
            report["pages"].append(entry)
    report["partial"] = bool(errors) or any(p["errors"] for p in report["pages"])
    return report
