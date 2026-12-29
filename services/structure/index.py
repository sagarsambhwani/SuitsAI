"""One graph per extraction. Locations always point into the original reader output."""
from math import isfinite
import re

from services.extraction import NATIVE, READERS, digest
from services.inspection import MAX_CHARS, MAX_PAGES


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pages(report):
    require(report["schema"] == 1 and re.fullmatch("[a-f0-9]{64}", report["sha256"]),
            "Unsupported extraction or missing source hash")
    counts = [report["page_counts"][key] for key in NATIVE]
    require(all(n is None or (type(n) is int and 0 < n <= MAX_PAGES) for n in counts),
            "Invalid page count")
    count = max(n or 0 for n in counts)
    require(count and report["aligned"] == (counts[0] == counts[1]), "Invalid alignment")
    selected = {}
    for p in report["pages"]:
        n = p["page"]
        require(type(n) is int and 1 <= n <= count and n not in selected, "Invalid page sequence")
        require(p["outputs"] and set(p["outputs"]) <= set(READERS), "Unknown reader")
        selected[n] = p["outputs"]
    require(selected, "No pages")
    return count, selected


def validate(out):
    if out["status"] == "failed":
        require(out.get("error") and "text" not in out and not out.get("spans"), "Invalid failure")
        return
    text = out["text"]
    require(len(text) <= MAX_CHARS and out["sha256"] == digest(text), "Invalid page digest")
    require(out["status"] == ("ok" if text.strip() else "blank"), "Invalid status")
    last = 0
    for span in out["spans"]:
        i, j = span["start"], span["end"]
        require(type(i) is type(j) is int and last <= i < j <= len(text)
                and not text[last:i].strip() and digest(text[i:j]) == span["sha256"],
                "Broken or missing span")
        last = j
    require(not text[last:].strip(), "Unaccounted text")


def bounds(span, frame):
    """Normalize within a reader only. Do not transfer geometry between readers."""
    if not frame:
        return None
    require(frame["origin"] == "top_left", "Unsupported origin")
    if "bounds" in frame:
        x, y, x2, y2 = frame["bounds"]
        w, h = x2 - x, y2 - y
    else:
        x = y = 0
        w, h = frame["width"], frame["height"]
    require(all(map(isfinite, (x, y, w, h))) and min(w, h) > 0, "Invalid frame")
    if "polygon" in span:
        points = span["polygon"]
        require(len(points) == 4 and all(isfinite(a) and isfinite(b) for a, b in points),
                "Invalid polygon")
        xs, ys = zip(*points)
        box = min(xs), min(ys), max(xs), max(ys)
    else:
        box = span["box"]
    l, t, r, b = box
    require(all(map(isfinite, box)) and l <= r and t <= b, "Invalid box")
    if l == r or t == b or span.get("box_scope") == "table":
        return None
    return [(l - x) / w, (t - y) / h, (r - x) / w, (b - y) / h]


def canonical(text):
    positions = [i for i, c in enumerate(text) if not c.isspace()]
    return "".join(text.split()), positions


def align(value, reference):
    """Only an unambiguous nonspace sequence can point back into pypdf."""
    if not reference:
        return {"status": "unavailable"}
    text, indices = reference
    query = "".join(value.split())
    start = text.find(query)
    if not query or start < 0:
        return {"status": "unmatched"}
    if text.find(query, start + 1) >= 0:
        return {"status": "ambiguous"}
    return dict(status="unique", start=indices[start], end=indices[start + len(query) - 1] + 1)


def partition(ids, nodes, axis):
    """Find whitespace gutters. Touching or overlapping projections stay grouped."""
    groups, edge = [], None
    for key in sorted(ids, key=lambda i: nodes[i]["region"][axis]):
        box = nodes[key]["region"]
        if edge is None or box[axis] > edge:
            groups.append([])
        groups[-1].append(key)
        edge = max(edge or box[axis + 2], box[axis + 2])
    return groups


def reading_order(ids, nodes, frame):
    """Return an order proposal in groups. No order is asserted inside a group."""
    if not ids:
        return []
    if (any(nodes[i]["region"] is None for i in ids)
            or (frame.get("rotation") and frame["units"] == "unrotated_pdf_points")):
        return [ids]
    stack, groups = [ids], []
    while stack:
        current = stack.pop()
        columns = partition(current, nodes, 0)
        bands = columns if len(columns) > 1 else partition(current, nodes, 1)
        if len(bands) == 1:
            groups.append(current)
        else:
            stack.extend(reversed(bands))
    return groups


def index_page(n, outputs, aligned, nodes, review):
    for out in outputs.values():
        validate(out)
    base = outputs.get("pypdf", {})
    ref = canonical(base["text"]) if aligned and base.get("status") == "ok" else None
    entries = {}
    for reader, out in sorted(outputs.items()):
        entry = entries[reader] = dict(status=out["status"], fragments=[])
        if out["status"] == "failed":
            entry["error"] = out["error"]
            review.append(dict(page=n, reader=reader, reason="reader_failed"))
            continue
        if out["status"] == "blank":
            review.append(dict(page=n, reader=reader, reason="blank"))
        entry.update(frame=out["frame"], sha256=out["sha256"])
        coverage = set()
        issues = {}
        for i, s in enumerate(out["spans"]):
            key = f"{n}:{reader}:{i}"
            value = out["text"][s["start"]:s["end"]]
            node = nodes[key] = dict(page=n, reader=reader, span=s.copy(), text=value,
                                     region=bounds(s, out["frame"]))
            entry["fragments"].append(key)
            if reader == "pypdf" or not value.strip():
                continue
            match = node["canonical"] = align(value, ref)
            if match["status"] == "unique":
                coverage.update(range(match["start"], match["end"]))
            else:
                issues.setdefault(match["status"], []).append(key)
        for reason, ids in issues.items():
            review.append(dict(page=n, reader=reader, reason="alignment_" + reason, fragments=ids))
        if reader != "pypdf":
            if reader == "rapidocr" and entry["fragments"]:
                review.append(dict(page=n, reader=reader, reason="verify_ocr", fragments=entry["fragments"]))
            entry["unmapped_native_nonspace"] = (sum(i not in coverage for i in ref[1])
                                                 if ref else None)
            if entry["unmapped_native_nonspace"]:
                review.append(dict(page=n, reader=reader, reason="incomplete_native_coverage"))
            blocks = [i for i in entry["fragments"] if nodes[i]["span"]["kind"] != "cell"]
            entry["order_proposal"] = reading_order(blocks, nodes, out["frame"] or {})
            for group in entry["order_proposal"]:
                if len(group) > 1:
                    review.append(dict(page=n, reason="unresolved_order", fragments=group))
    return dict(page=n, readers=entries)
