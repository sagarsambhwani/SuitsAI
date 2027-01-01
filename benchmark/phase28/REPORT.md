# Phase 28 | A runnable two-PDF prototype

The local entry point takes a regulation PDF, policy PDF and new output directory. It writes a standalone HTML report and machine-readable JSON with source fingerprints, offsets, rejected proposals, model rationales, draft changes and actions without retained findings.

    python -m benchmark.phase28 regulation.pdf policy.pdf review-output

Run from the repository root using the Phase 24 environment, existing LFM3 weights and Phase 26 Vulkan runtime. The local command does not upload the files. It requires readable digital PDFs, rejects identical inputs and refuses to overwrite an output directory. The reports contain source text and should be protected accordingly.

## What runs

1. Keep Phase 27D unchanged. Read both PDFs and extract cited actions across all windows including page pairs.
2. Rank policy passages by word overlap for each single-page regulation window. Keep up to three non-overlapping candidates. The query and comparison see the original text independently of extraction, so an extractor miss is distinguishable from a comparison failure.
3. Ask for a verdict, explanation, two quotes and proposed wording per duty. Locate quotes in the original pages. Link them to extracted actions. Hold ambiguous links, incomplete context, invalid citations, changed numeric bounds in a draft and contradictory numeric alignment. A missing policy passage cannot establish a gap.
4. Apply separate export safeguards as described below. No edits, publication or automatic legal clearance. Rule comparisons are page-local. Cross-page extraction alone does not establish that every exception was considered. There is no regulation version resolver, applicability decision or operational evidence in this prototype.

## Frozen evaluation

The [protocol](PROTOCOL.md) and [fixtures](cases.json) precede the model calls. Each main model processed 17 requests. One synthetic pair was also run through Gemini Hydrogen using three identical inputs. The comparison used temperature zero and a 1,024-token completion cap. LFM3 was local with reasoning off, GPT-OSS 120B used Groq with low effort and Gemini used low thinking. No model generated the reference scores.

The five reference pages consist of four fictional duties plus a narrow wording comparison based on an [RBI microfinance summary](https://rbi.org.in/notifications/master-direction-reserve-bank-india-regulatory-framework-microfinance-loans-directions-2022-updated-july-17-2025-12256) and a [published bank excerpt](https://www.kakinadatown.bank.in/customer-corner). Neither the scope nor applicability of that rule to the bank was assessed. The fixture PDFs are generated from short texts. These figures cannot estimate general accuracy on complete publications.

| Frozen outcome | LFM3 | GPT-OSS 120B | Gemini Hydrogen |
|---|---:|---:|---:|
| Reference pages scored | 5 | 5 | 1 |
| Raw proposed findings | 10 | 5 | 1 |
| Proposals rejected by initial checks | 5 | 0 | 0 |
| Pages matching reference after initial checks | 4 | 3 | 1 |
| Correct gap candidates / expected gaps | 2/2 | 0/2 | 1/1 |
| Incorrect gap candidates | 1 | 0 | 0 |

LFM3 proposed a replacement for a customer collecting a receipt when the rule governed a lender returning a contract. Both quotes existed but described different duties. GPT-OSS explained both numeric conflicts while choosing insufficient evidence. The first pair was the only comparable Gemini case. Gemini and LFM3 proposed the intended change. GPT-OSS deferred. No provider ranking is warranted. See [audit](results.json).

## After the trial

The exported [local](local.html), [Groq](groq.html) and [Gemini](gemini.html) examples add conservative review flags after scoring. Different or missing actor names, overlapping contradictory conclusions, a changed draft actor and numeric conflicts labelled insufficient trigger review. These checks can withhold a correct paraphrase. They suppressed the unsupported draft and also held the consent alignment. The original scores above are unchanged. These safeguards still require a new blind evaluation.

On the standalone two-page dispute test the local command returned a matching acknowledgement and a proposed five-year retention clause, plus four uncited proposals held for review. Human review is necessary even for retained drafts. The next evaluation should use full source documents and independently check whether a proposed revision preserves the correct actor, event and qualifications.

## Replay

Use python -m benchmark.phase28.audit in the run worktree to replay the ignored archives. In a fresh worktree python -m benchmark.phase28.trial followed by local, groq or gemini runs only the pinned material. The latter two require provider credentials and network access. Run python -m pytest -q benchmark/phase28 for the tests.
