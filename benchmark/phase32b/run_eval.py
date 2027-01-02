"""Phase 32B — Budget-matched 5-method evaluation against frozen Phase 32A JUDGMENTS.json.

Reuses cached Phase 32A SQLite embeddings (1,747 policy nodes). Zero generative LLM calls.
Zero holdouts consumed (41 untouched). Frozen Phase 32A baseline remains unmodified.
"""
import asyncio
import ctypes
from ctypes import wintypes
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from services.impact import (
    DocumentCatalogue,
    build_evidence_package,
    build_impact_viewer,
    discover_clause_impacts,
    discover_hierarchical,
    discover_policy_impacts,
    stage1_policy_discovery,
)
from services.impact.hierarchical import _estimate_tokens
from services.impact.retrieval import (
    EMBED_MODEL,
    MAX_EMBED_CHARS,
    _build_corpus_cache,
    _query_node_text,
    _unpack_vec,
)
from services.review.models import LocalModels

SRC_DB = Path("F:/NewWorkspace/VoyagerAI-32a/data/phase32a/impact_catalogue.db")
DST_DB = ROOT / "data" / "phase32b" / "impact_catalogue.db"
JUDGMENTS_PATH = ROOT / "benchmark" / "phase32a" / "JUDGMENTS.json"
OUT_JSON = Path(__file__).resolve().parent / "results.json"
EXAMPLE_PKG = ROOT / "data" / "phase32b" / "example_evidence_package.json"
VIEWER_HTML = ROOT / "data" / "phase32b" / "viewer" / "index.html"

ALL_METHODS = (
    "bm25_flat",
    "semantic_flat",
    "two_stage",
    "two_stage_graph",
    "two_stage_global_recovery",
)
MAX_DIRECT_TOKENS = 2000


