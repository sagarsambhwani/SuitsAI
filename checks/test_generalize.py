import json
import shutil

import pytest

from benchmark import generalize as g


@pytest.fixture
def suite(tmp_path):
    folder = tmp_path / "data"
    shutil.copytree(g.ROOT / "practice", folder)
    path = folder / "suite.json"
    data = json.loads(path.read_text())
    data.update(mode="blind", reviewer="second")
    for case in data["cases"]:
        case["origin"] = "original"
    path.write_text(json.dumps(data))
    return path


@pytest.mark.parametrize("edit", ["reviewer", "industry", "duplicate", "quote", "synthetic"])
def test_invalid_blind(suite, edit):
    data = json.loads(suite.read_text())
    rows = data["cases"]
    if edit == "reviewer":
        data["reviewer"] = data["author"]
    if edit == "industry":
        for r in rows:
            r["industry"] = "one"
    if edit == "duplicate":
        rows.append(rows[0])
    if edit == "quote":
        rows[0]["rule"]["text"] = "Invented rule"
    if edit == "synthetic":
        rows[0]["origin"] = "synthetic"
    suite.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        g.freeze(suite)


def test_exposure_and_changes(suite, tmp_path):
    _, lock = g.freeze(suite)
    registry = tmp_path / "history"
    registry.mkdir()
    g.reserve(lock, registry)
    for sources in ({"renamed": next(iter(lock["sources"].values()))},
                    {"fiction-0-rule": "new-version"}):
        with pytest.raises(ValueError):
            g.reserve(dict(id="next", sources=sources), registry)
    suite.write_text(suite.read_text().replace("Shorter", "Earlier"))
    assert g.freeze(suite)[1]["id"] != lock["id"]
    old = g.freeze(suite)[1]["id"]
    doc = suite.parent / "fiction-0-policy.txt"
    doc.write_text(doc.read_text() + " extra")
    assert g.freeze(suite)[1]["id"] != old


async def test_paired_run(suite, tmp_path, monkeypatch):
    _, lock = g.freeze(suite)
    (tmp_path / "exposure").mkdir()
    monkeypatch.setattr(g, "ROOT", tmp_path)
    monkeypatch.setattr(g, "freeze", lambda p, fn=g.freeze: (g.Suite.model_validate_json(p.read_bytes()), lock))

    async def catalog(*args):
        return g.httpx.Response(200, json={"models": [{"name": "lfm3:1.7b", "digest": "b36a103fe2f8fbe9df2ceec88b9cfdf842dc04aaabe2b4677d1acf8e16570b5d"}]})

    async def chat(self, endpoint, **payload):
        assert set(json.loads(payload["messages"][1]["content"])) == {"rule", "policy"}
        response = dict(reason="A sample reason.", relation="consistent")
        if "applicability" in payload["format"]["properties"]:
            response.update(applicability="mixed", rule_terms="a", policy_terms="b")
        return dict(done=True, done_reason="stop", message=dict(content=json.dumps(response)))

    monkeypatch.setattr(g.httpx.AsyncClient, "get", catalog)
    monkeypatch.setattr(g.LocalModels, "call", chat)
    out = tmp_path / "out"
    await g.run(suite, lock["id"], out)
    scores = json.loads((out / "report.json").read_text())["scores"]
    assert scores["trial"]["all"]["accepted"]["outcomes"] == {"error": 4}
    assert scores["trial"]["all"]["raw"]["false_clear"] == 2
    assert scores["prior"]["industry/insurance"]["raw"]["n"] == 1
    cases = g.Suite.model_validate_json(suite.read_bytes())
    rows = [json.loads(line) for line in (out / "rows.jsonl").read_text().splitlines()]
    for invalid in (rows[:-1], rows + rows[:1]):
        with pytest.raises(ValueError):
            g.score(cases, invalid)
    with pytest.raises(ValueError):
        await g.run(suite, lock["id"], tmp_path / "rerun")
