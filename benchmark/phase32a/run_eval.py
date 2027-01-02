"""Phase 32A — Multi-policy catalogue & impact discovery evaluation.

Reuses all 19 already-exposed PDFs (5 RBI + 14 bank policies). Zero holdouts
consumed. Zero generative LLM calls. Local Ollama nomic-embed-text:latest only.
"""
import asyncio
import ctypes
from ctypes import wintypes
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from services.impact import (
    DocumentCatalogue,
    METHODS,
    build_impact_viewer,
    discover_clause_impacts,
    discover_policy_impacts,
)
from services.impact.retrieval import (
    EMBED_MODEL,
    MAX_EMBED_CHARS,
    _build_corpus_cache,
    _embed_missing,
    _query_node_text,
)
from services.reconstruction import reconstruct_document
from services.review.models import LocalModels

CACHE_31D = Path("F:/NewWorkspace/VoyagerAI-31d/data/phase31d/cache")
CACHE_32A = ROOT / "data" / "phase32a" / "cache"
DB_PATH = ROOT / "data" / "phase32a" / "impact_catalogue.db"
JUDGMENTS_PATH = Path(__file__).resolve().parent / "JUDGMENTS.json"
OUT_JSON = Path(__file__).resolve().parent / "results.json"
VIEWER_HTML = ROOT / "data" / "phase32a" / "viewer" / "index.html"

