import json

from benchmark.export_demo import rows, ROOT


def test_public_archive_matches_recorded_workflow():
    archive = json.loads((ROOT / "demo/analysis.json").read_text(encoding="utf8"))
    assert archive["version"] == 1
    expected = {}
    for row in rows("lfm-challenge.jsonl"):
        if row["case"] not in ("mixed", "pos"):
            expected[row["case"]] = row["workflow"]["status"]
    for row in rows("scoped-pairs.jsonl"):
        if row["source"] == "rbi-liability":
            expected["credit-" + row["bank"]] = row["status"]
    for row in rows("us-results.jsonl"):
        if row["version"] == "prior" and row["case"] in ("ordinary", "notice", "extension", "cycles"):
            expected[row["case"]] = row["workflow"]
    items = archive["findings"]
    assert len(items) == len(expected)
    assert {r["id"]: r["status"] for r in items} == expected
    for item in items:
        assert item["synthetic"] == (item["id"] in ("late", "half", "exception", "exclusion"))
        assert archive["documents"][item["source"]]["role"] == "rule"
        assert archive["documents"][item["bank"]]["role"] == "bank"
        assert bool(item["policy"]) == bool(item["pages"][1])
        assert item["policy"] or item["status"] == "insufficient"
