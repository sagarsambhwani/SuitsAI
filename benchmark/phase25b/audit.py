"""Validate private evidence and export only text-free measurements."""
import argparse
from collections import Counter
import json
from pathlib import Path

from services.extraction import MAX_BYTES, NATIVE, READERS, compare_outputs, digest
from .run import read, selected


def evidence(output):
    if output["status"] == "failed":
        assert "text" not in output and output["error"]
        return dict(status="failed", error=output["error"])
    body = output["text"]
    assert output["status"] == ("ok" if body.strip() else "blank")
    assert digest(body) == output["sha256"]
    last = 0
    for s in output["spans"]:
        i, j = s["start"], s["end"]
        assert last <= i < j <= len(body) and not body[last:i].strip()
        assert digest(body[i:j]) == s["sha256"]
        last = j
    assert not body[last:].strip()
    return dict(status=output["status"], chars=len(body), fragments=len(output["spans"]))


def compact(text):
    return "".join(text.split()).casefold()


def score(raw_folder, matched, cases):
    sources = read("manifest")
    supplement = selected()
    expected = {r["id"] for r in sources if not matched or r["id"] in supplement}
    assert {p.stem for p in raw_folder.glob("*.json")} == expected
    for src in sources:
        key = src["id"]
        if key not in expected:
            continue
        report = json.loads((raw_folder / (key + ".json")).read_bytes())
        assert report["sha256"] == src["sha256"]
        if "rejected" in report:
            yield dict(id=key, rejected=report["rejected"])
            continue
        assert report["page_counts"] == dict.fromkeys(NATIVE, src["pages"])
        if matched:
            reference = json.loads((raw_folder.parent / "native" / (key + ".json")).read_bytes())
            assert report["sha256"] == reference["sha256"]
        nums = supplement[key] if matched else list(range(1, src["pages"] + 1))
        assert [p["page"] for p in report["pages"]] == nums
        readers = READERS if matched else NATIVE
        details = []
        for p in report["pages"]:
            items = p["outputs"]
            assert set(items) == set(readers)
            assert compare_outputs(items, report["aligned"]) == p["comparisons"]
            detail = dict(page=p["page"], results={r: evidence(out) for r, out in items.items()},
                          pairs=[[x["exact"], x["same_nonspace"]] for x in p["comparisons"]])
            if matched:
                full = reference["pages"][p["page"] - 1]
                assert full["page"] == p["page"]
                assert all(items[r] == full["outputs"][r] for r in NATIVE)
                checks = [i for i, c in enumerate(cases) if (c["id"], c["page"]) == (key, p["page"])]
                assert checks
                detail["hits"] = {}
                for i in checks:
                    detail["hits"][str(i)] = [name for name, out in items.items()
                                              if out["status"] == "ok" and all(
                                                  compact(t) in compact(out["text"]) for t in cases[i]["terms"])]
            details.append(detail)
        yield dict(id=key, aligned=report["aligned"], errors=report["errors"],
                   versions=report["versions"], details=details)


def summarize(rows, matched, cases):
    supplement = selected()
    m = {src["id"]: src for src in read("manifest") if not matched or src["id"] in supplement}
    assert list(m) == [x["id"] for x in rows]
    readers = READERS if matched else NATIVE
    statuses = {r: Counter() for r in readers}
    hits, checks, visited = {}, Counter(), set()
    agreement = Counter()
    fragments = Counter()
    failures = []
    for row in rows:
        key = row["id"]
        if "rejected" in row:
            assert m[key]["size"] > MAX_BYTES
            failures.append(key)
            continue
        assert row["aligned"]
        nums = supplement[key] if matched else list(range(1, m[key]["pages"] + 1))
        assert [p["page"] for p in row["details"]] == nums
        for p in row["details"]:
            assert set(p["results"]) == set(readers)
            assert len(p["pairs"]) == len(readers) * (len(readers) - 1) // 2
            for name, result in p["results"].items():
                statuses[name][result["status"]] += 1
                fragments[name] += result.get("fragments", 0)
            if not matched:
                raw, normalized = p["pairs"][0]
                if raw is None:
                    agreement["unavailable"] += 1
                elif raw:
                    agreement["exact"] += 1
                elif normalized:
                    agreement["whitespace_only"] += 1
                else:
                    agreement["different"] += 1
            for index, names in p.get("hits", {}).items():
                i = int(index)
                c = cases[i]
                assert i not in visited and key == c["id"] and c["page"] == p["page"]
                assert len(set(names)) == len(names)
                assert all(p["results"][n]["status"] == "ok" for n in names)
                visited.add(i)
                checks[c["group"]] += 1
                hits.setdefault(c["group"], Counter()).update(names)
    if matched:
        assert visited == set(range(len(cases)))
    print("rejected", failures, "files", len(rows), "spans", dict(fragments))
    for name, counts in statuses.items():
        print(name, dict(counts))
    if matched:
        for group, total in checks.items():
            print(group, total, {r: hits[group][r] for r in readers})
    else:
        print("Native pairs", dict(agreement))


def audit(folder, raw=None):
    cases = read("known_checks") + read("fresh_checks")
    manifest = read("manifest")
    assert len(manifest) == len({s["sha256"] for s in manifest}) == len({s["id"] for s in manifest}) == 79
    assert Counter(c["group"] for c in cases) == {"scan": 21, "anchor": 17, "fresh": 8}
    assert {x["id"] for x in read("fresh") if x["size"] <= MAX_BYTES} == {
        c["id"] for c in cases if c["group"] == "fresh"}
    assert len(selected()) == 18 and sum(map(len, selected().values())) == 25
    for matched, name in [(False, "native"), (True, "matched")]:
        path = folder / (name + ".jsonl")
        if raw:
            rows = list(score(raw / name, matched, cases))
        else:
            rows = [json.loads(t) for t in path.read_bytes().splitlines()]
        summarize(rows, matched, cases)
        if raw:
            with path.open("x", encoding="utf8") as f:
                for row in rows:
                    print(json.dumps(row, separators=(",", ":")), file=f)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions for the audit")
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--folder", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    audit(args.folder, args.raw)
