"""Build matched inputs from previously unused ContractNLI test documents."""
import json
from pathlib import Path
from zipfile import ZipFile

from benchmark.phase26b.task import digest
from benchmark.phase26d.external import LABELS, TEST_SHA, fingerprint, require

HERE = Path(__file__).parent
ARMS = ("A", "B", "C")


def read(file):
    return json.loads((HERE / file).read_bytes())


def sample(path):
    with ZipFile(path) as z:
        raw = z.read("contract-nli/test.json")
    require(digest(raw) == TEST_SHA, "Wrong test split")
    data = json.loads(raw)
    prior = set(read("../exposure/phase26d.json")["sources"].values())
    require(len(prior) == 8, "Unexpected exposure ledger")
    used = set(prior)
    for doc in sorted(data["documents"], key=lambda d: (len(d["text"]), d["id"])):
        text = doc["text"]
        source = digest(text.encode())
        if source in used or len(doc["annotation_sets"]) != 1:
            continue
        labels = doc["annotation_sets"][0]["annotations"]
        if {r["choice"] for r in labels.values()} != set(LABELS):
            continue
        keys = sorted(labels, key=lambda k: digest(f"{doc['id']}:{k}".encode()))
        chosen = {next(k for k in keys if labels[k]["choice"] == label) for label in LABELS}
        spans, claims, reference = {}, {}, {}
        last = 0
        for i, (a, b) in enumerate(doc["spans"], 1):
            require(last <= a < b <= len(text) and not text[last:a].strip(), "Source gap")
            spans[str(i)] = text[a:b]
            last = b
        require(not text[last:].strip(), "Missing text")
        for i, k in enumerate((k for k in keys if k in chosen), 1):
            tag = f"claim{i}"
            ids = sorted(j + 1 for j in labels[k]["spans"])
            require(bool(ids) == (labels[k]["choice"] != "NotMentioned"), "Missing reference")
            require(all(spans[str(j)].strip() for j in ids), "Blank reference")
            reference[tag] = dict(hypothesis=k, relation=labels[k]["choice"], spans=ids)
            claims[tag] = data["labels"][k]["hypothesis"]
        relevant = {str(j) for r in reference.values() for j in r["spans"]}
        selected = {k: v for k, v in spans.items() if k in relevant}
        used.add(source)
        yield dict(id=doc["id"], source=source, reference=reference,
                   offsets=doc["spans"], claims=claims, full=spans, evidence=selected)
        if len(used) == len(prior) + 6:
            return


def blind(path):
    parts = [t for doc in sample(path) for t in doc["evidence"].values()]
    return sorted(set(parts), key=lambda s: digest(s.encode()))

ROLES = {"marker", "actor", "action", "scope", "context", "modality", "timing", "object",
         "exception", "trigger", "definition", "lead_in", "method", "condition"}


def structure(text, rules):
    result = []
    start = 0
    for role, end in rules[digest(text.encode())]:
        require(role in ROLES and type(end) is int and start < end <= len(text), "Invalid field")
        result.append({role: text[start:end]})
        start = end
    require("".join(next(iter(v.values())) for v in result) == text, "Text changed")
    return result


def representations(doc, rules):
    return dict(A=doc["full"], B=doc["evidence"],
                C={k: structure(v, rules) for k, v in doc["evidence"].items()})


def prior_check(docs):
    sources = {d["source"] for d in docs}
    require(len(sources) == len(docs) == 6, "Expected six distinct sources")
    for f in (HERE.parent / "exposure").glob("*.json"):
        if f.name != "phase26e.json":
            require(sources.isdisjoint(json.loads(f.read_bytes())["sources"].values()), "Exposed source")
    require(len({d["id"] for d in docs}) == 6, "Repeated document ID")
