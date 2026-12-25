"""Freeze a private passage suite, exhaust its sources once and score each arm."""
import argparse
import asyncio
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import time
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from services.review.models import LocalModels, DeliberateModels
from services.review.scope import mismatch
from services.review.workflow import evaluate, Citation

ROOT = Path(__file__).resolve().parent
AXES = ("jurisdiction", "industry", "structure", "obligation", "origin")
LABELS = ("consistent", "conflict", "unknown")
STATUS = dict(zip(("bounds_consistent", "possible_gap", "insufficient"), LABELS))
ARMS = {"prior": LocalModels, "trial": DeliberateModels}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)


class Source(Strict):
    family: str = Field(pattern=r"^[a-z0-9-]+$")
    file: str
    location: str
    text: str = Field(max_length=1400)


class Case(Strict):
    id: str
    jurisdiction: str
    industry: str
    structure: str
    obligation: str
    origin: Literal["original", "mutation", "mismatch", "synthetic"]
    rule: Source
    policy: Source
    expected: Literal["consistent", "conflict", "unknown"]
    basis: str


class Suite(Strict):
    mode: Literal["blind", "practice"]
    author: str
    reviewer: str
    cases: list[Case] = Field(min_length=1)


def digest(data):
    return sha256(data).hexdigest()


def freeze(path):
    suite = Suite.model_validate_json(path.read_bytes())
    ids, pairs, sources = set(), set(), {}
    for case in suite.cases:
        pair = tuple(" ".join(s.text.casefold().split()) for s in (case.rule, case.policy))
        if case.id in ids or pair in pairs:
            raise ValueError("Duplicate case or pair")
        ids.add(case.id)
        pairs.add(pair)
        if case.rule.family == case.policy.family:
            raise ValueError("Separate rule and policy required")
        for src in (case.rule, case.policy):
            doc = (path.parent / src.file).resolve()
            if not doc.is_relative_to(path.parent.resolve()):
                raise ValueError("Source outside suite")
            data = doc.read_bytes()
            fingerprint = digest(data)
            if suite.mode == "blind" and not (src is case.policy and case.origin == "mutation"):
                if doc.suffix.lower() == ".pdf":
                    from pypdf import PdfReader
                    page = int(src.location)
                    if page < 1:
                        raise ValueError("Expected one-based page")
                    body = PdfReader(doc).pages[page-1].extract_text()
                else:
                    body = data.decode("utf8")
                if " ".join(src.text.split()) not in " ".join(body.split()):
                    raise ValueError("Excerpt missing from source")
            if sources.setdefault(src.family, fingerprint) != fingerprint:
                raise ValueError("Use one revision per family in a run")
    if suite.mode == "blind":
        if any(c.origin == "synthetic" for c in suite.cases):
            raise ValueError("Synthetic cases are practice only")
        if suite.author.casefold() == suite.reviewer.casefold():
            raise ValueError("Independent review required")
        if {c.expected for c in suite.cases} != set(LABELS) or any(
            len({getattr(c, axis).casefold() for c in suite.cases}) < 2 for axis in AXES[:-1]
        ) or not any(c.origin == "original" for c in suite.cases):
            raise ValueError("Incomplete blind coverage")
    code = {p.name: digest(p.read_bytes()) for p in [
        Path(__file__), *(ROOT.parent / "services/review").glob("*.py")]}
    lock = dict(suite=digest(path.read_bytes()), sources=sources, code=code)
    lock["id"] = digest(json.dumps(lock, sort_keys=True).encode())
    return suite, lock


def reserve(lock, directory, practice=False):
    # Exclusive lock prevents overlapping local runs. A crash consumes the sources.
    guard = directory / "reserving"
    guard.mkdir()
    try:
        for prior in directory.glob("*.json"):
            used = json.loads(prior.read_text())["sources"]
            if practice and prior.stem.startswith("practice-"):
                continue
            if used.keys() & lock["sources"].keys() or set(used.values()) & set(lock["sources"].values()):
                raise ValueError("Previously exposed document or family")
        name = ("practice-" if practice else "") + lock["id"] + ".json"
        if practice and (directory / name).exists():
            return
        with (directory / name).open("x") as f:
            json.dump(lock, f, indent=2)
    finally:
        guard.rmdir()