REG_KEYS = {"pair1_rule", "pair2_rule", "pair3_rule", "b01_rbi_conc", "b02_rbi_fmrd", "b03_rbi_dpss"}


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
    j_raw = JUDGMENTS_PATH.read_bytes()
    j_sha = sha256(j_raw).hexdigest()
    judgments = json.loads(j_raw.decode("utf-8"))

    # Collect all 19 already-exposed docs (reuse 31D cache + BoB 2023 reconstructed in 32A cache).
    bob = reconstruct_document(
        "F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/774a81f55479.pdf",
        doc_key="bob_prot_2023",
        cache_dir=CACHE_32A,
    )
    artifact_dirs = [Path(bob["artifact_dir"])]
    seen_sha = {bob["canonical"]["sha256"]}
    for p in sorted(CACHE_31D.glob("*/canonical.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        if c["sha256"] in seen_sha:
            continue
        seen_sha.add(c["sha256"])
        artifact_dirs.append(p.parent)

    cat = DocumentCatalogue(DB_PATH)
    for ad in artifact_dirs:
        c = json.loads((ad / "canonical.json").read_text(encoding="utf-8"))
        dtype = "regulation" if c["doc_key"] in REG_KEYS else "policy"
        cat.index_artifact_dir(ad, doc_type=dtype)

    all_docs = cat.list_documents()
    policy_keys = [d["doc_key"] for d in all_docs if d["doc_type"] == "policy"]
    reg_keys_all = [d["doc_key"] for d in all_docs if d["doc_type"] == "regulation"]
    print(f"Indexed {len(all_docs)} docs ({len(reg_keys_all)} regulations, {len(policy_keys)} policies)", flush=True)

    # Pre-embed all policy nodes + evaluated reg/clause query texts using local Ollama nomic-embed-text:latest.
    corpus_cache = _build_corpus_cache(cat, policy_keys)
    docs_by_key, pol_nodes, _, _, _, _ = corpus_cache
    et0 = time.perf_counter()
    doc_vecs = asyncio.run(_embed_missing(cat, pol_nodes, docs_by_key))
    embed_docs_seconds = round(time.perf_counter() - et0, 2)
    print(f"Policy embeddings ready: {len(doc_vecs)} nodes in {embed_docs_seconds}s ({EMBED_MODEL})", flush=True)

    # Embed regulation & clause queries once (fair across semantic & hybrid_graph).
    models = LocalModels()
    qt0 = time.perf_counter()
    query_vecs = {}
    q_items = []
    q_keys = []
    for reg in judgments["regulations"]:
        rm = cat.get_document(reg["doc_key"])
        rnodes = cat.get_nodes(doc_keys=[reg["doc_key"]])
        rtoc = " ".join((t.get("title") or "") for t in rm.get("toc", []))
        rtext = (f"{rm.get('title', '')} {rtoc} " + " ".join(n["text"] for n in rnodes if n["kind"] in ("heading", "clause")))[:MAX_EMBED_CHARS]
        q_keys.append(reg["doc_key"])
        q_items.append("search_query: " + rtext)
        for cl in reg["clauses"]:
            qn = cat.get_node(cl["node_id"])
            q_keys.append(cl["node_id"])
            q_items.append("search_query: " + _query_node_text(cat, qn))
    embs = asyncio.run(models.embed(q_items))
    for k, v in zip(q_keys, embs, strict=True):
        query_vecs[k] = tuple(v)
    embed_queries_seconds = round(time.perf_counter() - qt0, 2)
    print(f"Query embeddings ready: {len(query_vecs)} queries in {embed_queries_seconds}s", flush=True)

    # Evaluate all 4 methods independently.
    scorecard = {}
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

    for method in METHODS:
        pol_r1 = pol_r3 = pol_r5 = pol_p5_num = pol_p5_den = pol_rel_total = 0
        pol_prim_r3 = pol_prim_total = 0
        sec_r5_num = sec_r10_num = sec_den = 0
        multi_pol_hits = 0
        clauses_total = 0
        missed_policies = []
        false_pos_top5 = []
        latencies_ms = []

        for ri, reg in enumerate(judgments["regulations"]):
            rel = set(reg["relevant_policies"])
            prim = set(reg["primary_policies"])
            mt0 = time.perf_counter()
            pres = discover_policy_impacts(
                cat, reg["doc_key"], policy_keys, method=method, limit=len(policy_keys),
                query_vecs=query_vecs, doc_vecs=doc_vecs,
            )
            latencies_ms.append((time.perf_counter() - mt0) * 1000.0)
            viewer_regs[ri]["policy_results"][method] = pres

            top_keys = [c["doc_key"] for c in pres["candidates"]]
            pol_r1 += len(rel & set(top_keys[:1]))
            pol_r3 += len(rel & set(top_keys[:3]))
            pol_r5 += len(rel & set(top_keys[:5]))
            pol_rel_total += len(rel)
            pol_prim_r3 += len(prim & set(top_keys[:3]))
            pol_prim_total += len(prim)
            pol_p5_num += len(rel & set(top_keys[:5]))
            pol_p5_den += min(5, len(top_keys))
            missed = sorted(rel - set(top_keys[:5]))
            if missed:
                missed_policies.append({"reg": reg["doc_key"], "missed_top5": missed})
            fps = [k for k in top_keys[:5] if k not in rel]
            if fps:
                false_pos_top5.append({"reg": reg["doc_key"], "fp_top5": fps})

            for ci, cl in enumerate(reg["clauses"]):
                clauses_total += 1
                target_secs = set(cl["relevant_sections"])
                mt1 = time.perf_counter()
                sres = discover_clause_impacts(
                    cat, cl["node_id"], policy_keys, method=method, limit=10,
                    corpus_cache=corpus_cache, query_vecs=query_vecs, doc_vecs=doc_vecs,
                )
                latencies_ms.append((time.perf_counter() - mt1) * 1000.0)
                viewer_regs[ri]["clauses"][ci]["section_results"][method] = sres

                got5 = {c["node_id"] for c in sres["candidates"][:5]}
                got10 = {c["node_id"] for c in sres["candidates"][:10]}
                sec_r5_num += len(target_secs & got5)
                sec_r10_num += len(target_secs & got10)
                sec_den += len(target_secs)

                # Multi-policy evidence coverage: distinct relevant policies represented in top-10 sections
                hit_pols = {c["doc_key"] for c in sres["candidates"][:10] if c["node_id"] in target_secs}
                if len(hit_pols) >= 2:
                    multi_pol_hits += 1

        scorecard[method] = {
            "policy_recall_at_1": f"{pol_r1}/{pol_rel_total}",
            "policy_recall_at_1_rate": round(pol_r1 / pol_rel_total, 4),
            "policy_recall_at_3": f"{pol_r3}/{pol_rel_total}",
            "policy_recall_at_3_rate": round(pol_r3 / pol_rel_total, 4),
            "policy_primary_recall_at_3": f"{pol_prim_r3}/{pol_prim_total}",
            "policy_primary_recall_at_3_rate": round(pol_prim_r3 / pol_prim_total, 4),
            "policy_recall_at_5": f"{pol_r5}/{pol_rel_total}",
            "policy_recall_at_5_rate": round(pol_r5 / pol_rel_total, 4),
            "policy_precision_at_5": f"{pol_p5_num}/{pol_p5_den}",
            "policy_precision_at_5_rate": round(pol_p5_num / pol_p5_den, 4),
            "section_recall_at_5": f"{sec_r5_num}/{sec_den}",
            "section_recall_at_5_rate": round(sec_r5_num / sec_den, 4),
            "section_recall_at_10": f"{sec_r10_num}/{sec_den}",
            "section_recall_at_10_rate": round(sec_r10_num / sec_den, 4),
            "multi_policy_coverage_at_10": f"{multi_pol_hits}/{clauses_total}",
            "multi_policy_coverage_at_10_rate": round(multi_pol_hits / clauses_total, 4),
            "avg_query_latency_ms": round(sum(latencies_ms) / len(latencies_ms), 2),
            "missed_relevant_policies_top5": missed_policies,
            "false_positive_candidates_top5": false_pos_top5,
        }
        print(f"METHOD {method}: {json.dumps(scorecard[method])}", flush=True)

    # Generate lightweight local visual HTML inspector
    viewer_path = build_impact_viewer(
        {"methods": list(METHODS), "regulations": viewer_regs},
        out_path=VIEWER_HTML,
    )
    ws_mb, peak_mb = process_memory_mb()
    out = {
        "phase": "32a_impact_discovery",
        "judgments_sha256": j_sha,
        "label_status": judgments["label_status"],
        "embed_model": EMBED_MODEL,
        "embed_docs_seconds": embed_docs_seconds,
        "embed_queries_seconds": embed_queries_seconds,
        "catalogue_documents": len(all_docs),
        "regulations_total": len(reg_keys_all),
        "regulations_evaluated": len(judgments["regulations"]),
        "policies_in_catalogue": len(policy_keys),
        "policy_nodes_indexed": len(pol_nodes),
        "new_holdouts_consumed": 0,
        "llm_calls": 0,
        "total_wall_seconds": round(time.perf_counter() - t0, 2),
        "rss_mb": ws_mb,
        "peak_rss_mb": peak_mb,
        "db_path": str(DB_PATH),
        "viewer_html": str(viewer_path),
        "catalogue_metadata": [
            {
                "doc_key": d["doc_key"], "doc_type": d["doc_type"], "institution": d["institution"],
                "institution_source": d["institution_source"], "pages": d["pages"],
                "publication_date": d["publication_date"], "version": d["version"],
                "warnings": [w["code"] for w in d["warnings"]],
            }
            for d in all_docs
        ],
        "scorecard": scorecard,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    cat.close()
    print(f"DONE wall={out['total_wall_seconds']}s ws={ws_mb}MB peak={peak_mb}MB -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
