"""Repeat the two pinned layout cases and one scanned receipt from raw PDFs."""
import argparse
import json
from pathlib import Path

from services.citations import Verifier, propose
from services.structure import reconstruct

HERE = Path(__file__).parent


def read(path):
    return json.loads(path.read_bytes())


def run(layout, ocr):
    manifest = read(HERE.parent / "phase25c/manifest.json")
    samples = []
    for split in ("eu", "us"):
        row = next(r for r in manifest if r["split"] == split)
        samples.append((row["id"], layout / "inputs", layout / "readers", row["source"], "docling"))
    scan = read(HERE.parent / "phase25b1/cases.json")[0]
    samples.append((scan["id"], ocr / "cases", ocr / "first", scan["pdf"], "rapidocr"))
    for key, docs, reports, source, reader in samples:
        print(key, flush=True)
        report = read(reports / (key + ".json"))
        if report["sha256"] != source:
            raise ValueError("Unexpected reference file")
        index = reconstruct(report)
        result = dict(id=key, reader=reader)
        try:
            verifier = Verifier((docs / (key + ".pdf")).read_bytes(), index, replay_models=True)
        except ValueError as e:
            yield dict(result, replay=False, reason=str(e))
            continue
        result["replay"] = True
        if reader == "rapidocr":
            span = next(k for k, n in index["fragments"].items() if n["reader"] == reader)
            check = verifier.verify_bundle(propose(index, [span]))
            result.update(blockers=check["blockers"])
            assert "verify_ocr" in check["blockers"]
        else:
            rows = [r["cells"] for t in index["tables"] if not t["conflict"] for r in t["rows"]]
            pairs = [(a, b) for row in rows for a, b in zip(row, row[1:])]
            unrelated = next(((a[0], b[0]) for a in rows for b in rows
                              if a[0] != b[0] and not any(a[0] in row and b[0] in row for row in rows)), None)
            if pairs:
                checked = verifier.verify_bundle(propose(index, pairs[0], "neighbors"))
                result["neighbors"] = checked["status"]
                assert "multiple_spans" in checked["blockers"]
            if unrelated:
                try:
                    verifier.verify_bundle(propose(index, unrelated, "neighbors"))
                except ValueError as e:
                    result["crossed_rows"] = str(e)
                else:
                    raise AssertionError("Crossed rows accepted")
        yield result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("layout", type=Path)
    parser.add_argument("ocr", type=Path)
    args = parser.parse_args()
    results = list(run(args.layout, args.ocr))
    print(results)
    out = HERE / "models.json"
    if out.exists():
        assert read(out) == results
    else:
        with out.open("x", encoding="utf8") as f:
            print(json.dumps(results, indent=2), file=f)
