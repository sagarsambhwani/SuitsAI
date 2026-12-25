# Strict run against public banking documents

Base commit e2d48e7. This is a failure study. Do not deploy this branch.

**No end-to-end assessment completed.** The four direct gap-analysis attempts stopped before inference. No result here measures Bedrock accuracy or establishes whether either bank complies with any current regulation.

## Inputs

Download these files into the ignored downloads/ directory at the repository root. Check SHA-256 against the JSON reports before comparing runs. These are historical document snapshots.

- [rbi-atm.pdf](https://www.rbi.org.in/commonman/Upload/English/Notification/PDFs/NT6720092019.pdf)
- [rbi-liability.pdf](https://www.rbi.org.in/commonman/Upload/English/Notification/PDFs/NOTI1506072017.PDF)
- [union.pdf](https://www.unionbankofindia.bank.in/pdf/compensation-policy-2026-27.pdf)
- [indusind.pdf](https://www.indusind.bank.in/content/dam/regulatoryDisclosure/customer-policy/Customer-Compensation-Policy.pdf)

The [Axis URL](https://www.axisbank.com/docs/default-source/noticeboard/importantnotice/compensation-policy-.pdf) returned an HTML sitemap with HTTP 200. Excluded before parsing.

## Experiment

Run from a clean worktree using Python 3.10.2 and the project virtual environment. Use disposable storage and no production credentials. A configured deployment can write to Neo4j or S3 and invoke paid Bedrock services. The probe uses a temporary local lake and an in-memory SQLite database. It does not emulate external services.

1. Run `python -m pytest -q --tb=short --disable-warnings` with an empty SQLite database. Test files are unchanged. Main passed 32/32 in the same environment with default fallbacks. The strict run passed 25/32. See [suite summary](suite.txt).
2. Run `python strict_probe.py` with the existing environment. [First run](original-environment.json) shows all four jobs failed at 35% because pypdf is absent from requirements and the project environment.
3. Run the same command with only pypdf 6.14.2 added to the import path. [Diagnostic run](with-pypdf.json) shows all four jobs failed at 65% during embedding with missing AWS credentials. The percentages are worker stage labels. Both runs returned nonzero. No parser patches, output substitutions or retries with tuned prompts.
4. The probe also exercises individual components independently on whole documents. It submits each bank policy as one full-text clause. Both policy API calls and the 2019 regulation call stopped at Neo4j on localhost port 7687. The 2017 document lacked an independently established effective date in this test, so the stricter API rejected it with HTTP 422. The 2019 circular states its publication and commencement dates. No artificial dates were supplied.
5. The direct gap node received each bank's full text paired with each circular's parser-produced obligations. All four calls raised NoCredentialsError. This isolates the model dependency from the graph and API. The ordinary graph path only supplies policy metadata and clause identifiers to this node. It does not supply the actual clause text.

## Findings independent of infrastructure

For ATM failures the predeclared text check requires ATM or cash not dispensed, T+5, 100 and per day in a single obligation. For unauthorised transactions it requires shadow credit or reversal and 10 working days. Case and whitespace are normalized only for scoring. A match cannot establish legal equivalence. A miss can also reflect fragmented extraction.

| Source | What the independent component run found |
| --- | --- |
| RBI 2019 p. 4 | All ATM terms present in raw text. None of six obligations combined them. No obligations tagged p. 4. |
| RBI 2017 p. 5 | The ten-working-day obligation was attributed to p. 9. |
| Union Bank pp. 14 and 22 | No single ATM match. Shadow credit matches tagged pp. 23 and 24. Similar wording recurs on p. 24. |
| IndusInd p. 14 | ATM terms in raw text. No single matching obligation and none tagged p. 14. |

The parser records the current page when it closes a section. Sections spanning pages can be assigned to a later page.

Gate 8 was called directly against the full RBI text with six synthetic drafts. The two matching controls were unflagged. It flagged the optional wording but missed T+7 instead of T+5, INR 50 instead of 100 per day, and 15 instead of 10 working days. These are controlled mutations, not statements about bank policies. No overall gate verdict is inferred.

## Limits of the branch

Provider factories reject mock providers. The existing suite still explicitly constructs test doubles for some embedding and reranking tests. Primary parsing, risk and contradiction heuristics were retained so their behavior could be measured. Local SQLite and local file storage are explicit backends. Authentication and UI demo data were outside this experiment.

Strict checks remove fabricated outputs, substitute providers, graph emulation, permissive document decoding, assumed dates and automatic evidence passes. Two existing tests now receive 422 because they omit dates. Three fail at Neo4j and two at AWS. These are not seven independent reasoning errors. The API currently does not populate the independent verification context required by strict mode. Even with infrastructure available, that path would stop rather than accept invented evidence. No production integration or remediation was attempted.
