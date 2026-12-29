"""Structural observations only. No content is corrected or concatenated."""
from collections import defaultdict
import re

from .index import require


def extent(span, name):
    a, b = span[name]
    require(type(a) is type(b) is int and 0 <= a < b, "Invalid cell extent")
    return a, b


def table_graph(page, name, ids, nodes, review):
    rows = defaultdict(list)
    budget = 0
    for key in ids:
        span = nodes[key]["span"]
        a, b = extent(span, "rows")
        extent(span, "columns")
        budget += b - a
        require(budget <= 100_000, "Unreasonable table expansion")
        for row in range(a, b):
            rows[row].append(key)

    def columns(key):
        return nodes[key]["span"]["columns"]

    grid = []
    invalid = set()
    for number, keys in sorted(rows.items()):
        keys.sort(key=columns)
        overlap = any(columns(x)[1] > columns(y)[0] for x, y in zip(keys, keys[1:]))
        if overlap:
            invalid.update(keys)
            review.append(dict(reason="overlapping_cells", fragments=keys))
        grid.append(dict(index=number, cells=keys, conflict=overlap))
    bindings = []
    headers = [i for i in ids if nodes[i]["span"].get("column_header")]
    stubs = [i for i in ids if nodes[i]["span"].get("row_header")]
    missing = []
    for key in ids:
        if key in invalid or key in headers or key in stubs:
            continue
        s = nodes[key]["span"]
        for axis, options, across, along in (("column", headers, "columns", "rows"),
                                             ("row", stubs, "rows", "columns")):
            targets, partial = [], []
            l, r = s[across]
            for h in options:
                label = nodes[h]["span"]
                a, b = label[across]
                if b <= l or r <= a or label[along][1] > s[along][0]:
                    continue
                if a <= l and r <= b and h not in invalid:
                    targets.append(h)
                else:
                    partial.append(h)
            if partial:
                review.append(dict(reason="ambiguous_" + axis + "_header", fragments=[key, *targets, *partial]))
            elif targets:
                bindings.append(dict(cell=key, axis=axis, headers=sorted(targets, key=lambda h: nodes[h]["span"][along]),
                                     basis="model_role_and_containing_span"))
            elif axis == "column":
                missing.append(key)
    if missing:
        review.append(dict(reason="no_column_header", fragments=missing))
    return dict(page=page, table=name, cells=ids, rows=grid, bindings=bindings,
                columns=max(columns(k)[1] for k in ids), conflict=bool(invalid))


MARKER = r"(?:\[\d+\]|\*+|†+|‡+|[⁰¹²³⁴⁵⁶⁷⁸⁹]+)"
START = re.compile("^(" + MARKER + r")(?=\s|$)")
END = re.compile("(" + MARKER + r")(?=\s|$|[.,)])")


def segment(pages, nodes, review):
    """Use explicit Docling labels and its stream order. Never invent a section level."""
    tables, sections = [], []
    refs, definitions = defaultdict(list), defaultdict(list)
    stream = []
    for page in pages:
        n = page["page"]
        layout = page["readers"].get("docling", {})
        if layout.get("status") != "ok":
            review.append(dict(page=n, reason="layout_unavailable"))
            continue
        groups = defaultdict(list)
        section = None
        for key in layout["fragments"]:
            node = nodes[key]
            s = node["span"]
            kind = s["kind"]
            stream.append(key)
            if kind in ("page_header", "page_footer"):
                continue
            if kind == "section_header":
                section = dict(heading=key, members=[], basis="page_local_layout_order")
                sections.append(section)
            elif section and kind != "footnote":
                section["members"].append(key)
            if kind == "cell":
                groups[s["table"]].append(key)
            if kind == "footnote":
                marker = START.match(node["text"].strip())
                if marker:
                    definitions[marker[1]].append(key)
                else:
                    review.append(dict(reason="unmarked_note", fragments=[key]))
            else:
                for m in END.finditer(node["text"]):
                    refs[m[1]].append(key)
        for name, ids in groups.items():
            tables.append(table_graph(n, name, ids, nodes, review))
    return tables, sections, stream, refs, definitions


def note_links(nodes, stream, refs, definitions, review):
    """A marker needs both a forward definition and an unambiguous reverse match."""
    position = {key: i for i, key in enumerate(stream)}
    scopes, section = {}, 0
    for key in stream:
        if nodes[key]["span"]["kind"] == "section_header":
            section += 1
        scopes[key] = section
    links = []
    for marker in sorted(refs.keys() | definitions.keys()):
        targets, sources = defaultdict(list), defaultdict(list)
        for a in refs[marker]:
            for b in definitions[marker]:
                if (0 <= nodes[b]["page"] - nodes[a]["page"] <= 1
                        and position[a] < position[b] and scopes[a] == scopes[b]):
                    targets[a].append(b)
                    sources[b].append(a)
        for a in dict.fromkeys(refs[marker]):
            dest = targets[a]
            if len(dest) != 1 or len(sources[dest[0]]) != 1:
                review.append(dict(reason="ambiguous_note" if dest else "unresolved_note",
                                   fragments=[a, *dict.fromkeys(dest)]))
            elif nodes[a]["page"] != nodes[dest[0]]["page"]:
                review.append(dict(reason="possible_next_page_note", fragments=[a, dest[0]]))
            else:
                links.append(dict(reference=a, definition=dest[0], basis="unique_marker_and_section"))
        for b in definitions[marker]:
            if not sources[b]:
                review.append(dict(reason="orphan_note", fragments=[b]))
    return links


def continuations(tables, nodes, stream, review):
    """Only propose boundaries. Matching repeated headers can also start a new table."""
    positions = {key: i for i, key in enumerate(stream)}
    for left, right in zip(tables, tables[1:]):
        if left["page"] + 1 != right["page"]:
            continue
        a, b = left["cells"][-1], right["cells"][0]
        between = stream[positions[a]+1:positions[b]]
        blocked = []
        if left["conflict"] or right["conflict"]:
            blocked.append("overlapping_cells")
        if any(nodes[i]["span"]["kind"] not in ("page_footer", "page_header") for i in between):
            blocked.append("intervening_content")
        if left["columns"] != right["columns"]:
            blocked.append("column_count")

        def header(t):
            return [(nodes[i]["span"]["columns"], nodes[i]["text"]) for i in t["cells"]
                    if nodes[i]["span"].get("column_header")]

        first, second = header(left), header(right)
        if first and second and first != second:
            blocked.append("different_headers")
        before, after = left["rows"][-1]["cells"], right["rows"][0]["cells"]
        if blocked:
            review.append(dict(reason="blocked_table_boundary", fragments=before + between + after,
                               barriers=blocked))
            continue
        aligned = len(before) == len(after) and all(
            nodes[x]["span"]["columns"] == nodes[y]["span"]["columns"]
            and nodes[x]["region"] and nodes[y]["region"]
            and max(nodes[x]["region"][0], nodes[y]["region"][0])
            < min(nodes[x]["region"][2], nodes[y]["region"][2])
            for x, y in zip(before, after))
        if aligned or (first and first == second):
            review.append(dict(reason="possible_table_continuation", fragments=before + after,
                               basis="repeated_headers" if first and first == second else "column_overlap"))
        else:
            review.append(dict(reason="unresolved_table_boundary", fragments=before + after,
                               basis="insufficient_geometry"))
