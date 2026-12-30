"""Paired replay on preserved 25E snapshots and new whole PDFs. No database access."""
import argparse
import json
import os
from hashlib import sha256
from pathlib import Path

from benchmark.phase25e.run import HERE as OLD, READERS, read, selected, write
from benchmark.phase25e.score import score
from services.citations import Verifier, propose
from services.citations.scope import EvidenceVerifier
from services.extraction import extract_pdf
from services.extraction.inventory import check_inventory
from services.inspection import capture_source
from services.review.documents import ingest
from services.structure import reconstruct

HERE = Path(__file__).parent


def fresh_sources():
    candidates = read(HERE / "sources.json")
    prior = {s["sha256"] for s in read(OLD / "sources.json") if "sha256" in s}
    for f in (HERE.parent / "exposure").glob("*.json"):
        prior.update(read(f)["sources"].values())
    prior.update(s["sha256"] for s in read(HERE.parent / "phase25b/manifest.json"))
    for f in ("phase25b1/cases.json", "phase25c/manifest.json"):
        prior.update(s["source"] for s in read(HERE.parent / f))
    fresh = [s for s in candidates if s["selected"]]
    assert len(fresh) == len({s["sha256"] for s in fresh}) == 4
    assert prior.isdisjoint(s["sha256"] for s in fresh)
    for group in ("bank", "rbi"):
        pool = [s for s in candidates if s["group"] == group and "error" not in s and not s["seen"]]
        assert [s for s in fresh if s["group"] == group] == sorted(pool, key=lambda s: s["pages"])[:2]
    labels = read(HERE / "labels.json")
    assert set(labels) == {s["id"] for s in fresh}
    assert all(len(item["probes"]) == 2 for item in labels.values())
    return fresh


class Paired(EvidenceVerifier):
    """Only the experiment switches arms. Both use the same freshly verified index."""
    baseline = True

    def verify_bundle(self, bundle):
        if self.baseline:
            return Verifier.verify_bundle(self, bundle)
        return super().verify_bundle(bundle)


def process(source, root, output, *, archive=None):
    key = source["id"]
    print(key, "inspect", flush=True)
    raw = (root / (key + ".pdf")).read_bytes()
    assert len(raw) == source["size"] and sha256(raw).hexdigest() == source["sha256"]
    folder = output / key
    folder.mkdir()
    prior = root / "trial" / key
    if archive:
        inventory = read(prior / "inventory.json")
        report = read(prior / "readers.json")
        index = read(prior / "index.json")
        assert read(prior / "outcome.json") == archive
        assert reconstruct(report) == index
    else:
        inventory = capture_source(raw)
        write(folder / "inventory.json", inventory)
        report = extract_pdf(raw, readers=READERS, layout_roles=True)
        write(folder / "readers.json", report)
        index = reconstruct(report)
        write(folder / "index.json", index)
    assert inventory["sha256"] == report["sha256"] == index["source"] == source["sha256"]
    delta = check_inventory(inventory, report)
    pages = {p["page"]: p["outputs"] for p in report["pages"]}
    result = dict(id=key, cohort="regression" if archive else "fresh",
                  inspected=len(inventory["pages"]), counts=inventory["page_counts"],
                  partial=[inventory["partial"], report["partial"]], versions=report["versions"],
                  statuses=[{k: v["status"] for k, v in p.items()} for p in pages.values()],
                  disagreements=[d["page"] for d in delta if any(d["nonspace_delta"].values())],
                  errors={})
    print(key, "replay", flush=True)
    verifier = document = None
    try:
        verifier = Paired(raw, index, replay_models=True)
    except ValueError as exc:
        result["errors"]["replay"] = str(exc)
    try:
        document = ingest(key + ".pdf", raw)
    except ValueError as exc:
        result["errors"]["ingest"] = str(exc)
    labels = read((OLD if archive else HERE) / "labels.json")[key]
    result["page"] = score(labels, pages, index, verifier, document)
    if archive:
        result["baseline_matches_archive"] = all(
            result["page"][k] == archive[k] for k in ("probes", "pairs"))
    if verifier:
        verifier.baseline = False
    result["local"] = score(labels, pages, index, verifier, document)
    for probe, (number, name, target) in zip(result["local"]["probes"], labels["probes"], strict=True):
        if "blockers" not in probe:
            continue
        start = pages[number]["pypdf"]["text"].index(target)
        request = propose(index, [(f"{number}:pypdf:0", start, start + len(target))])
        verified = verifier.verify_bundle(request)
        assert verified["blockers"] == probe["blockers"] and name == probe["label"]
        probe["scope"] = verified["scope"]
    write(folder / "outcome.json", result)
    print(key, [p["stage"] for p in result["local"]["probes"]], flush=True)


if __name__ == "__main__":
    if not __debug__ or os.environ.get("HF_HUB_OFFLINE") != "1":
        raise RuntimeError("Enable assertions and use offline weights")
    cli = argparse.ArgumentParser()
    cli.add_argument("old", type=Path, help="25E PDF folder containing trial/")
    cli.add_argument("new", type=Path, help="26 PDF folder")
    cli.add_argument("out", type=Path, help="new private folder")
    args = cli.parse_args()
    args.out.mkdir()
    original = {r["id"]: r for r in read(OLD / "results.json")}
    for source in fresh_sources():
        process(source, args.new, args.out)
    for source in selected():
        process(source, args.old, args.out, archive=original[source["id"]])
