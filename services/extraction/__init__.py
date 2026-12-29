"""Independent PDF readers. All offsets refer to one reader and one page only."""
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
from itertools import combinations
from math import isfinite

import pymupdf
import pypdf

from services.inspection import MAX_BYTES, MAX_CHARS, MAX_PAGES

NATIVE = ("pypdf", "pymupdf")
READERS = NATIVE + ("docling", "rapidocr")


def digest(text):
    return sha256(text.encode("utf8")).hexdigest()


def assemble(parts, frame, separator="\n"):
    """Serialize fragments once. Never invent a location in another reader's text."""
    text, spans, pos = [], [], 0
    for value, meta in parts:
        if not isinstance(value, str):
            raise TypeError("Expected text")
        if not value:
            continue
        if text:
            pos += len(separator)
        if "box" in meta:
            x, y, u, v = meta["box"]
            if not all(map(isfinite, (x, y, u, v))) or u < x or v < y:
                raise ValueError("Invalid coordinates")
        text.append(value)
        spans.append(dict(meta, start=pos, end=pos + len(value), sha256=digest(value)))
        pos += len(value)
    body = separator.join(text)
    return dict(status="ok" if body.strip() else "blank", text=body, sha256=digest(body),
                spans=spans, frame=frame)


def native_text(reader, n):
    text = reader.pages[n - 1].extract_text() or ""
    return assemble([(text, {"kind": "page"})], None)


def native_blocks(pdf, n):
    page = pdf[n - 1]
    blocks = page.get_text("blocks", flags=pymupdf.TEXTFLAGS_TEXT)
    parts = [(b[4], dict(kind="block", box=list(b[:4]))) for b in blocks if b[6] == 0]
    frame = dict(units="unrotated_pdf_points", bounds=list(page.rect * page.derotation_matrix),
                 rotation=page.rotation, origin="top_left")
    return assemble(parts, frame, separator="")


def compare_outputs(outputs, aligned):
    """Pairwise observations only. No agreement score or preferred answer."""
    pairs = []
    for a, b in combinations(sorted(outputs), 2):
        left, right = outputs[a], outputs[b]
        entry = dict(readers=[a, b], exact=None, same_nonspace=None)
        if aligned and all(r["status"] == "ok" for r in (left, right)):
            x, y = left["text"], right["text"]
            entry.update(exact=x == y, same_nonspace="".join(x.split()) == "".join(y.split()))
        pairs.append(entry)
    return pairs


def _attempt(fn):
    try:
        return fn(), None
    except MemoryError:
        raise
    except Exception as exc:
        return None, type(exc).__name__


def extract_pdf(raw, *, readers=NATIVE, pages=None, layout_roles=False):
    """Run explicitly requested readers on identical bytes in an isolated process."""
    if not raw.startswith(b"%PDF-") or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Invalid or oversized PDF")
    readers = tuple(readers)
    if not readers or len(set(readers)) != len(readers) or set(readers) - set(READERS):
        raise ValueError("Unknown or duplicate reader")
    with ExitStack() as stack:
        def open_pypdf():
            reader = pypdf.PdfReader(BytesIO(raw))
            stack.callback(reader.close)
            return reader, reader.is_encrypted

        def open_mupdf():
            pdf = stack.enter_context(pymupdf.open(stream=raw, filetype="pdf"))
            return pdf, bool(pdf.needs_pass or pdf.is_encrypted)

        a, e1 = _attempt(open_pypdf)
        b, e2 = _attempt(open_mupdf)
        if (a and a[1]) or (b and b[1]):
            raise ValueError("Encrypted PDF")
        if a:
            size_a, e1 = _attempt(lambda: len(a[0].pages))
        else:
            size_a = None
        if b:
            size_b, e2 = _attempt(lambda: len(b[0]))
        else:
            size_b = None
        count = max(size_a or 0, size_b or 0)
        if not 1 <= count <= MAX_PAGES:
            raise ValueError("Invalid or unavailable page count")
        selected = list(range(1, count + 1)) if pages is None else list(pages)
        if (not selected or any(type(n) is not int or not 1 <= n <= count for n in selected)
                or len(set(selected)) != len(selected)):
            raise ValueError("Select unique one-based page numbers")
        aligned = size_a == size_b
        versions = {"pypdf": pypdf.__version__, "pymupdf": pymupdf.__version__}
        adapters = {"pypdf": lambda n: native_text(a[0], n),
                    "pymupdf": lambda n: native_blocks(b[0], n)}
        errors = {key: code for key, code in zip(NATIVE, [e1, e2]) if code}
        if set(readers) - set(NATIVE):
            from . import models
            for name in sorted(set(readers) - set(NATIVE)):
                if name == "rapidocr" and e2:
                    errors[name] = e2
                    continue
                instance, failure = _attempt(lambda: models.build(name))
                if failure:
                    errors[name] = failure
                else:
                    adapter, versions[name] = instance
                    if name == "docling":
                        if layout_roles:
                            adapters[name] = lambda n, f=adapter: f(raw, n, layout_roles=True)
                        else:
                            adapters[name] = lambda n, f=adapter: f(raw, n)
                    else:
                        adapters[name] = lambda n, f=adapter: f(b[0], n)
        result = dict(schema=1, sha256=sha256(raw).hexdigest(), versions=versions,
                      page_counts=dict(pypdf=size_a, pymupdf=size_b),
                      aligned=aligned, errors=errors, pages=[], partial=not aligned or bool(errors))
        totals = dict.fromkeys(readers, 0)
        for n in selected:
            outputs = {}
            for name in readers:
                error = errors.get(name)
                if not error:
                    value, error = _attempt(lambda: adapters[name](n))
                if not error:
                    totals[name] += len(value["text"])
                    if totals[name] > MAX_CHARS:
                        error = "ReaderCharacterLimit"
                        errors[name] = error
                if error:
                    result["partial"] = True
                    value = dict(status="failed", error=error)
                outputs[name] = value
            result["pages"].append(dict(page=n, outputs=outputs,
                                        comparisons=compare_outputs(outputs, aligned)))
        return result
