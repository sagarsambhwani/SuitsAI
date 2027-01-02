"""Phase 33B — Evaluate Condition A (retrieved 33A D) vs Condition B (oracle diagnostic).

Gemini Flash Lite runs all 20 frozen pairs (all 9 Phase 32A obligations).
Groq openai/gpt-oss-120b runs the 8-pair matched subset (throttled for free tier).
Zero independent LLM evaluator yet (Phase 34). Zero holdouts consumed (41 untouched).
"""
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from services.impact import DocumentCatalogue
from services.impact.discovery import (
    ModelClient,
    assess_package_relevance,
    build_per_policy_package,
    interpret_obligation,
    load_key,
)
from services.impact.retrieval import EMBED_MODEL, _build_corpus_cache, _unpack_vec
from services.reasoning import assess_compliance, build_reasoning_viewer

DB_PATH = Path("F:/NewWorkspace/VoyagerAI-33a/data/phase33a/impact_catalogue.db")
ENV_FILE = Path("F:/NewWorkspace/VoyagerAI-30b/data/phase30b/.env.hosted")
EXPECTED_PATH = Path(__file__).resolve().parent / "EXPECTED_VERDICTS.json"
OUT_JSON = Path(__file__).resolve().parent / "results.json"
VIEWER_HTML = ROOT / "data" / "phase33b" / "viewer" / "index.html"


def _score_condition(records: list[dict]) -> dict:
    tot = len(records)
    correct = 0
    missed_gaps = 0
    unsupported_gaps = 0
    false_align = 0
    approp_abst = 0
    incorr_abst = 0
    gap_den = 0
    insuff_den = 0
    amend_count = 0
    amend_clean = 0
    total_flags = 0
    crit_flags = 0
    role_swaps = 0
    invalid_ids = 0
    details = []

    for r in records:
        exp = r["expected_verdict"]
        got = r["result"]["pair_verdict"]
        if exp == "gap":
            gap_den += 1
        elif exp == "insufficient":
            insuff_den += 1
        if got == exp:
            correct += 1
        if exp == "gap" and got != "gap":
            missed_gaps += 1
            if got == "insufficient":
                incorr_abst += 1
        if exp != "gap" and got == "gap":
            unsupported_gaps += 1
        if got == "aligned" and exp != "aligned":
            false_align += 1
        if exp == "insufficient" and got == "insufficient":
            approp_abst += 1

        for f in r["result"]["findings"]:
            fls = f.get("verification_flags") or []
            total_flags += len(fls)
            crit_flags += sum(1 for fl in fls if fl["severity"] == "critical")
            role_swaps += sum(1 for fl in fls if fl["code"] == "role_swap")
            invalid_ids += sum(1 for fl in fls if fl["code"] in ("invalid_reg_id", "invalid_policy_id"))
            if f.get("proposed_amendment"):
                amend_count += 1
                if not any(fl["severity"] == "critical" for fl in fls):
                    amend_clean += 1
        details.append({
            "pair_id": r["pair_id"], "query_node_id": r["query_node_id"], "policy_key": r["policy_key"],
            "expected": exp, "got": got, "correct": got == exp,
            "flags": [fl["code"] for f in r["result"]["findings"] for fl in (f.get("verification_flags") or [])],
            "n_findings": len(r["result"]["findings"]),
            "amendments": sum(1 for f in r["result"]["findings"] if f.get("proposed_amendment")),
        })

    return {
        "correct_verdicts": f"{correct}/{tot}",
        "correct_verdict_rate": round(correct / max(1, tot), 4),
        "missed_gaps": f"{missed_gaps}/{gap_den}",
        "unsupported_gaps": f"{unsupported_gaps}/{tot - gap_den}",
        "false_alignment": f"{false_align}/{tot}",
        "appropriate_abstentions": f"{approp_abst}/{insuff_den}",
        "incorrect_abstentions": f"{incorr_abst}/{gap_den}",
        "amendments_generated": amend_count,
        "amendments_without_critical_flags": f"{amend_clean}/{amend_count}" if amend_count else "0/0",
        "total_verification_flags": total_flags,
        "critical_verification_flags": crit_flags,
        "role_swaps": role_swaps,
        "invalid_ids": invalid_ids,
        "per_pair": details,
    }


def _run_provider(provider: str, cat: DocumentCatalogue, pairs: list[dict], corpus_cache, query_vecs: dict, doc_vecs: dict):
    key = load_key("GEMINI_API_KEY" if provider == "gemini" else "GROQ_API_KEY", ENV_FILE)
    client = ModelClient(provider, api_key=key)
    throttle = 1.5 if provider == "groq" else 0.15

    # Cache obligation interpretations per query_node_id within this provider run.
    interps = {}
    cond_a_recs = []
    cond_b_recs = []
    viewer_map = {}

    for p in pairs:
        pid = p["pair_id"]
        qid = p["query_node_id"]
        pk = p["policy_key"]
        print(f"  [{provider}] {pid}: {qid} vs {pk} (exp={p['expected_verdict']})", flush=True)

        # --- Condition A: Actual evidence retrieved by Phase 33A D_llm_plan_rerank ---
        if qid not in interps:
            interps[qid] = interpret_obligation(cat, qid, client)
            time.sleep(throttle)
        interp = interps[qid]
        pkg_d = build_per_policy_package(
            cat, qid, pk, corpus_cache=corpus_cache, query_vec=query_vecs[qid],
            doc_vecs=doc_vecs, per_policy_k=4, max_context_per_hit=2,
            extra_queries=interp["all_queries"][:4], extra_query_tag="llm_plan",
        )
        ass_d = assess_package_relevance(interp, pkg_d, client)
        time.sleep(throttle)
        ret_ids = ass_d["selected_ids"] + ass_d["potential_ids"]
        res_a = assess_compliance(cat, qid, pk, ret_ids, client, missing_notes=ass_d["missing_evidence"])
        time.sleep(throttle)
        cond_a_recs.append({**p, "result": res_a})

        # --- Condition B: Oracle diagnostic reference evidence from frozen judgments ---
        res_b = assess_compliance(cat, qid, pk, p["oracle_nodes"], client, missing_notes=["Diagnostic Condition B: reference evidence supplied."])
        time.sleep(throttle)
        cond_b_recs.append({**p, "result": res_b})

        viewer_map[pid] = {"A_retrieved_33a": res_a, "B_oracle_diagnostic": res_b}

    stats = client.stats()
    client.close()
    return {
        "provider_stats": stats,
        "A_retrieved_33a": _score_condition(cond_a_recs),
        "B_oracle_diagnostic": _score_condition(cond_b_recs),
        "viewer_map": viewer_map,
    }


