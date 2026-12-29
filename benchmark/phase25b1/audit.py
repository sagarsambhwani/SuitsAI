"""Score a locked sample and replay measurements without publishing receipt text."""
import argparse
from collections import Counter
import json
from unicodedata import normalize

import pymupdf

from benchmark.phase25b.audit import evidence
from services.extraction.models import DPI, MAX_PIXELS
from .run import DATA, HERE, digest, read, receipts, sources


def clean(text):
    return " ".join(normalize("NFC", text).casefold().split())


def edits(ref, hyp):
    from rapidfuzz.distance import Levenshtein
    ops = Counter(o.tag for o in Levenshtein.editops(ref, hyp))
    return dict(reference=len(ref), predicted=len(hyp), insert=ops["insert"],
                delete=ops["delete"], replace=ops["replace"])


def scan(row, text):
    ref = clean(" ".join(row["words"]))
    hyp = clean(text)
    assert ref and all(row["entities"][k] for k in ("total", "date"))
    a, b = ref.split(), hyp.split()
    result = dict(chars=edits(ref, hyp), words=edits(a, b),
                  missing=sum((Counter(a) - Counter(b)).values()),
                  extra=sum((Counter(b) - Counter(a)).values()))
    for k in ("total", "date"):
        field = clean(row["entities"][k])
        result[k] = dict(reference=field in a, hit=field in b)
    return result


def diagnostic(row, text):
    """Post-run checks only. Do not replace the frozen token or distance scores."""
    ref, hyp = clean(" ".join(row["words"])), clean(text)
    facts = {}
    for key in ("date", "total"):
        field = clean(row["entities"][key])
        facts[key] = dict(multiword=len(field.split()) > 1,
                          phrase_in_ref=f" {field} " in f" {ref} ",
                          phrase_in_output=f" {field} " in f" {hyp} ",
                          substring_in_output=field in hyp)
    unique = [clean(label) for label in row["words"] if clean(label)]
    locations = [hyp.index(label) for label in unique
                 if ref.count(label) == 1 and hyp.count(label) == 1]
    facts["unique_labels"] = len(locations)
    facts["order_reversal"] = any(a > b for a, b in zip(locations, locations[1:]))
    return facts


def in_box(output, rect, canvas):
    if output["status"] != "ok":
        return ""
    x1, y1, x2, y2 = rect
    frame = output["frame"]
    assert frame["units"] == "rendered_pixels" and frame["origin"] == "top_left"
    found = []
    for span in output["spans"]:
        points = span["polygon"]
        assert len(points) == 4
        x = sum(p[0] for p in points) * canvas[0] / (4 * frame["width"])
        y = sum(p[1] for p in points) * canvas[1] / (4 * frame["height"])
        if x1 <= x < x2 and y1 <= y < y2:
            found.append(output["text"][span["start"]:span["end"]])
    return clean(" ".join(found))


def form_fields(form, name, output):
    expected = form["values"][name]
    result = {}
    for (field, box), ref in zip(form["fields"], expected, strict=True):
        actual = in_box(output, box, form["canvas"])
        result[field] = "exact" if actual == clean(ref) else "different" if actual else "empty"
    return result


def output_for(case, report):
    assert report["sha256"] == case["pdf"]
    if "rejected" in report:
        return dict(status="failed", error="rejected")
    page, = report["pages"]
    assert page["page"] == case["page"] and set(page["outputs"]) == {"rapidocr"}
    out = page["outputs"]["rapidocr"]
    evidence(out)
    if out["status"] != "failed":
        assert out["frame"]["dpi"] == DPI
    return out


