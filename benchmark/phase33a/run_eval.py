"""Phase 33A — Evaluate A..E discovery pipelines across Gemini Flash Lite, Groq GPT-OSS 120B, and local LFM3.

Reuses frozen Phase 32A JUDGMENTS.json (unchanged) and cached Phase 32B SQLite embeddings.
Zero compliance gap verdicts or amendments. Zero holdout PDFs consumed (41 untouched).
"""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from services.impact import DocumentCatalogue, discover_hierarchical, stage1_policy_discovery
from services.impact.discovery import (
    ModelClient,
    assess_package_relevance,
    build_per_policy_package,
    interpret_obligation,
    load_key,
    trim_evidence_to_token_budget,
)
from services.impact.discovery_viewer import build_discovery_viewer
from services.impact.hierarchical import _estimate_tokens
from services.impact.retrieval import EMBED_MODEL, _build_corpus_cache, _unpack_vec

SRC_DB = Path("F:/NewWorkspace/VoyagerAI-32b/data/phase32b/impact_catalogue.db")
DST_DB = ROOT / "data" / "phase33a" / "impact_catalogue.db"
JUDGMENTS_PATH = ROOT / "benchmark" / "phase32a" / "JUDGMENTS.json"
ENV_FILE = Path("F:/NewWorkspace/VoyagerAI-30b/data/phase30b/.env.hosted")
OUT_JSON = Path(__file__).resolve().parent / "results.json"
VIEWER_HTML = ROOT / "data" / "phase33a" / "viewer" / "index.html"

# Matched representative subset covering all 3 core topics (4 obligations x top-3 Stage-1 policies = 12 pairs).
MATCHED_CLAUSE_IDS = ("pair3_rule:N065", "pair1_rule:N027", "pair1_rule:N036", "pair2_rule:N025")
LFM_CLAUSE_IDS = ("pair3_rule:N065", "pair1_rule:N036")
STAGE1_TOP_M = 3
PER_POLICY_K = 4
FINAL_TOKEN_BUDGET = 2000


def _score_ids(selected_ids: list[str], target_secs: set[str], node_map: dict[str, dict], rel_pols: set[str], budget_tok: int = FINAL_TOKEN_BUDGET):
    kept, used_tok = trim_evidence_to_token_budget(selected_ids, node_map, budget_tok)
    kept_set = set(kept)
    hits = len(kept_set & target_secs)
    prec_den = len(kept_set)
    hit_pols = {nid.split(":", 1)[0] for nid in kept_set if nid in target_secs}
    fp_pols = {nid.split(":", 1)[0] for nid in kept_set if nid.split(":", 1)[0] not in rel_pols}
    return {
        "kept_ids": kept,
        "hits": hits,
        "target_den": len(target_secs),
        "prec_den": prec_den,
        "used_tokens": used_tok,
        "complete": target_secs <= kept_set,
        "hit_pols": hit_pols,
        "fp_pols": fp_pols,
    }


