"""Offline, source-bound structure proposals. No review or citation side effects."""
from .index import index_page, pages
from .links import continuations, note_links, segment


def reconstruct(report):
    count, selected = pages(report)
    nodes, review = {}, []
    missing = sorted(set(range(1, count + 1)) - set(selected))
    if missing:
        review.append(dict(reason="pages_not_supplied", pages=missing))
    if not report["aligned"]:
        review.append(dict(reason="page_counts_disagree"))
    index = [index_page(n, selected[n], report["aligned"], nodes, review) for n in sorted(selected)]
    tables, sections, stream, refs, definitions = segment(index, nodes, review)
    notes = []
    if report["aligned"]:
        notes = note_links(nodes, stream, refs, definitions, review)
        continuations(tables, nodes, stream, review)
    return dict(schema=1, source=report["sha256"], versions=report["versions"],
                counts=report["page_counts"], errors=report["errors"], pages=index,
                fragments=nodes, tables=tables, sections=sections, notes=notes, review=review)