def main():
    t0 = time.perf_counter()
    raw_exp = EXPECTED_PATH.read_bytes()
    exp_sha = sha256(raw_exp).hexdigest()
    expected = json.loads(raw_exp.decode("utf-8"))
    all_pairs = expected["pairs"]
    groq_pairs = [p for p in all_pairs if p.get("groq_subset")]

    cat = DocumentCatalogue(DB_PATH)
    policy_keys = [d["doc_key"] for d in cat.list_documents(doc_type="policy")]
    corpus_cache = _build_corpus_cache(cat, policy_keys)
    _, pol_nodes, _, _, _, _ = corpus_cache
    raw_vecs = cat.load_embeddings(EMBED_MODEL, [n["id"] for n in pol_nodes])
    doc_vecs = {nid: _unpack_vec(blob) for nid, blob in raw_vecs.items()}
    qids = sorted({p["query_node_id"] for p in all_pairs})
    raw_q = cat.load_embeddings(EMBED_MODEL, [f"__query__:{q}" for q in qids])
    query_vecs = {q: _unpack_vec(raw_q[f"__query__:{q}"]) for q in qids if f"__query__:{q}" in raw_q}

    print(f"Loaded {len(all_pairs)} pairs ({len(groq_pairs)} Groq subset), {len(doc_vecs)} policy vecs, {len(query_vecs)} query vecs", flush=True)

    print("=== Running Gemini Flash Lite (20 pairs x 2 conditions) ===", flush=True)
    gem = _run_provider("gemini", cat, all_pairs, corpus_cache, query_vecs, doc_vecs)
    print("GEMINI STATS:", json.dumps(gem["provider_stats"]), flush=True)
    print("GEMINI A:", gem["A_retrieved_33a"]["correct_verdicts"], "B:", gem["B_oracle_diagnostic"]["correct_verdicts"], flush=True)

    print("=== Running Groq GPT-OSS 120B (8-pair matched subset x 2 conditions) ===", flush=True)
    grq = _run_provider("groq", cat, groq_pairs, corpus_cache, query_vecs, doc_vecs)
    print("GROQ STATS:", json.dumps(grq["provider_stats"]), flush=True)
    print("GROQ A:", grq["A_retrieved_33a"]["correct_verdicts"], "B:", grq["B_oracle_diagnostic"]["correct_verdicts"], flush=True)

    # Build viewer payload
    v_pairs = []
    for p in all_pairs:
        qn = cat.get_node(p["query_node_id"])
        v_pairs.append({
            "pair_id": p["pair_id"],
            "query_node_id": p["query_node_id"],
            "policy_key": p["policy_key"],
            "expected_verdict": p["expected_verdict"],
            "basis": p["basis"],
            "reg_text": qn["text"],
            "results": {
                "gemini": gem["viewer_map"].get(p["pair_id"], {}),
                "groq": grq["viewer_map"].get(p["pair_id"], {}),
            },
        })
    viewer_path = build_reasoning_viewer({"models": ["gemini", "groq"], "pairs": v_pairs}, out_path=VIEWER_HTML)

    # Also compute matched 8-pair Gemini slice for apples-to-apples Groq comparison!
    groq_ids = {p["pair_id"] for p in groq_pairs}
    def slice_score(sc):
        sub = [d for d in sc["per_pair"] if d["pair_id"] in groq_ids]
        c = sum(1 for d in sub if d["correct"])
        return f"{c}/{len(sub)}"

    out = {
        "phase": "33b_compliance_reasoning",
        "expected_verdicts_sha256": exp_sha,
        "label_status": expected["label_status"],
        "independent_llm_evaluator_used": False,
        "second_pass_used": False,
        "new_holdouts_consumed": 0,
        "total_wall_seconds": round(time.perf_counter() - t0, 2),
        "viewer_html": str(viewer_path),
        "gemini_full_20": {k: v for k, v in gem.items() if k != "viewer_map"},
        "gemini_matched_8_subset": {
            "A_retrieved_33a": slice_score(gem["A_retrieved_33a"]),
            "B_oracle_diagnostic": slice_score(gem["B_oracle_diagnostic"]),
        },
        "groq_matched_8_subset": {k: v for k, v in grq.items() if k != "viewer_map"},
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    cat.close()
    print(f"DONE wall={out['total_wall_seconds']}s -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