def _run_model(provider: str, cat: DocumentCatalogue, cases: list[dict], corpus_cache, query_vecs: dict, doc_vecs: dict, node_map: dict, clause_ids: tuple[str, ...]):
    api_key = None
    if provider == "gemini":
        api_key = load_key("GEMINI_API_KEY", ENV_FILE)
    elif provider == "groq":
        api_key = load_key("GROQ_API_KEY", ENV_FILE)
    client = ModelClient(provider, api_key=api_key)

    pipe_names = ("A_32b_two_stage_graph", "B_per_policy_det", "C_per_policy_rerank", "D_llm_plan_rerank", "E_llm_plan_followup")
    agg = {
        p: {
            "hits": 0, "target_den": 0, "prec_den": 0, "tokens": 0, "complete": 0,
            "cases": 0, "pol_hit": 0, "pol_den": 0, "fp_pols": 0, "false_drops": 0,
            "recovered_vs_b": 0, "unsupported_ids": 0,
        }
        for p in pipe_names
    }
    viewer_cases = {}
    unlabeled_valid = {}

    for case in cases:
        qid = case["query_node_id"]
        if qid not in clause_ids:
            continue
        reg_key = case["reg_key"]
        rel_pols = set(case["relevant_policies"])
        targets = set(case["target_sections"])
        s1_list = stage1_policy_discovery(
            cat, cat.get_node(qid)["text"], case["policy_keys"],
            corpus_cache=corpus_cache, query_vec=query_vecs[reg_key], doc_vecs=doc_vecs,
        )
        top_pols = [p["doc_key"] for p in s1_list[:STAGE1_TOP_M]]
        if provider == "groq":
            time.sleep(0.35)

        # Pipeline A: Existing Phase 32B two_stage_graph (global K=10 pool)
        res_a = discover_hierarchical(
            cat, qid, case["policy_keys"], method="two_stage_graph", limit=10, stage1_top_m=STAGE1_TOP_M,
            corpus_cache=corpus_cache, query_vecs=query_vecs, doc_vecs=doc_vecs, stage1_policies=s1_list,
        )
        ids_a = [x["node_id"] for x in res_a["candidates"]] + [x["node_id"] for x in res_a["expanded_context"]]
        sc_a = _score_ids(ids_a, targets, node_map, rel_pols)
        _accum(agg["A_32b_two_stage_graph"], sc_a, rel_pols, 0, 0, 0)

        # Pipeline B: Per-policy deterministic packages
        pkgs_b = [
            build_per_policy_package(
                cat, qid, pk, corpus_cache=corpus_cache, query_vec=query_vecs[qid],
                doc_vecs=doc_vecs, per_policy_k=PER_POLICY_K, max_context_per_hit=2,
            )
            for pk in top_pols
        ]
        ids_b = []
        for pkg in pkgs_b:
            ids_b.extend([x["node_id"] for x in pkg["direct_evidence"]])
            ids_b.extend([x["node_id"] for x in pkg["expanded_context"]])
        ids_b = list(dict.fromkeys(ids_b))
        sc_b = _score_ids(ids_b, targets, node_map, rel_pols)
        _accum(agg["B_per_policy_det"], sc_b, rel_pols, 0, 0, 0)
        b_hit_set = set(ids_b) & targets

        # Interpret obligation once for C/D/E (counted in client stats).
        print(f"  [{provider}] interpreting {qid} ...", flush=True)
        interp = interpret_obligation(cat, qid, client)
        if provider == "groq":
            time.sleep(0.35)
        queries_d = interp["all_queries"][:4]

        ids_c, ids_d, ids_e = [], [], []
        drop_c = drop_d = drop_e = 0
        unsup_c = unsup_d = unsup_e = 0
        rec_d = rec_e = 0
        pol_views = []

        for pkg_b in pkgs_b:
            pk = pkg_b["policy_key"]
            # C: Per-policy retrieval + LLM reranking
            ass_c = assess_package_relevance(interp, pkg_b, client)
            if provider == "groq":
                time.sleep(0.35)
            pool_c = set(ass_c["pool_ids"])
            sel_c = ass_c["selected_ids"] + ass_c["potential_ids"]
            ids_c.extend(sel_c)
            drop_c += len((pool_c & targets) - set(sel_c))
            unsup_c += ass_c["unsupported_evidence_selections"]

            # D: LLM query planning + deterministic retrieval + reranking
            pkg_d = build_per_policy_package(
                cat, qid, pk, corpus_cache=corpus_cache, query_vec=query_vecs[qid],
                doc_vecs=doc_vecs, per_policy_k=PER_POLICY_K, max_context_per_hit=2,
                extra_queries=queries_d, extra_query_tag="llm_plan",
            )
            ass_d = assess_package_relevance(interp, pkg_d, client)
            if provider == "groq":
                time.sleep(0.35)
            pool_d = set(ass_d["pool_ids"])
            sel_d = ass_d["selected_ids"] + ass_d["potential_ids"]
            ids_d.extend(sel_d)
            drop_d += len((pool_d & targets) - set(sel_d))
            unsup_d += ass_d["unsupported_evidence_selections"]
            rec_d += len((set(sel_d) & targets) - b_hit_set)

            # E: D + max ONE targeted follow-up search if incomplete
            ass_e = ass_d
            pkg_e = pkg_d
            fq = ass_d.get("followup_query", "")
            needs_followup = bool(fq) and (not any(a["label"] == "directly_relevant" for a in ass_d["assessments"]) or bool(ass_d["missing_evidence"]))
            if needs_followup:
                pkg_e = build_per_policy_package(
                    cat, qid, pk, corpus_cache=corpus_cache, query_vec=query_vecs[qid],
                    doc_vecs=doc_vecs, per_policy_k=PER_POLICY_K + 2, max_context_per_hit=2,
                    extra_queries=queries_d + [fq], extra_query_tag="llm_followup",
                )
                ass_e = assess_package_relevance(interp, pkg_e, client, max_items=14)
                if provider == "groq":
                    time.sleep(0.35)
            pool_e = set(ass_e["pool_ids"])
            sel_e = ass_e["selected_ids"] + ass_e["potential_ids"]
            ids_e.extend(sel_e)
            drop_e += len((pool_e & targets) - set(sel_e))
            unsup_e += ass_e["unsupported_evidence_selections"]
            rec_e += len((set(sel_e) & targets) - b_hit_set)

            # Record unlabeled potentially valid items selected by E
            for a in ass_e["assessments"]:
                if a["label"] in ("directly_relevant", "supporting_context") and a["evidence_id"] not in targets:
                    unlabeled_valid.setdefault(f"{provider}:{qid}", []).append({
                        "evidence_id": a["evidence_id"], "label": a["label"], "explanation": a["explanation"],
                    })

            ret_items = []
            for x in pkg_e["direct_evidence"]:
                ret_items.append({"node_id": x["node_id"], "role": "direct", "pages": x["pages"], "sources": x["sources"], "text": x["text"][:550]})
            for x in pkg_e["expanded_context"]:
                ret_items.append({"node_id": x["node_id"], "role": f"ctx:{x['relation']}", "pages": x["pages"], "sources": ["structural_context"], "text": x["text"][:550]})
            pol_views.append({
                "policy_key": pk,
                "institution": pkg_e["institution"],
                "version": pkg_e["policy_version"],
                "is_relevant_policy": pk in rel_pols,
                "assess_d": ass_d,
                "assess_e": ass_e,
                "retrieved_ids": [x["node_id"] for x in ret_items],
                "retrieved_items": ret_items,
            })

        _accum(agg["C_per_policy_rerank"], _score_ids(list(dict.fromkeys(ids_c)), targets, node_map, rel_pols), rel_pols, drop_c, 0, unsup_c)
        _accum(agg["D_llm_plan_rerank"], _score_ids(list(dict.fromkeys(ids_d)), targets, node_map, rel_pols), rel_pols, drop_d, rec_d, unsup_d)
        _accum(agg["E_llm_plan_followup"], _score_ids(list(dict.fromkeys(ids_e)), targets, node_map, rel_pols), rel_pols, drop_e, rec_e, unsup_e)

        viewer_cases[qid] = {"interpretation": interp, "policies": pol_views}

    stats = client.stats()
    client.close()
    formatted = {}
    for p, v in agg.items():
        formatted[p] = {
            "section_recall_budget_2k": f"{v['hits']}/{v['target_den']}",
            "section_recall_rate": round(v["hits"] / max(1, v["target_den"]), 4),
            "section_precision": f"{v['hits']}/{v['prec_den']}",
            "section_precision_rate": round(v["hits"] / max(1, v["prec_den"]), 4),
            "policy_recall_from_selected": f"{v['pol_hit']}/{v['pol_den']}",
            "policy_recall_rate": round(v["pol_hit"] / max(1, v["pol_den"]), 4),
            "complete_obligation_coverage": f"{v['complete']}/{v['cases']}",
            "false_positive_policies": v["fp_pols"],
            "relevant_discarded_by_llm": v["false_drops"],
            "recovered_vs_b": v["recovered_vs_b"],
            "unsupported_evidence_ids": v["unsupported_ids"],
            "avg_final_tokens": round(v["tokens"] / max(1, v["cases"]), 1),
        }
    return {"provider_stats": stats, "pipelines": formatted, "viewer_cases": viewer_cases, "unlabeled_selected": unlabeled_valid}


