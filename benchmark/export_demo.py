"""Generate the public demo payload from recorded runs and verified local snapshots."""
import json
from pathlib import Path
import re

from benchmark.lfm_challenge import cases as atm_cases
from benchmark.us_pairs import cases as us_cases
from services.review.documents import ingest
from services.review.scope import units

ROOT = Path(__file__).resolve().parents[1]


def rows(file):
    return [json.loads(s) for s in (ROOT / "benchmark" / file).read_text().splitlines()]


def passage(name, page, offset):
    path = ROOT / "downloads" / (name + ".pdf")
    doc = ingest(path.name, path.read_bytes())
    return next(p.text for p in units(doc.read()[page-1]) if p.start == offset)


def export():
    docs = {}
    findings = []
    urls = dict(re.findall(r"\[([\w-]+)\.pdf\]\((https://[^)]+)\)",
                           (ROOT / "evidence/README.md").read_text(encoding="utf8")))
    urls.update((name[:-4], url) for name, url in re.findall(
        r"\| (\w+\.pdf) \| \[.+?\]\((https://[^)]+)\)",
        (ROOT / "benchmark/US_HOLDOUT.md").read_text(encoding="utf8")))
    for key, role, title, description in [
        ("rbi-atm", "rule", "Failed transactions", "RBI · Turnaround times"),
        ("rbi-liability", "rule", "Customer liability", "RBI · Electronic banking"),
        ("1005", "rule", "Regulation E", "US · Transfer errors"),
        ("1026", "rule", "Regulation Z", "US · Billing errors"),
        ("union", "bank", "Union Bank of India", "Compensation policy"),
        ("indusind", "bank", "IndusInd Bank", "Customer compensation"),
        ("chase", "bank", "Chase", "Deposit account agreement"),
        ("bofa", "bank", "Bank of America", "Billing rights")]:
        docs[key] = dict(role=role, title=title, description=description, url=urls[key])

    def add(key, source, bank, pages, rule, policy, status, run, title, note, action,
            synthetic=False, values=None, unit="days"):
        findings.append(dict(id=key, source=source, bank=bank, pages=pages, run=run,
            rule=" ".join(rule.split()), policy=" ".join(policy.split()), status=status,
            title=title, summary=note, action=action, synthetic=synthetic, values=values, unit=unit))

    rule, samples = atm_cases()
    atm = {r["case"]: r for r in rows("lfm-challenge.jsonl")}
    for key, bank, title, note, values in [
        ("union", "union", "ATM reversal window", "The recorded review found matching limits. Scope still needs human verification.", [5, 5]),
        ("indusind", "indusind", "ATM reversal window", "The figures match, but the model could not establish equivalent obligations.", [5, 5]),
        ("late", "union", "Delayed ATM reversals", "The test clause moves the reversal deadline and compensation trigger two days later.", [5, 7]),
        ("half", "indusind", "Reduced compensation", "The test clause halves the daily payment to the account holder.", [100, 50]),
        ("exception", "union", "Written claim required", "The test adds a claim deadline. The workflow deferred this condition for review.", None),
        ("exclusion", "indusind", "Micro-ATM exclusion", "The test removes a class of terminals. The workflow blocked the comparison.", None)]:
        add(key, "rbi-atm", bank, [4, 14], rule, samples[key], atm[key]["workflow"]["status"],
            "lfm-challenge.jsonl", title, note, {
                "late": "Restore the five-day limit in the test draft and check both timing references.",
                "half": "Restore the daily amount in the test draft and verify the recipient.",
                "exception": "Check whether a written claim can be required before compensation.",
                "exclusion": "Verify the covered terminals before accepting the exclusion."
            }.get(key, "Confirm the event, time basis and compensation terms against the full documents."),
            key != bank, values, "₹/day" if key == "half" else "days")

    for r in rows("scoped-pairs.jsonl"):
        if r["source"] != "rbi-liability":
            continue
        page = next(iter(r["retrieved"]), None)
        policy = passage(r["bank"], page, r["policy_start"]) if page else ""
        add("credit-" + r["bank"], r["source"], r["bank"], [r["page"], page],
            passage(r["source"], r["page"], r["start"]), policy, r["status"],
            "scoped-pairs.jsonl", "Provisional credit", r["reasons"][0],
            "Read the linked conditions and confirm which transactions qualify." if page else
            "Search the full policy for alternate terminology. Retrieval failure cannot prove a missing obligation.")

    recorded = {r["case"]: r for r in rows("us-results.jsonl") if r["version"] == "prior"}
    us = {n: (a, b) for n, a, b, _ in us_cases()}
    for name, title, note in [
        ("ordinary", "Error investigation", "The selected excerpts share the ordinary ten-business-day limit."),
        ("extension", "New account extension", "The applicable extension depends on the first deposit date and linked conditions."),
        ("notice", "Written acknowledgment", "The form of acknowledgment and the linked exception need review."),
        ("cycles", "Billing dispute resolution", "The excerpt gives a day limit without establishing the billing-cycle limit.")]:
        transfer = name in ("ordinary", "extension")
        add(name, "1005" if transfer else "1026", "chase" if transfer else "bofa",
            [1 if name == "ordinary" else 2, 14 if transfer else 1], *us[name],
            recorded[name]["workflow"], "us-results.jsonl", title, note,
            "Check the full provision, cross-references and effective dates before drawing a conclusion.")
    return dict(version=1, documents=docs, findings=findings)


if __name__ == "__main__":
    target = ROOT / "demo/analysis.json"
    target.write_text(json.dumps(export(), indent=2, ensure_ascii=False) + "\n", encoding="utf8")