def metrics(rows, key):
    def count(label, pred):
        return sum(r["expected"] == label and r[key] == pred for r in rows)
    return dict(n=len(rows), correct=sum(count(x, x) for x in LABELS),
                conflicts=sum(r["expected"] == "conflict" for r in rows),
                detected=count("conflict", "conflict"), false_clear=count("conflict", "consistent"),
                unsupported=count("unknown", "consistent"), false_alarm=count("consistent", "conflict"),
                outcomes=dict(Counter(r[key] for r in rows)),
                confusion={x: {y: count(x, y) for y in (*LABELS, "error")} for x in LABELS})


def score(suite, rows):
    index = {(r["id"], r["arm"]): r for r in rows}
    if len(rows) != len(index) or set(index) != {(c.id, a) for c in suite.cases for a in ARMS}:
        raise ValueError("Incomplete or duplicate results")
    report = {}
    for arm in ARMS:
        groups = {"all": []}
        for c in suite.cases:
            row = dict(index[c.id, arm], expected=c.expected)
            groups["all"].append(row)
            for key, val in [*((k, getattr(c, k)) for k in AXES),
                             ("rule", c.rule.family), ("policy", c.policy.family)]:
                groups.setdefault(key + "/" + val, []).append(row)
        report[arm] = {group: dict(
            median_seconds=median(r["seconds"] for r in sample),
            blocked=sum(r["blocked"] for r in sample),
            **{k: metrics(sample, k) for k in ("raw", "accepted", "workflow")}
        ) for group, sample in groups.items()}
    return report


async def compare(model, rule, policy):
    blocked = bool(mismatch(rule, policy))
    result = dict(raw="error", accepted="error", workflow="error", blocked=blocked)
    start = time.monotonic()
    try:
        opinion = await model.compare(rule, policy)
        result["accepted"] = opinion.relation
    except (ValueError, KeyError, httpx.HTTPError) as exc:
        result["error"] = type(exc).__name__
        opinion = None
    result.update(model.stats)
    if blocked or opinion:
        pair = [Citation("", "", 1, 0, s) for s in (rule, policy)]
        result["workflow"] = STATUS[evaluate(*pair, None if blocked else opinion).status]
    result["seconds"] = round(time.monotonic() - start, 3)
    return result


def instrument(base):
    class Probe(base):
        model = "lfm3:1.7b"
        timeout = 1500

        async def call(self, endpoint, **payload):
            payload["options"].update(num_predict=8192, num_ctx=16384)
            reply = await super().call(endpoint, **payload)
            self.stats.update(stop=reply.get("done_reason"), tokens=reply.get("eval_count"))
            if reply.get("done_reason") == "stop":
                raw = json.loads(reply["message"]["content"])
                if isinstance(raw, dict) and raw.get("relation") in LABELS:
                    self.stats["raw"] = raw["relation"]
            return reply
    model = Probe()
    model.stats = {}
    return model


async def run(path, expected, output):
    suite, lock = freeze(path)
    if lock["id"] != expected:
        raise ValueError("Suite, sources or implementation changed")
    async with httpx.AsyncClient(trust_env=False) as client:
        catalog = (await client.get(LocalModels().url + "tags")).json()["models"]
    model_id = next(m["digest"] for m in catalog if m["name"] == "lfm3:1.7b")
    if model_id != "b36a103fe2f8fbe9df2ceec88b9cfdf842dc04aaabe2b4677d1acf8e16570b5d":
        raise ValueError("Unexpected model revision")
    output.mkdir()
    reserve(lock, ROOT / "exposure", suite.mode == "practice")
    rows = []
    with (output / "rows.jsonl").open("x", encoding="utf8") as f:
        for i, case in enumerate(suite.cases):
            arms = list(ARMS.items())
            for arm, base in (arms[::-1] if i % 2 else arms):
                row = await compare(instrument(base), case.rule.text, case.policy.text)
                row.update(id=case.id, arm=arm, model=model_id, run=expected)
                rows.append(row)
                print(json.dumps(row), file=f, flush=True)
    report = dict(mode=suite.mode, lock=expected, model=model_id, scores=score(suite, rows))
    (output / "report.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", type=Path)
    parser.add_argument("--run", help="Previously frozen digest")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.run:
        if not args.output:
            parser.error("Provide a new --output directory")
        asyncio.run(run(args.suite, args.run, args.output))
    else:
        print(json.dumps(freeze(args.suite)[1], indent=2))