def process_memory_mb():
    class PMC(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    ok = k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    if not ok:
        return None, None
    return round(pmc.WorkingSetSize / (1024 * 1024), 1), round(pmc.PeakWorkingSetSize / (1024 * 1024), 1)


def main():
    t0 = time.perf_counter()
    DST_DB.parent.mkdir(parents=True, exist_ok=True)
    # Copy 32A SQLite DB once so 32A remains completely untouched and 1,747 node embeddings are reused.
    if not DST_DB.exists():
        shutil.copy2(SRC_DB, DST_DB)

    j_raw = JUDGMENTS_PATH.read_bytes()
    j_sha = sha256(j_raw).hexdigest()
    judgments = json.loads(j_raw.decode("utf-8"))

    cat = DocumentCatalogue(DST_DB)
    # Phase 32B catalogue fixes: strict cover-only institution + policy version family grouping.
    families = cat.refresh_metadata_and_families(doc_type="policy")
    print(f"Policy families grouped: {families}", flush=True)

    all_docs = cat.list_documents()
    policy_keys = [d["doc_key"] for d in all_docs if d["doc_type"] == "policy"]
    corpus_cache = _build_corpus_cache(cat, policy_keys)
    _, pol_nodes, _, _, _, _ = corpus_cache
    raw_vecs = cat.load_embeddings(EMBED_MODEL, [n["id"] for n in pol_nodes])
    doc_vecs = {nid: _unpack_vec(blob) for nid, blob in raw_vecs.items()}
    print(f"Reused cached policy embeddings: {len(doc_vecs)}/{len(pol_nodes)}", flush=True)

    # Embed & cache the 13 queries inside the same SQLite DB (only calls Ollama on first run).
    q_items = []
    q_keys = []
    q_texts = {}
    for reg in judgments["regulations"]:
        rm = cat.get_document(reg["doc_key"])
        rnodes = cat.get_nodes(doc_keys=[reg["doc_key"]])
        rtoc = " ".join((t.get("title") or "") for t in rm.get("toc", []))
        rtext = (f"{rm.get('title', '')} {rtoc} " + " ".join(n["text"] for n in rnodes if n["kind"] in ("heading", "clause")))[:MAX_EMBED_CHARS]
        q_keys.append(reg["doc_key"])
        q_texts[reg["doc_key"]] = rtext
        q_items.append("search_query: " + rtext)
        for cl in reg["clauses"]:
            qn = cat.get_node(cl["node_id"])
            qt = _query_node_text(cat, qn)
            q_keys.append(cl["node_id"])
            q_texts[cl["node_id"]] = qt
            q_items.append("search_query: " + qt)

    cached_q = cat.load_embeddings(EMBED_MODEL, [f"__query__:{k}" for k in q_keys])
    missing_idx = [i for i, k in enumerate(q_keys) if f"__query__:{k}" not in cached_q]
    if missing_idx:
        models = LocalModels()
        vecs = asyncio.run(models.embed([q_items[i] for i in missing_idx]))
        import struct
        to_save = []
        for i, v in zip(missing_idx, vecs, strict=True):
            blob = struct.pack(f"<{len(v)}f", *v)
            cached_q[f"__query__:{q_keys[i]}"] = blob
            to_save.append((f"__query__:{q_keys[i]}", blob))
        cat.save_embeddings(EMBED_MODEL, len(vecs[0]), to_save)
    query_vecs = {k: _unpack_vec(cached_q[f"__query__:{k}"]) for k in q_keys}
    print(f"Query embeddings ready: {len(query_vecs)} (fetched={len(missing_idx)})", flush=True)

    # Prepare viewer payload
    viewer_regs = []
    for reg in judgments["regulations"]:
        viewer_regs.append({
            "doc_key": reg["doc_key"],
            "title": reg["title"],
            "relevant_policies": reg["relevant_policies"],
            "policy_results": {},
            "clauses": [
                {
                    "node_id": cl["node_id"],
                    "topic": cl["topic"],
                    "relevant_sections": cl["relevant_sections"],
                    "text": cat.get_node(cl["node_id"])["text"],
                    "section_results": {},
                }
                for cl in reg["clauses"]
            ],
        })

    scorecard = {}
    unlabeled_for_adj = {}
    example_pkg = None

    for method in ALL_METHODS:
        pol_r3 = pol_r5 = pol_rel_tot = 0
        pol_prim_r3 = pol_prim_tot = 0
        stage1_lost = 0
        sec_r5_num = sec_r10_num = sec_p10_num = sec_p10_den = sec_den = 0
        sec_r10_budget_num = 0
        ctx_recovered_num = 0
        global_recovered_num = 0
        complete_cov_direct = 0
        complete_cov_with_ctx = 0
        multi_pol_direct = 0
        direct_tok_list = []
        total_tok_list = []
        lat_ms = []
        clauses_tot = 0

        for ri, reg in enumerate(judgments["regulations"]):
            rel_pols = set(reg["relevant_policies"])
            prim_pols = set(reg["primary_policies"])
            mt0 = time.perf_counter()
            if method == "bm25_flat":
                pres = discover_policy_impacts(cat, reg["doc_key"], policy_keys, method="bm25", limit=len(policy_keys))
                top_keys = [c["doc_key"] for c in pres["candidates"]]
                s1_list = None
            elif method == "semantic_flat":
                pres = discover_policy_impacts(
                    cat, reg["doc_key"], policy_keys, method="semantic", limit=len(policy_keys),
                    query_vecs=query_vecs, doc_vecs=doc_vecs,
                )
                top_keys = [c["doc_key"] for c in pres["candidates"]]
                s1_list = None
            else:
                s1_list = stage1_policy_discovery(
                    cat, q_texts[reg["doc_key"]], policy_keys,
                    corpus_cache=corpus_cache, query_vec=query_vecs[reg["doc_key"]], doc_vecs=doc_vecs,
                )
                pres = {"candidates": s1_list, "catalogue_size": len(s1_list)}
                top_keys = [p["doc_key"] for p in s1_list]
            lat_ms.append((time.perf_counter() - mt0) * 1000.0)
            viewer_regs[ri]["policy_results"][method] = pres

            pol_r3 += len(rel_pols & set(top_keys[:3]))
            pol_r5 += len(rel_pols & set(top_keys[:5]))
            pol_prim_r3 += len(prim_pols & set(top_keys[:3]))
            pol_rel_tot += len(rel_pols)
            pol_prim_tot += len(prim_pols)
            stage1_set = set(top_keys[:4])

            for ci, cl in enumerate(reg["clauses"]):
                clauses_tot += 1
                target_secs = set(cl["relevant_sections"])
                target_pols = {nid.split(":", 1)[0] for nid in target_secs}
                stage1_lost += sum(1 for nid in target_secs if nid.split(":", 1)[0] not in stage1_set)

                mt1 = time.perf_counter()
                if method == "bm25_flat":
                    raw_s = discover_clause_impacts(
                        cat, cl["node_id"], policy_keys, method="bm25", limit=10,
                        corpus_cache=corpus_cache, query_vecs=query_vecs, doc_vecs=doc_vecs,
                    )
                    cands = raw_s["candidates"]
                    exp = []
                    dtoks = sum(_estimate_tokens(x["text"]) for x in cands)
                    sres = dict(raw_s, expanded_context=[], token_estimate={"direct_tokens": dtoks, "expanded_tokens": 0, "total_tokens": dtoks})
                elif method == "semantic_flat":
                    raw_s = discover_clause_impacts(
                        cat, cl["node_id"], policy_keys, method="semantic", limit=10,
                        corpus_cache=corpus_cache, query_vecs=query_vecs, doc_vecs=doc_vecs,
                    )
                    cands = raw_s["candidates"]
                    exp = []
                    dtoks = sum(_estimate_tokens(x["text"]) for x in cands)
                    sres = dict(raw_s, expanded_context=[], token_estimate={"direct_tokens": dtoks, "expanded_tokens": 0, "total_tokens": dtoks})
                else:
                    sres = discover_hierarchical(
                        cat, cl["node_id"], policy_keys, method=method, limit=10, stage1_top_m=4,
                        corpus_cache=corpus_cache, query_vecs=query_vecs, doc_vecs=doc_vecs,
                        stage1_policies=s1_list,
                    )
                    cands = sres["candidates"]
                    exp = sres["expanded_context"]
                    dtoks = sres["token_estimate"]["direct_tokens"]
                lat_ms.append((time.perf_counter() - mt1) * 1000.0)
                viewer_regs[ri]["clauses"][ci]["section_results"][method] = sres

                if method == "two_stage_global_recovery" and cl["node_id"] == "pair3_rule:N065":
                    example_pkg = build_evidence_package(cat, sres)

                got5 = {c["node_id"] for c in cands[:5]}
                got10 = {c["node_id"] for c in cands[:10]}
                exp_ids = {x["node_id"] for x in exp}

                # Equal token-budget check (MAX_DIRECT_TOKENS=2000)
                b_ids = set()
                used = 0
                for c in cands[:10]:
                    t = _estimate_tokens(c["text"])
                    if b_ids and used + t > MAX_DIRECT_TOKENS:
                        continue
                    b_ids.add(c["node_id"])
                    used += t

                sec_r5_num += len(target_secs & got5)
                sec_r10_num += len(target_secs & got10)
                sec_r10_budget_num += len(target_secs & b_ids)
                sec_p10_num += len(target_secs & got10)
                sec_p10_den += len(got10)
                sec_den += len(target_secs)
                ctx_recovered_num += len((target_secs - got10) & exp_ids)
                global_recovered_num += sum(
                    1 for c in cands[:10]
                    if c["node_id"] in target_secs and c.get("retrieval_stage") == "global_recovery_outside_stage1"
                )
                if target_secs <= got10:
                    complete_cov_direct += 1
                if target_secs <= (got10 | exp_ids):
                    complete_cov_with_ctx += 1
                hit_pols = {c["doc_key"] for c in cands[:10] if c["node_id"] in target_secs}
                if len(hit_pols) >= 2:
                    multi_pol_direct += 1
                direct_tok_list.append(dtoks)
                total_tok_list.append(sres["token_estimate"]["total_tokens"])

                if method == "two_stage_global_recovery":
                    unlabeled = [
                        {"node_id": c["node_id"], "doc_key": c["doc_key"], "rank": c["rank"],
                         "stage": c.get("retrieval_stage"), "preview": c["text"][:140]}
                        for c in cands[:5] if c["node_id"] not in target_secs
                    ]
                    if unlabeled:
                        unlabeled_for_adj[cl["node_id"]] = unlabeled

        scorecard[method] = {
            "policy_recall_at_3": f"{pol_r3}/{pol_rel_tot}",
            "policy_recall_at_3_rate": round(pol_r3 / pol_rel_tot, 4),
            "policy_primary_recall_at_3": f"{pol_prim_r3}/{pol_prim_tot}",
            "policy_primary_recall_at_3_rate": round(pol_prim_r3 / pol_prim_tot, 4),
            "policy_recall_at_5": f"{pol_r5}/{pol_rel_tot}",
            "policy_recall_at_5_rate": round(pol_r5 / pol_rel_tot, 4),
            "stage1_sections_outside_top4": f"{stage1_lost}/{sec_den}",
            "section_recall_at_5_direct": f"{sec_r5_num}/{sec_den}",
            "section_recall_at_5_direct_rate": round(sec_r5_num / sec_den, 4),
            "section_recall_at_10_direct": f"{sec_r10_num}/{sec_den}",
            "section_recall_at_10_direct_rate": round(sec_r10_num / sec_den, 4),
            "section_recall_at_10_token_budget_2k": f"{sec_r10_budget_num}/{sec_den}",
            "section_recall_at_10_token_budget_2k_rate": round(sec_r10_budget_num / sec_den, 4),
            "section_precision_at_10": f"{sec_p10_num}/{sec_p10_den}",
            "section_precision_at_10_rate": round(sec_p10_num / max(1, sec_p10_den), 4),
            "recovered_via_expanded_context": f"{ctx_recovered_num}/{sec_den}",
            "recovered_via_global_path": f"{global_recovered_num}/{sec_den}",
            "combined_recall_direct_plus_ctx": f"{sec_r10_num + ctx_recovered_num}/{sec_den}",
            "combined_recall_direct_plus_ctx_rate": round((sec_r10_num + ctx_recovered_num) / sec_den, 4),
            "complete_obligation_coverage_direct": f"{complete_cov_direct}/{clauses_tot}",
            "complete_obligation_coverage_with_ctx": f"{complete_cov_with_ctx}/{clauses_tot}",
            "multi_policy_coverage_at_10": f"{multi_pol_direct}/{clauses_tot}",
            "multi_policy_coverage_at_10_rate": round(multi_pol_direct / clauses_tot, 4),
            "avg_direct_tokens": round(sum(direct_tok_list) / len(direct_tok_list), 1),
            "avg_total_tokens_incl_ctx": round(sum(total_tok_list) / len(total_tok_list), 1),
            "avg_query_latency_ms": round(sum(lat_ms) / len(lat_ms), 2),
        }
        print(f"METHOD {method}: {json.dumps(scorecard[method])}", flush=True)

    if example_pkg:
        EXAMPLE_PKG.write_text(json.dumps(example_pkg, indent=2) + "\n", encoding="utf-8")

    viewer_path = build_impact_viewer({"methods": list(ALL_METHODS), "regulations": viewer_regs}, out_path=VIEWER_HTML)
    ws_mb, peak_mb = process_memory_mb()

    out = {
        "phase": "32b_hierarchical_retrieval",
        "judgments_sha256": j_sha,
        "label_status": judgments["label_status"],
        "equal_candidate_budgets": [5, 10],
        "equal_direct_token_budget": MAX_DIRECT_TOKENS,
        "new_holdouts_consumed": 0,
        "llm_calls": 0,
        "policy_families": families,
        "catalogue_metadata_after_fix": [
            {
                "doc_key": d["doc_key"], "institution": d["institution"],
                "institution_source": d["institution_source"],
                "policy_family": d["policy_family"], "version": d["version"],
                "publication_date": d["publication_date"],
            }
            for d in cat.list_documents(doc_type="policy")
        ],
        "total_wall_seconds": round(time.perf_counter() - t0, 2),
        "rss_mb": ws_mb,
        "peak_rss_mb": peak_mb,
        "viewer_html": str(viewer_path),
        "example_evidence_package": str(EXAMPLE_PKG),
        "scorecard": scorecard,
        "unlabeled_candidates_for_adjudication": unlabeled_for_adj,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    cat.close()
    print(f"DONE wall={out['total_wall_seconds']}s ws={ws_mb}MB peak={peak_mb}MB -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