def _accum(bucket: dict, sc: dict, rel_pols: set[str], false_drops: int, recovered: int, unsup: int):
    bucket["hits"] += sc["hits"]
    bucket["target_den"] += sc["target_den"]
    bucket["prec_den"] += sc["prec_den"]
    bucket["tokens"] += sc["used_tokens"]
    bucket["complete"] += int(sc["complete"])
    bucket["cases"] += 1
    bucket["pol_hit"] += len(sc["hit_pols"])
    bucket["pol_den"] += len(rel_pols)
    bucket["fp_pols"] += len(sc["fp_pols"])
    bucket["false_drops"] += false_drops
    bucket["recovered_vs_b"] += recovered
    bucket["unsupported_ids"] += unsup


def main():
    t0 = time.perf_counter()
    DST_DB.parent.mkdir(parents=True, exist_ok=True)
    if not DST_DB.exists():
        shutil.copy2(SRC_DB, DST_DB)

    j_raw = JUDGMENTS_PATH.read_bytes()
    j_sha = sha256(j_raw).hexdigest()
    judgments = json.loads(j_raw.decode("utf-8"))

    cat = DocumentCatalogue(DST_DB)
    # Apply tightened unknown-institution rule (no title-only grouping of unknowns!).
    families = cat.refresh_metadata_and_families(doc_type="policy")
    print(f"Policy families after strict rule (unknowns never grouped): {families}", flush=True)

    all_docs = cat.list_documents()
    policy_keys = [d["doc_key"] for d in all_docs if d["doc_type"] == "policy"]
    corpus_cache = _build_corpus_cache(cat, policy_keys)
    _, pol_nodes, node_map, _, _, _ = corpus_cache
    raw_vecs = cat.load_embeddings(EMBED_MODEL, [n["id"] for n in pol_nodes])
    doc_vecs = {nid: _unpack_vec(blob) for nid, blob in raw_vecs.items()}

    q_keys = []
    cases = []
    for reg in judgments["regulations"]:
        q_keys.append(reg["doc_key"])
        for cl in reg["clauses"]:
            q_keys.append(cl["node_id"])
            if cl["node_id"] in MATCHED_CLAUSE_IDS:
                cases.append({
                    "reg_key": reg["doc_key"],
                    "query_node_id": cl["node_id"],
                    "topic": cl["topic"],
                    "query_text": cat.get_node(cl["node_id"])["text"],
                    "relevant_policies": reg["relevant_policies"],
                    "target_sections": cl["relevant_sections"],
                    "policy_keys": policy_keys,
                })
    cached_q = cat.load_embeddings(EMBED_MODEL, [f"__query__:{k}" for k in q_keys])
    query_vecs = {k: _unpack_vec(cached_q[f"__query__:{k}"]) for k in q_keys if f"__query__:{k}" in cached_q}
    print(f"Loaded {len(doc_vecs)} policy vecs, {len(query_vecs)} query vecs, {len(cases)} matched cases", flush=True)

    models_out = {}
    for prov, cids in [("gemini", MATCHED_CLAUSE_IDS), ("groq", MATCHED_CLAUSE_IDS)]:
        print(f"=== Running {prov} on {len(cids)} obligations ===", flush=True)
        models_out[prov] = _run_model(prov, cat, cases, corpus_cache, query_vecs, doc_vecs, node_map, cids)
        print(f"STATS {prov}: {json.dumps(models_out[prov]['provider_stats'])}", flush=True)

    # Local LFM3 subset (check Ollama reachability safely; skip honestly if stopped).
    import httpx
    try:
        httpx.get("http://127.0.0.1:11434/api/tags", timeout=3.0).raise_for_status()
        print(f"=== Running local lfm3 on {len(LFM_CLAUSE_IDS)} obligations ===", flush=True)
        models_out["lfm3"] = _run_model("lfm3", cat, cases, corpus_cache, query_vecs, doc_vecs, node_map, LFM_CLAUSE_IDS)
        print(f"STATS lfm3: {json.dumps(models_out['lfm3']['provider_stats'])}", flush=True)
    except Exception as exc:
        print(f"Local Ollama LFM3 skipped ({type(exc).__name__})", flush=True)
        models_out["lfm3"] = {"skipped": f"Ollama unreachable: {type(exc).__name__}"}

    # Build local HTML inspector
    v_cases = []
    model_names = [m for m in ("gemini", "groq", "lfm3") if "viewer_cases" in models_out.get(m, {})]
    for c in cases:
        qid = c["query_node_id"]
        v_cases.append({
            "query_node_id": qid,
            "topic": c["topic"],
            "query_text": c["query_text"],
            "target_sections": c["target_sections"],
            "by_model": {m: models_out[m]["viewer_cases"].get(qid, {}) for m in model_names},
        })
    viewer_path = build_discovery_viewer({"models": model_names, "cases": v_cases}, out_path=VIEWER_HTML)

    # Strip verbose viewer blobs from committed results.json
    summary_models = {}
    unlabeled_all = {}
    for m, d in models_out.items():
        if "skipped" in d:
            summary_models[m] = d
        else:
            summary_models[m] = {"provider_stats": d["provider_stats"], "pipelines": d["pipelines"]}
            unlabeled_all.update(d["unlabeled_selected"])

    out = {
        "phase": "33a_intelligent_discovery",
        "judgments_sha256": j_sha,
        "label_status": judgments["label_status"],
        "matched_clauses": list(MATCHED_CLAUSE_IDS),
        "lfm3_subset_clauses": list(LFM_CLAUSE_IDS),
        "stage1_top_m": STAGE1_TOP_M,
        "per_policy_k": PER_POLICY_K,
        "final_token_budget": FINAL_TOKEN_BUDGET,
        "policy_families_after_strict_rule": families,
        "new_holdouts_consumed": 0,
        "compliance_verdicts_generated": 0,
        "total_wall_seconds": round(time.perf_counter() - t0, 2),
        "viewer_html": str(viewer_path),
        "models": summary_models,
        "unlabeled_potentially_valid_sample": {k: v[:5] for k, v in unlabeled_all.items()},
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    cat.close()
    print(f"DONE wall={out['total_wall_seconds']}s -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
