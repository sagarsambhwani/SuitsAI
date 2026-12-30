"""Replay a private 25C index against original bytes. No finding or review side effects."""
from hashlib import sha256
import json

from services.extraction import NATIVE, READERS, extract_pdf
from services.structure import reconstruct

MAX_QUOTE = 1400
RELATIONS = {"single", "context", "neighbors", "header", "note", "section"}


def fingerprint(value):
    body = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(body.encode()).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def _slice(index, key, start=None, end=None):
    require(isinstance(key, str) and key in index["fragments"], "Unknown fragment")
    node = index["fragments"][key]
    source = node["span"]
    left, right = source["start"], source["end"]
    if start is None and end is None:
        start, end = left, right
    require(type(start) is type(end) is int and left <= start < end <= right,
            "Invalid reader offsets")
    text = node["text"][start-left:end-left]
    require(text.strip() and len(text) == end - start, "Empty or truncated quote")
    return dict(fragment=key, reader=node["reader"], page=node["page"],
                start=start, end=end, text=text)


def propose(index, selections, relation="single"):
    """Each selection is a fragment ID or (ID, absolute start, absolute end)."""
    parts = []
    for choice in selections:
        if isinstance(choice, str):
            parts.append(_slice(index, choice))
        else:
            require(isinstance(choice, (tuple, list)) and len(choice) == 3, "Invalid selection")
            parts.append(_slice(index, *choice))
    require(parts and relation in RELATIONS, "Empty selection or unknown relation")
    return dict(schema=1, source=index["source"], index=fingerprint(index),
                relation=relation, parts=parts)


def _relation(index, kind, ids):
    """Check directional links, never proximity or wording guessed by a proposer."""
    if kind == "single":
        return len(ids) == 1
    if kind == "context":
        return len(ids) > 1
    if len(ids) != 2:
        return False
    a, b = ids
    if kind == "note":
        return any(t["reference"] == a and t["definition"] == b for t in index["notes"])
    if kind == "section":
        return any(s["heading"] == a and b in s["members"] for s in index["sections"])
    for table in index["tables"]:
        if table["conflict"]:
            continue
        if kind == "header" and any(a in link["headers"] and link["cell"] == b
                                    for link in table["bindings"]):
            return True
        if kind == "neighbors":
            for row in table["rows"]:
                if (a, b) in zip(row["cells"], row["cells"][1:]):
                    return True
    return False


def _blockers(index, parts):
    reasons = set()
    selected = {s["page"] for s in parts}
    nodes = index["fragments"]
    if len(parts) != 1:
        reasons.add("multiple_spans")
    for part in parts:
        if part["reader"] != "pypdf":
            reasons.add("noncanonical_reader")
        if len(part["text"]) > MAX_QUOTE:
            reasons.add("overlength")
    for page in index["pages"]:
        if page["page"] in selected:
            for reader in (*NATIVE, "docling"):
                if page["readers"].get(reader, {}).get("status") != "ok":
                    reasons.add("incomplete_reader_evidence")
    for item in index["review"]:
        affected = {nodes[key]["page"] for key in item.get("fragments", [])}
        if "page" in item:
            affected.add(item["page"])
        if not affected or affected & selected:
            reasons.add(item["reason"])
    if any(t["page"] in selected for t in index["tables"]):
        reasons.add("table_context")
    if any(nodes[n["reference"]]["page"] in selected for n in index["notes"]):
        reasons.add("note_context")
    if index["errors"]:
        reasons.add("reader_error")
    return sorted(reasons)


class Verifier:
    """One fresh replay per PDF and selected reader configuration, shared by a batch."""

    def __init__(self, raw, index, *, replay_models=False):
        require(type(raw) is bytes and index["source"] == sha256(raw).hexdigest(),
                "Source identity changed")
        pages = index["pages"]
        require(pages, "No pages")
        readers = set(pages[0]["readers"])
        require(readers and readers <= set(READERS)
                and all(set(p["readers"]) == readers for p in pages), "Inconsistent readers")
        require(replay_models or readers <= set(NATIVE), "Model replay requires explicit opt-in")
        roles = any("column_header" in n["span"] for n in index["fragments"].values())
        fresh = extract_pdf(raw, readers=[r for r in READERS if r in readers],
                            pages=[p["page"] for p in pages], layout_roles=roles)
        self._index = reconstruct(fresh)
        self._digest = fingerprint(self._index)
        require(self._digest == fingerprint(index), "Index differs from fresh PDF replay")

    def verify_bundle(self, bundle):
        """Rebuild the request from trusted slices and reject any other representation."""
        require(isinstance(bundle, dict) and bundle.get("source") == self._index["source"]
                and bundle.get("index") == self._digest, "Evidence identity changed")
        kind = bundle.get("relation")
        require(isinstance(kind, str) and kind in RELATIONS, "Unknown relation")
        parts = bundle.get("parts")
        require(isinstance(parts, list) and parts, "Missing evidence")
        exact, ids = [], []
        for item in parts:
            require(isinstance(item, dict), "Invalid part")
            key = item.get("fragment")
            full = _slice(self._index, key)
            quote = _slice(self._index, key, item.get("start"), item.get("end"))
            if kind not in ("single", "context"):
                require(quote == full, "Relations require complete fragments")
            ids.append(key)
            exact.append(quote)
        expected = dict(schema=1, source=self._index["source"], index=self._digest,
                        relation=kind, parts=exact)
        require(fingerprint(expected) == fingerprint(bundle), "Quote or metadata differs from source")
        require(len(set(ids)) == len(ids), "Duplicate evidence")
        require([p["page"] for p in exact] == sorted(p["page"] for p in exact),
                "Pages out of order")
        if kind == "context":
            for left, right in zip(exact, exact[1:]):
                if left["page"] == right["page"]:
                    require(left["reader"] == right["reader"] and left["end"] <= right["start"],
                            "Unordered or overlapping context")
        require(_relation(self._index, kind, ids), "Unsupported relationship")
        blockers = _blockers(self._index, exact)
        return dict(status="reproduced", evidence=expected, blockers=blockers)

    def as_citation(self, bundle, document):
        """Return the existing review type only after both verification paths succeed."""
        result = self.verify_bundle(bundle)
        require(not result["blockers"], "Review required: " + ", ".join(result["blockers"]))
        require(document is not None and document.id and document.digest == self._index["source"],
                "Wrong target document")
        from services.review.workflow import Citation

        part, = result["evidence"]["parts"]
        citation = Citation(document.id, document.digest, part["page"], part["start"], part["text"])
        citation.verify(document)
        return citation


def verify_pair(rule_source, rule, policy_source, policy):
    """The caller supplies the expected source for each side independently."""
    verified_rule = rule_source.verify_bundle(rule)
    verified_policy = policy_source.verify_bundle(policy)
    require(verified_rule["evidence"]["source"] != verified_policy["evidence"]["source"],
            "Select distinct documents")
    return dict(rule=verified_rule, policy=verified_policy)
