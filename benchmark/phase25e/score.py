"""Use visual labels only after the source has been independently replayed."""
from copy import deepcopy

from services.citations import propose


def compact(text):
    return "".join(text.split())


def location(body, quote):
    start = body.find(quote)
    if start < 0:
        return "spacing" if compact(quote) in compact(body) else "absent"
    if body.find(quote, start + 1) >= 0:
        return "multiple"
    return "unique"


def text_probe(probe, page, index, verifier, document):
    number, label, target = probe
    readers = {}
    for name, output in page.items():
        readers[name] = (location(output["text"], target) if output["status"] == "ok"
                         else output["status"])
    result = dict(page=number, label=label, readers=readers)
    if readers["pypdf"] != "unique":
        return dict(result, stage="canonical_" + readers["pypdf"])
    if not index:
        return dict(result, stage="structure")
    if not verifier:
        return dict(result, stage="replay")
    start = page["pypdf"]["text"].index(target)
    choice = (f"{number}:pypdf:0", start, start + len(target))
    try:
        request = propose(index, [choice])
        checked = verifier.verify_bundle(request)
    except ValueError:
        return dict(result, stage="quote")
    assert checked["evidence"]["parts"][0]["text"] == target
    altered = deepcopy(request)
    altered["parts"][0]["text"] = ("X" if target[0] != "X" else "Y") + target[1:]
    try:
        verifier.verify_bundle(altered)
    except ValueError:
        result["mutation_rejected"] = True
    else:
        result["mutation_rejected"] = False
    result["blockers"] = checked["blockers"]
    try:
        citation = verifier.as_citation(request, document)
        citation.verify(document)
    except ValueError:
        return dict(result, stage="hold" if checked["blockers"] else "target")
    assert not checked["blockers"] and citation.text == target
    return dict(result, stage="delivered")


def pair_probe(pair, index, verifier):
    page, label, left, right = pair
    result = dict(page=page, label=label)
    if not index:
        return dict(result, stage="structure")
    cells = [(key, compact(n["text"])) for key, n in index["fragments"].items()
             if n["page"] == page and n["reader"] == "docling" and n["span"]["kind"] == "cell"]
    matches = [[key for key, body in cells if body == compact(t)] for t in (left, right)]
    result["counts"] = [len(options) for options in matches]
    if result["counts"] != [1, 1]:
        return dict(result, stage="cell_identity")
    if not verifier:
        return dict(result, stage="replay")
    keys = [options[0] for options in matches]
    try:
        checked = verifier.verify_bundle(propose(index, keys, "neighbors"))
    except ValueError:
        return dict(result, stage="relationship")
    assert "multiple_spans" in checked["blockers"]
    return dict(result, stage="reproduced")


def score(labels, pages, index, verifier, document):
    probes = []
    for probe in labels["probes"]:
        number, label, _ = probe
        if number in pages:
            probes.append(text_probe(probe, pages[number], index, verifier, document))
        else:
            probes.append(dict(page=number, label=label, readers={}, stage="missing_page"))
    pairs = [pair_probe(p, index, verifier) for p in labels.get("pairs", [])]
    return dict(probes=probes, pairs=pairs)
