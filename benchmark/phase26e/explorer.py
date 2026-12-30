"""Generate a local, read-only case explorer from the archived answers and source dataset."""
import argparse
import json
from pathlib import Path

from .audit import ALL, audit, records
from .inputs import HERE, read, representations, require, sample
from .run import MODEL


def build(dataset, output):
    rows = records(HERE / "responses.jsonl")
    report = audit(rows, dataset)
    require(report == read("results.json"), "Unreconciled archive")
    docs = []
    for d in sample(dataset):
        claims = []
        for name, ref in d["reference"].items():
            key = str(d["id"]) + "/" + ref["hypothesis"]
            claims.append(dict(key=key, text=d["claims"][name], reference=ref,
                               answers={m: {arm: details[key] for arm, details in report[m]["details"].items()}
                                        for m in ALL}))
        docs.append(dict(id=d["id"], claims=claims, source=representations(d, read("fields.json"))))
    data = dict(docs=docs, default=MODEL, stats={m: report[m]["summary"] for m in ALL})
    encoded = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
    template = (HERE / "explorer.html").read_text(encoding="utf8")
    with output.open("x", encoding="utf8") as f:
        f.write(template.replace("__RUN_DATA__", encoded))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.dataset, args.output)
