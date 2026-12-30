"""Optional local evidence check, after strict Phase 25D replay."""
from collections import defaultdict
import re
from unicodedata import category

from services.review.compare import SCOPE, clean
from services.structure.links import END

from . import Verifier


READERS = ("pymupdf", "docling")
LOCAL = {"alignment_ambiguous", "alignment_unmatched", "incomplete_native_coverage",
         "unresolved_order", "table_context"}
NEGATION = re.compile(r"\b(?:not|never|without|no)\b", re.I)


def _unique(text, quote):
    return text.find(quote) == text.rfind(quote) >= 0


def _contains(node, start, end):
    mapping = node.get("canonical", {})
    return mapping.get("status") == "unique" and mapping["start"] <= start and end <= mapping["end"]


def _anchors(index, part, reasons):
    """Require the exact same characters at the mapped location in both reader streams."""
    nodes = index["fragments"]
    body = nodes[part["fragment"]]["text"]
    quote, start, end = part["text"], part["start"], part["end"]
    if not _unique(body, quote):
        reasons.add("repeated_native_text")
    # Never accept an excerpt clipped through a word or a formatted quantity.
    for cut in (start, end):
        if 0 < cut < len(body):
            left, right = body[cut-1], body[cut]
            if ((left.isalnum() and right.isalnum())
                    or (left.isdigit() and right in "%‰")
                    or (right.isdigit() and (category(left) == "Sc" or left in "+-−"))
                    or re.search(r"\d[.,]\d", body[max(0, cut-2):cut+1])
                    or re.search(r"\d[.,]\d", body[cut-1:cut+2])):
                reasons.add("clipped_token")
    anchors = {}
    for reader in READERS:
        candidates = [(key, node) for key, node in nodes.items()
                      if node["page"] == part["page"] and node["reader"] == reader]
        matches = [(key, node) for key, node in candidates if quote in node["text"]]
        if len(matches) != 1 or not _unique(matches[0][1]["text"], quote):
            reasons.add("missing_or_repeated_support")
            continue
        key, node = matches[0]
        if not _contains(node, start, end) or not node["region"]:
            reasons.add("unlocated_support")
            continue
        anchors[reader] = key
    return anchors


def _dependencies(index, anchors, reasons):
    """Follow explicit section, note, header and row links, without joining text."""
    nodes = index["fragments"]
    edges = defaultdict(set)
    for section in index["sections"]:
        for member in section["members"]:
            edges[member].add(section["heading"])
    for note in index["notes"]:
        a, b = note["reference"], note["definition"]
        edges[a].add(b)
        edges[b].add(a)
    for table in index["tables"]:
        for link in table["bindings"]:
            edges[link["cell"]].update(link["headers"])
        for row in table["rows"]:
            # Linear size even when a rendered row has many columns.
            head, *others = row["cells"]
            for other in others:
                edges[head].add(other)
                edges[other].add(head)
    active = set(anchors.values())
    queue = list(active)
    while queue:
        key = queue.pop()
        for nxt in edges[key] - active:
            active.add(nxt)
            queue.append(nxt)
    for key in active:
        node = nodes[key]
        if node["span"]["kind"] == "cell":
            reasons.add("table_context")
        if node["span"]["kind"] == "footnote":
            reasons.add("note_context")
        if node["span"]["kind"] == "section_header":
            mapping = node["canonical"]
            if (mapping["status"] != "unique" or not node["region"] or
                    not any(other["page"] == node["page"] and other["reader"] == "pymupdf"
                            and _contains(other, mapping["start"], mapping["end"])
                            for other in nodes.values())):
                reasons.add("unverified_heading")
    return active


def _overlaps(a, b):
    return (max(a[0], b[0]) < min(a[2], b[2])
            and max(a[1], b[1]) < min(a[3], b[3]))


def _touches(node, active, nodes):
    for key in active:
        ref = nodes[key]
        if ref["page"] != node["page"]:
            continue
        a, b = node.get("canonical", {}), ref.get("canonical", {})
        if (a.get("status") == b.get("status") == "unique"
                and max(a["start"], b["start"]) < min(a["end"], b["end"])):
            return True
        if node["reader"] == ref["reader"]:
            if not node["region"] or not ref["region"] or _overlaps(node["region"], ref["region"]):
                return True
    return False


def _qualification(index, part, active):
    """Keep scope cues in the supporting material and adjacent native lines visible."""
    nodes = index["fragments"]
    text = nodes[part["fragment"]]["text"]
    start = text.rfind("\n", 0, part["start"]) + 1
    end = text.find("\n", part["end"])
    end = len(text) if end < 0 else end
    context = [text[start:end], *(nodes[k]["text"] for k in active)]
    if start:
        context.append(text[:start].rstrip().split("\n")[-1])
    if end < len(text):
        context.append(text[end:].lstrip().split("\n")[0])
    page = part["page"]
    for adjacent, at_edge in ((page-1, not text[:start].strip()), (page+1, not text[end:].strip())):
        if at_edge:
            other = nodes.get(f"{adjacent}:pypdf:0")
            if other and other["text"].strip():
                line = -1 if adjacent < page else 0
                context.append(other["text"].strip().splitlines()[line])
    return any(SCOPE.search(clean(value)) or END.search(value) or NEGATION.search(value)
               for value in context)


def assess_scope(index, parts, baseline):
    """Only explicitly localized warning classes can be moved to the advisory list."""
    reasons = set(baseline)
    trace = dict(page_blockers=sorted(reasons), support={}, dependencies=[], advisory=[])
    if len(parts) != 1 or parts[0]["reader"] != "pypdf":
        return sorted(reasons), trace
    part = parts[0]
    nodes = index["fragments"]
    anchors = _anchors(index, part, reasons)
    trace["support"] = anchors
    if len(anchors) != len(READERS):
        return sorted(reasons), trace
    active = _dependencies(index, anchors, reasons)
    trace["dependencies"] = sorted(active - set(anchors.values()))
    if _qualification(index, part, active):
        reasons.add("scope_requires_review")
    # A table hold can be localized only with positive evidence of separation.
    if "table_context" in reasons:
        cells = [k for t in index["tables"] if t["page"] == part["page"] for k in t["cells"]]
        if cells and all(k not in active and not _touches(nodes[k], active, nodes) for k in cells):
            reasons.remove("table_context")
            trace["advisory"].append(dict(reason="table_context", fragments=cells))
    for reason in sorted((LOCAL - {"table_context"}) & set(baseline)):
        relevant = False
        found = False
        for item in index["review"]:
            if item["reason"] != reason:
                continue
            keys = [k for k in item.get("fragments", []) if nodes[k]["page"] == part["page"]]
            if item.get("page") != part["page"] and not keys:
                continue
            found = True
            if reason == "incomplete_native_coverage":
                local = item.get("reader") not in anchors
            else:
                local = not keys or any(k in active or _touches(nodes[k], active, nodes) for k in keys)
            if local:
                relevant = True
            else:
                trace["advisory"].append(dict(reason=reason, reader=item.get("reader"), fragments=keys))
        if found and not relevant:
            reasons.discard(reason)
    trace["advisory"].sort(key=lambda item: item["reason"])
    return sorted(reasons), trace


class EvidenceVerifier(Verifier):
    """Opt-in eligibility for displaying a literal quote, never a decision about its meaning."""

    def verify_bundle(self, bundle):
        result = super().verify_bundle(bundle)
        result["blockers"], result["scope"] = assess_scope(
            self._index, result["evidence"]["parts"], result["blockers"])
        return result
