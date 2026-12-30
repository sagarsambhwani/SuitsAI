"""Count all prior sources. Only store page numbers and outcomes, never raw quotes."""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from services.citations import Verifier, fingerprint
from services.extraction import extract_pdf
from services.structure import reconstruct

HERE = Path(__file__).parent


def read(path):
    return json.loads(path.read_bytes())


def attempts(index, verifier, page, identity):
    n = page["page"]
    native = page["outputs"]["pypdf"]
    status = native["status"]
    if status != "ok" or not verifier:
        return dict(page=n, status=status, outcome="unavailable")
    body = native["text"]
    start = len(body) - len(body.lstrip())
    text = body[start:start + 160]
    part = dict(page=n, fragment=f"{n}:pypdf:0", reader="pypdf", start=start,
                end=start + len(text), text=text)
    bundle = dict(schema=1, source=index["source"], index=identity, relation="single", parts=[part])
    try:
        result = verifier.verify_bundle(bundle)
        outcome = result["status"]
        blockers = result["blockers"]
    except ValueError as exc:
        outcome = str(exc)
        blockers = []
    altered = deepcopy(bundle)
    altered["parts"][0]["text"] = ("X" if text[0] != "X" else "Y") + text[1:]
    shifted = deepcopy(bundle)
    for k in ("start", "end"):
        shifted["parts"][0][k] += 1
    controls = {}
    for name, proposal in (("quote", altered), ("offset", shifted)):
        try:
            verifier.verify_bundle(proposal)
        except ValueError as exc:
            controls[name] = str(exc)
        else:
            controls[name] = "accepted"
    return dict(page=n, status=status, outcome=outcome, controls=controls, blockers=blockers)


def run(root, manifest):
    for case in manifest:
        key = case["id"]
        print(key, flush=True)
        raw = (root / "docs" / (key + ".pdf")).read_bytes()
        old = read(root / "runs" / "native" / (key + ".json"))
        assert sha256(raw).hexdigest() == old["sha256"] == case["sha256"]
        if "rejected" in old:
            try:
                extract_pdf(raw)
            except ValueError as exc:
                yield dict(id=key, rejected=str(exc), same=str(exc) == old["rejected"])
            else:
                yield dict(id=key, rejected=old["rejected"], same=False)
            continue
        index = reconstruct(old)
        identity = fingerprint(index)
        try:
            verifier = Verifier(raw, index)
            error = None
        except ValueError as exc:
            verifier, error = None, str(exc)
        yield dict(id=key, error=error,
                   pages=[attempts(index, verifier, page, identity) for page in old["pages"]])


def summarize(rows, manifest):
    assert len(manifest) == len({r["sha256"] for r in manifest}) == 79
    assert [r["id"] for r in rows] == [r["id"] for r in manifest]
    archived = [json.loads(line) for line in (HERE.parent / "phase25b/native.jsonl").read_bytes().splitlines()]
    assert len(archived) == len(rows)
    counts, controls, blockers = Counter(), Counter(), Counter()
    for row, old in zip(rows, archived, strict=True):
        assert row["id"] == old["id"]
        if "rejected" in old:
            assert old["rejected"] == row["rejected"]
            counts["same_rejection" if row["same"] else "changed_rejection"] += 1
            continue
        counts["index_changed" if row["error"] else "index_reproduced"] += 1
        for page, previous in zip(row["pages"], old["details"], strict=True):
            assert page["page"] == previous["page"]
            assert page["status"] == previous["results"]["pypdf"]["status"]
            counts[page["status"]] += 1
            counts[page["outcome"]] += 1
            if page["status"] == "ok" and not row["error"]:
                assert set(page["controls"]) == {"quote", "offset"}
                assert {"layout_unavailable", "incomplete_reader_evidence"} <= set(page["blockers"])
                for name, outcome in page["controls"].items():
                    allowed = {"accepted", "Quote or metadata differs from source"}
                    if name == "offset":
                        allowed.add("Invalid reader offsets")
                    assert outcome in allowed
                    controls[(name, "accepted" if outcome == "accepted" else "rejected")] += 1
                blockers.update(page["blockers"])
            else:
                assert page["outcome"] == "unavailable" and not page.get("controls")
    print(counts)
    print(controls)
    print(blockers)
    return (not counts["changed_rejection"] and not counts["index_changed"]
            and counts["ok"] == counts["reproduced"] > 0
            and all(controls[name, "rejected"] == counts["ok"] for name in ("quote", "offset")))


def check_controls():
    layouts = read(HERE.parent / "phase25c/manifest.json")
    samples = read(HERE / "models.json")
    assert len(samples) == 3
    for split, result in zip(("eu", "us"), samples[:2], strict=True):
        assert result["id"] == next(row["id"] for row in layouts if row["split"] == split)
        assert result["reader"] == "docling" and result["replay"] is True
        assert result["neighbors"] == "reproduced" and result["crossed_rows"] == "Unsupported relationship"
    scan = samples[2]
    assert scan["id"] == read(HERE.parent / "phase25b1/cases.json")[0]["id"]
    assert scan["reader"] == "rapidocr" and scan["replay"] is True
    assert {"verify_ocr", "noncanonical_reader"} <= set(scan["blockers"])
    bridge = read(HERE / "bridge.json")
    assert bridge["status"] == "reproduced" and not bridge["blockers"] and bridge["delivered"] is True
    print("Two row controls, OCR hold and the clean PDF handoff match the archived expectations.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path)
    args = parser.parse_args()
    sources = read(HERE.parent / "phase25b/manifest.json")
    out = HERE / "native.jsonl"
    if args.raw:
        results = list(run(args.raw, sources))
    else:
        results = [json.loads(line) for line in out.read_bytes().splitlines()]
    passed = summarize(results, sources)
    check_controls()
    if args.raw:
        if out.exists():
            assert results == [json.loads(line) for line in out.read_bytes().splitlines()]
        else:
            with out.open("x", encoding="utf8") as f:
                for item in results:
                    print(json.dumps(item, separators=(",", ":")), file=f)
    raise SystemExit(0 if passed else 1)