def measure(first, second):
    files = sources()
    cases = read(HERE / "cases.json")
    form = read(HERE / "forms.json")
    expected = {r["id"] for r in cases}
    for folder in (first, second):
        assert {p.stem for p in folder.glob("*.json")} == expected | {"weights"}
    weights = read(first / "weights.json")
    assert weights == read(second / "weights.json") and len(weights) == 3
    refs = {r["key"]: r for r in receipts()}
    assert set(refs) == {c["id"] for c in cases if c["group"] == "scan"}
    rows, versions = [], None
    for c in cases:
        key = c["id"]
        raw = (DATA / "cases" / (key + ".pdf")).read_bytes()
        assert digest(raw) == c["pdf"]
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            bounds = (doc[c["page"] - 1].rect * pymupdf.Matrix(DPI / 72, DPI / 72)).irect
            pixels = bounds.width * bounds.height
        one, two = [read(folder / (key + ".json")) for folder in (first, second)]
        out, replay = output_for(c, one), output_for(c, two)
        for report in (one, two):
            if "rejected" not in report:
                versions = versions or report["versions"]
                assert versions == report["versions"]
        row = dict(id=key, group=c["group"], status=out["status"], pixels=pixels,
                   repeat_identical=one == two, repeat_status=replay["status"])
        if out["status"] == "failed":
            row["error"] = out["error"]
        if c["group"] == "scan":
            label = refs[key]
            assert digest(label["image"]["bytes"]) == c["source"]
            row.update(scan(label, out.get("text", "")))
            row["diagnostic"] = diagnostic(label, out.get("text", ""))
        else:
            name = key.removesuffix("-75") + ".pdf"
            assert c["source"] == files[name]["sha256"]
            row["fields"] = form_fields(form, name, out)
        rows.append(row)
    return dict(weights=weights, versions=versions, pages=rows)


def rates(rows):
    for level in ("chars", "words"):
        stats = Counter()
        for row in rows:
            stats.update(row[level])
        n = stats["reference"]
        errors = sum(stats[k] for k in ("insert", "delete", "replace"))
        print(level, dict(stats), f"{errors}/{n} = {errors/n:.2%}" if n else "undefined")
    print("missing/extra", sum(r["missing"] for r in rows), sum(r["extra"] for r in rows))
    for name in ("date", "total"):
        print(name, "hits", sum(r[name]["hit"] for r in rows), "absent from labels",
              sum(not r[name]["reference"] for r in rows), "/", len(rows))


def summarize(result):
    cases = read(HERE / "cases.json")
    data = result["pages"]
    assert len(cases) == len({c["id"] for c in cases}) == 30
    assert [(r["id"], r["group"]) for r in data] == [(c["id"], c["group"]) for c in cases]
    assert Counter(r["group"] for r in data) == {"scan": 24, "original": 3, "low": 3}
    fields = {f[0] for f in read(HERE / "forms.json")["fields"]}
    for r in data:
        assert r["status"] in ("ok", "blank", "failed")
        assert ("error" in r) == (r["status"] == "failed")
        if r["group"] == "scan":
            for k in ("chars", "words"):
                s = r[k]
                assert all(type(v) is int and v >= 0 for v in s.values())
                assert s["reference"] - s["delete"] + s["insert"] == s["predicted"]
                assert s["replace"] + s["delete"] <= s["reference"]
                assert r["status"] == "ok" or s["predicted"] == 0
            assert r["words"]["reference"] - r["missing"] + r["extra"] == r["words"]["predicted"]
        else:
            assert set(r["fields"]) == fields
            assert set(r["fields"].values()) <= {"exact", "different", "empty"}
            assert r["status"] == "ok" or set(r["fields"].values()) == {"empty"}
    print("repeat identical", sum(r["repeat_identical"] for r in data), "/", len(data))
    print("over pixel limit", [r["id"] for r in data if r["pixels"] > MAX_PIXELS])
    scans = [r for r in data if r["group"] == "scan"]
    print("all scans", Counter(r["status"] for r in scans))
    rates(scans)
    good = [r for r in scans if r["status"] == "ok"]
    print("nonblank scans", len(good))
    rates(good)
    print("post-run checks on nonblank scans")
    print("order reversals", sum(r["diagnostic"]["order_reversal"] for r in good))
    for k in ("date", "total"):
        print(k, {field: sum(row["diagnostic"][k][field] for row in good)
                  for field in ("multiword", "phrase_in_ref", "phrase_in_output", "substring_in_output")})
    for group in ("original", "low"):
        pages = [r for r in data if r["group"] == group]
        print(group, Counter(r["status"] for r in pages),
              Counter(value for r in pages for value in r["fields"].values()))
        for r in pages:
            print(r["id"], {k: v for k, v in r["fields"].items() if v != "exact"})


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions to audit results")
    parser = argparse.ArgumentParser()
    parser.add_argument("--measure", action="store_true")
    args = parser.parse_args()
    archive = HERE / "measurements.json"
    result = measure(DATA / "first", DATA / "second") if args.measure else read(archive)
    summarize(result)
    if args.measure:
        if archive.exists():
            assert result == read(archive), "Measurements differ from the archived run"
        else:
            with archive.open("x", encoding="utf8") as stream:
                print(json.dumps(result, indent=2), file=stream)
