"""Run from the branch root with the four official PDFs in downloads/."""
import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import tempfile

import httpx

PAGES = {"rbi-atm": 4, "rbi-liability": 5, "union": 14, "indusind": 14}
# Predeclared checks. A text hit alone does not establish semantic equivalence.
ATM = (r"ATM|cash not dispensed", r"T\s*\+\s*5", r"\b100\b", r"per day")
CREDIT = (r"shadow (reversal|credit)", r"\b10 working days\b")
CASES = [
    ("rbi-atm", "Reversal within T + 5 days with INR 100 per day of delay.", False),
    ("rbi-atm", "Reversal within T + 7 days with INR 100 per day of delay.", True),
    ("rbi-atm", "Reversal within T + 5 days with INR 50 per day of delay.", True),
    ("rbi-liability", "Shadow reversal within 10 working days of notification.", False),
    ("rbi-liability", "Shadow reversal within 15 working days of notification.", True),
    ("rbi-liability", "Shadow reversal is optional.", True),
]


def matches(text, terms):
    return all(re.search(term, " ".join(text.split()), re.I) for term in terms)


async def probe():
    from services.ingestion.worker import IngestionJobManager
    from services.ingestion.parser import DocumentParser
    from services.compliance.verification import IndependentComplianceValidator as Validator
    from services.api.main import app
    from ai.langgraph.nodes import node_identify_policy_gaps
    from ai.langgraph.state import ComplianceState

    results = {}
    documents = {}
    obligations = {}
    manager = IngestionJobManager()
    for name, page in PAGES.items():
        path = Path("downloads", name + ".pdf")
        data = path.read_bytes()
        assert data.startswith(b"%PDF-"), name
        record = results[name] = {"sha256": hashlib.sha256(data).hexdigest()}
        job = manager.create_job("probe", path.name, name, "RBI" if name.startswith("rbi") else name, "IN")
        await manager.execute_ingestion_pipeline(job.job_id, data)
        record["worker"] = [job.status, job.progress_percentage, (job.error_message or "")[:150]]
        try:
            doc = DocumentParser.parse_file_bytes(data, path.name, name, job.regulator, "IN")
        except Exception as exc:
            record["parser"] = type(exc).__name__ + ": " + str(exc)[:100]
            continue
        documents[name] = doc.raw_text
        obligations[name] = [o.model_dump() for o in doc.obligations]
        record.update(obligations=len(doc.obligations), chunks=len(doc.chunks))
        targets = [(page, CREDIT if name == "rbi-liability" else ATM)]
        if name == "union":
            targets.append((22, CREDIT))
        for p, terms in targets:
            source = doc.raw_text.split(f"[Page {p}]")[1].split("[Page ")[0]
            found = [o for o in doc.obligations if matches(o.requirement_text, terms)]
            record[f"p{p}"] = dict(source_terms=matches(source, terms),
                obligation_pages=[o.page_number for o in found],
                on_page=sum(o.page_number == p for o in doc.obligations),
                deadlines=[o.deadlines for o in found])
    results["contradiction_check"] = []
    for name, draft, expected in CASES:
        if name in documents:
            flags = Validator.detect_inversions([{"proposed_text": draft}], documents[name])
            results["contradiction_check"].append(dict(draft=draft, expected=expected, flagged=bool(flags)))
    if documents:
        pairs = results["gap_node"] = {}
        for reg in ("rbi-atm", "rbi-liability"):
            for bank in ("union", "indusind"):
                key = f"{bank}/{reg}"
                if bank not in documents or reg not in documents:
                    pairs[key] = "missing input"
                    continue
                state = ComplianceState(
                    tenant_id=bank, workflow_run_id="probe", regulatory_change_id=reg,
                    regulation_code=reg, jurisdiction="IN", raw_document_text=documents[reg],
                    extracted_obligations=obligations[reg],
                    affected_policies=[{"policy_code": bank, "text": documents[bank]}],
                )
                try:
                    output = await node_identify_policy_gaps(state)
                    pairs[key] = {"gap_count": len(output["identified_gaps"])}
                except Exception as exc:
                    pairs[key] = type(exc).__name__
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://probe"
        ) as client:
            async def post(route, payload):
                try:
                    response = await client.post("/api/v1/" + route, json=payload)
                    if response.status_code == 422:
                        return {"error": "422 " + str([x["loc"] for x in response.json()["detail"]])}
                    response.raise_for_status()
                    return response.json()
                except Exception as exc:
                    return {"error": type(exc).__name__ + ": " + str(exc)[:120]}

            for name, text in sorted(documents.items(), key=lambda x: x[0].startswith("rbi")):
                if name.startswith("rbi"):
                    response = await post("regulations/ingest", dict(code=name, title=name,
                        regulator_name="Reserve Bank of India", jurisdiction="IN", raw_text=text,
                        publication_date="2019-09-20" if name == "rbi-atm" else "2017-07-06",
                        effective_date="2019-10-15" if name == "rbi-atm" else None))
                else:
                    response = await post("policies", dict(policy_code=name, title=name,
                        category="Customer compensation", jurisdiction="IN",
                        clauses=[dict(clause_number="Full document", text=text)]))
                results[name]["api"] = response.get("error", "accepted")
                if name.startswith("rbi") and response.get("id"):
                    outcome = await post("compliance/analyze", dict(regulation_id=response["id"], async_mode=False))
                    results[name]["analysis"] = outcome.get("error", outcome.get("status"))
    print(json.dumps(results, indent=2))
    if len(results.get("gap_node", {})) != 4 or any(
        isinstance(value, str) for value in results.get("gap_node", {}).values()
    ):
        return True
    for name in PAGES:
        for key, check in results[name].items():
            if re.fullmatch(r"p[0-9]+", key) and (
                not check["source_terms"] or int(key[1:]) not in check["obligation_pages"]
            ):
                return True
        if name.startswith("rbi") and results[name].get("analysis") != "COMPLETED":
            return True
    return any(row.get("api") != "accepted" or row["worker"][0] != "COMPLETED"
               for key, row in results.items() if key in PAGES) or any(
        c["expected"] != c["flagged"] for c in results["contradiction_check"])


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(AWS_EC2_METADATA_DISABLED="true", LOCAL_STORAGE_DIR=d,
                          DATABASE_URL="sqlite+aiosqlite:///:memory:")
        raise SystemExit(int(asyncio.run(probe())))
