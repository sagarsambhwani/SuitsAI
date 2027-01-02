"""Phase 32B — Two-stage hierarchical retrieval, separate graph context, and evidence packages.

Keeps Phase 32A flat retrieval (`retrieval.py`) unchanged for clean baseline comparison.
Zero generative LLM calls. Zero manually tuned weights (pure RRF 1/(60+rank)).
"""
import asyncio
import re

from services.review.models import LocalModels
from services.review.preservation import lexical

from .catalogue import DocumentCatalogue
from .retrieval import (
    MAX_EMBED_CHARS,
    RRF_K,
    _build_corpus_cache,
    _cosine_scores,
    _embed_missing,
    _query_node_text,
    _rank_all,
    _rank_positive,
    _rrf_fuse,
)

HIER_METHODS = ("two_stage", "two_stage_graph", "two_stage_global_recovery")
RE_EXCEPTION = re.compile(
    r"\b(?:except|unless|provided\s+that|notwithstanding|explanation\s*:|subject\s+to|exemption|exempted)\b",
    re.IGNORECASE,
)


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4) if text else 0


def _source_spans(node: dict) -> list[dict]:
    out = []
    for sp in node.get("spans") or []:
        out.append({
            "id": sp.get("id"),
            "pages": sp.get("pages", node["pages"]),
            "bbox": node.get("bbox"),
            "text": sp.get("text", ""),
            "method": sp.get("method", node.get("method")),
            "ocr_confidence": sp.get("ocr_confidence", node.get("ocr_confidence")),
        })
    return out


def _apply_token_budget(items: list[dict], max_tokens: int | None) -> tuple[list[dict], int, int]:
    """Return (kept_items, tokens_used, dropped_count) without altering relative rank order."""
    if max_tokens is None:
        toks = sum(_estimate_tokens(it["text"]) for it in items)
        return items, toks, 0
    kept = []
    used = 0
    dropped = 0
    for it in items:
        t = _estimate_tokens(it["text"])
        if kept and used + t > max_tokens:
            dropped += 1
            continue
        kept.append(it)
        used += t
    return kept, used, dropped


def stage1_policy_discovery(
    cat: DocumentCatalogue,
    query_text: str,
    policy_keys: list[str],
    *,
    corpus_cache=None,
    query_vec: tuple[float, ...] | list[float] | None = None,
    doc_vecs: dict[str, tuple[float, ...]] | None = None,
) -> list[dict]:
    """Length-invariant Stage-1 policy ranking via RRF(semantic top-3 mean, bm25 top-3 mean)."""
    docs_by_key, nodes, _, c_ids, body_texts, _ = corpus_cache or _build_corpus_cache(cat, policy_keys)

    bm25_all = list(lexical(query_text, body_texts))
    bm25_by_doc: dict[str, list[float]] = {pk: [] for pk in docs_by_key}
    for nid, sc in zip(c_ids, bm25_all):
        dk = nid.split(":", 1)[0]
        if dk in bm25_by_doc and sc > 0:
            bm25_by_doc[dk].append(sc)
    bm25_top3 = {
        pk: (sum(sorted(v, reverse=True)[:3]) / min(3, len(v)) if v else 0.0)
        for pk, v in bm25_by_doc.items()
    }
    p_ids = sorted(docs_by_key.keys())
    bm25_rank = _rank_positive(p_ids, [bm25_top3[pk] for pk in p_ids])

    if doc_vecs is None:
        doc_vecs = asyncio.run(_embed_missing(cat, nodes, docs_by_key))
    if query_vec is None:
        query_vec = tuple(asyncio.run(LocalModels().embed(["search_query: " + query_text[:MAX_EMBED_CHARS]]))[0])
    cos_all = _cosine_scores(query_vec, doc_vecs, c_ids)
    sem_by_doc: dict[str, list[float]] = {pk: [] for pk in docs_by_key}
    for nid, sc in zip(c_ids, cos_all):
        dk = nid.split(":", 1)[0]
        if dk in sem_by_doc:
            sem_by_doc[dk].append(sc)
    sem_top3 = {
        pk: (sum(sorted(v, reverse=True)[:3]) / min(3, len(v)) if v else 0.0)
        for pk, v in sem_by_doc.items()
    }
    sem_rank = _rank_all(p_ids, [sem_top3[pk] for pk in p_ids])

    fused, fused_scores = _rrf_fuse([sem_rank, bm25_rank], k=RRF_K)

    # Map version-group siblings so older/newer versions stay visible side-by-side.
    by_family: dict[str, list[str]] = {}
    for pk, m in docs_by_key.items():
        if m.get("policy_family"):
            by_family.setdefault(m["policy_family"], []).append(pk)

    out = []
    for rank, pk in enumerate(fused, 1):
        m = docs_by_key[pk]
        reasons = [f"sem_top3_mean={sem_top3[pk]:.3f}"]
        if bm25_top3[pk] > 0:
            reasons.append(f"bm25_top3_mean={bm25_top3[pk]:.2f}")
        fam = m.get("policy_family")
        siblings = sorted(x for x in by_family.get(fam, []) if x != pk) if fam else []
        out.append({
            "rank": rank,
            "score": round(fused_scores[pk], 6),
            "doc_key": pk,
            "file": m["file"],
            "institution": m["institution"],
            "institution_source": m["institution_source"],
            "title": m["title"],
            "version": m["version"],
            "publication_date": m["publication_date"],
            "effective_date": m["effective_date"],
            "policy_family": fam,
            "version_group_siblings": siblings,
            "pages": m["pages"],
            "ocr_ran_pages": len(m["ocr_ran_pages"]),
            "warnings": [w["code"] for w in m["warnings"]],
            "stage1_reasons": reasons,
        })
    return out


def expand_structural_context(
    cat: DocumentCatalogue,
    direct_hits: list[dict],
    by_id: dict[str, dict],
    docs_by_key: dict[str, dict],
    *,
    max_per_hit: int = 3,
    max_total_tokens: int | None = None,
) -> list[dict]:
    """Bounded typed structural context SEPARATE from direct retrieval hits.

    Never displaces direct hits. Captures exceptions, footnotes, referenced tables/nodes,
    parent clauses, sub-clauses, and multi-page continuation notices.
    """
    direct_ids = {h["node_id"] for h in direct_hits}
    added_ids: set[str] = set()
    items: list[dict] = []

    for hit in direct_hits:
        nid = hit["node_id"]
        dk = hit["doc_key"]
        node = by_id.get(nid)
        if not node:
            continue
        nb = cat.get_directional_neighbors(dk, nid)
        ordered_cands: list[tuple[str, str]] = []

        # Priority 1: explicit exception/proviso sibling clauses under the same parent
        for parent_id in nb["parent"]:
            p_nb = cat.get_directional_neighbors(dk, parent_id)
            for sib in p_nb["subclauses"]:
                if sib != nid and sib in by_id and RE_EXCEPTION.search(by_id[sib]["text"]):
                    ordered_cands.append((sib, "exception_sibling"))
        # Priority 2: attached footnotes & referenced tables/annexes
        for fn in nb["footnotes"]:
            ordered_cands.append((fn, "footnote"))
        for ref in nb["referenced"]:
            if ref in by_id:
                rel = "referenced_table" if by_id[ref]["kind"] == "table" else "referenced_node"
                ordered_cands.append((ref, rel))
        # Priority 3: parent clause/heading and child sub-clauses
        for par in nb["parent"]:
            ordered_cands.append((par, "parent_clause"))
        for sub in nb["subclauses"]:
            ordered_cands.append((sub, "subclause"))

        taken = 0
        for cid, relation in ordered_cands:
            if taken >= max_per_hit:
                break
            if cid in direct_ids or cid in added_ids or cid not in by_id:
                continue
            cn = by_id[cid]
            if cn.get("is_metadata_header"):
                continue
            dm = docs_by_key[cn["doc_key"]]
            items.append({
                "kind": "expanded_structural_context",
                "context_for_node_id": nid,
                "relation": relation,
                "doc_key": cn["doc_key"],
                "institution": dm["institution"],
                "node_id": cid,
                "node_kind": cn["kind"],
                "label": cn.get("label"),
                "title": cn.get("title"),
                "pages": cn["pages"],
                "bbox": cn["bbox"],
                "continues_across_pages": len(cn["pages"]) > 1,
                "extraction_method": cn["method"],
                "ocr_confidence": cn["ocr_confidence"],
                "text": cn["text"],
                "source_spans": _source_spans(cn),
            })
            added_ids.add(cid)
            taken += 1

    kept, _, _ = _apply_token_budget(items, max_total_tokens)
    return kept


def _rank_within_policy(
    policy_key: str,
    pol_ids: list[str],
    bm25_map: dict[str, float],
    hier_map: dict[str, float],
    sem_map: dict[str, float],
) -> tuple[list[str], dict[str, float]]:
    b_r = _rank_positive(pol_ids, [bm25_map[i] for i in pol_ids])
    h_r = _rank_positive(pol_ids, [hier_map[i] for i in pol_ids])
    s_r = _rank_all(pol_ids, [sem_map[i] for i in pol_ids])
    return _rrf_fuse([b_r, h_r, s_r], k=RRF_K)


def discover_hierarchical(
    cat: DocumentCatalogue,
    query_node_id: str,
    policy_keys: list[str],
    *,
    method: str = "two_stage_global_recovery",
    limit: int = 10,
    stage1_top_m: int = 4,
    max_tokens: int | None = None,
    max_context_per_hit: int = 3,
    max_context_tokens: int | None = None,
    corpus_cache=None,
    query_vecs: dict[str, tuple[float, ...]] | None = None,
    doc_vecs: dict[str, tuple[float, ...]] | None = None,
    stage1_policies: list[dict] | None = None,
) -> dict:
    """Two-stage per-policy balanced retrieval + optional separate graph context + global recovery."""
    if method not in HIER_METHODS:
        raise ValueError(f"Unknown hierarchical method: {method}")
    q_node = cat.get_node(query_node_id)
    if not q_node:
        raise ValueError(f"Query node not found: {query_node_id}")
    q_text = _query_node_text(cat, q_node)

    docs_by_key, nodes, by_id, ids, body_texts, hier_texts = corpus_cache or _build_corpus_cache(cat, policy_keys)

    if doc_vecs is None:
        doc_vecs = asyncio.run(_embed_missing(cat, nodes, docs_by_key))
    qv = (query_vecs or {}).get(query_node_id)
    if qv is None:
        qv = tuple(asyncio.run(LocalModels().embed(["search_query: " + q_text[:MAX_EMBED_CHARS]]))[0])

    # Stage 1: rank candidate policies (shared per regulation if passed, else clause-level).
    if stage1_policies is None:
        stage1_policies = stage1_policy_discovery(
            cat, q_text, policy_keys,
            corpus_cache=(docs_by_key, nodes, by_id, ids, body_texts, hier_texts),
            query_vec=qv, doc_vecs=doc_vecs,
        )
    selected_pols = [p["doc_key"] for p in stage1_policies[:stage1_top_m]]
    selected_set = set(selected_pols)

    # Precompute section scores once across corpus (no extra embedding calls).
    bm25_scores = list(lexical(q_text, body_texts))
    hier_scores = list(lexical(q_text, hier_texts))
    cos_scores = _cosine_scores(qv, doc_vecs, ids)
    bm25_map = dict(zip(ids, bm25_scores))
    hier_map = dict(zip(ids, hier_scores))
    sem_map = dict(zip(ids, cos_scores))

    # Stage 2: rank independently within EACH selected policy, then interleave round-robin
    # so long policies can never monopolize all slots.
    ids_by_doc: dict[str, list[str]] = {}
    for nid in ids:
        ids_by_doc.setdefault(nid.split(":", 1)[0], []).append(nid)

    per_pol_ranked: dict[str, list[str]] = {}
    per_pol_scores: dict[str, float] = {}
    for pk in selected_pols:
        pids = ids_by_doc.get(pk, [])
        if not pids:
            continue
        ranked, rscores = _rank_within_policy(pk, pids, bm25_map, hier_map, sem_map)
        per_pol_ranked[pk] = ranked
        per_pol_scores.update(rscores)

    # Equal-budget reservation for global recovery slots (e.g., K=10 -> 8+2, K=5 -> 4+1).
    recovery_slots = max(1, limit // 5) if (method == "two_stage_global_recovery" and len(selected_pols) < len(docs_by_key)) else 0
    stage2_budget = limit - recovery_slots

    rr_ids: list[str] = []
    stage_tag: dict[str, str] = {}
    depth = 0
    while len(rr_ids) < stage2_budget:
        added_round = False
        for pk in selected_pols:
            ranked = per_pol_ranked.get(pk, [])
            if depth < len(ranked):
                nid = ranked[depth]
                rr_ids.append(nid)
                stage_tag[nid] = f"stage2_per_policy_rank_{depth + 1}"
                added_round = True
                if len(rr_ids) >= stage2_budget:
                    break
        if not added_round:
            break
        depth += 1

    # Global recovery path strictly fills reserved trailing slots from policies NOT in Stage 1.
    if recovery_slots > 0:
        outside_ids = [nid for nid in ids if nid.split(":", 1)[0] not in selected_set]
        if outside_ids:
            b_out = _rank_positive(outside_ids, [bm25_map[i] for i in outside_ids])
            s_out = _rank_all(outside_ids, [sem_map[i] for i in outside_ids])
            g_fused, g_scores = _rrf_fuse([b_out, s_out], k=RRF_K)
            for nid in g_fused[:recovery_slots]:
                rr_ids.append(nid)
                per_pol_scores[nid] = g_scores[nid]
                stage_tag[nid] = "global_recovery_outside_stage1"

    raw_direct: list[dict] = []
    for idx, nid in enumerate(rr_ids[:limit], 1):
        n = by_id[nid]
        dm = docs_by_key[n["doc_key"]]
        reasons = [stage_tag.get(nid, "stage2")]
        if bm25_map.get(nid, 0.0) > 0:
            reasons.append(f"bm25={bm25_map[nid]:.2f}")
        if hier_map.get(nid, 0.0) > 0:
            reasons.append(f"heading={hier_map[nid]:.2f}")
        reasons.append(f"semantic={sem_map.get(nid, 0.0):.3f}")
        raw_direct.append({
            "kind": "retrieval_candidate_not_legal_verdict",
            "rank": idx,
            "score": round(per_pol_scores.get(nid, 0.0), 6),
            "method": method,
            "retrieval_stage": stage_tag.get(nid, "stage2"),
            "retrieval_reasons": reasons,
            "doc_key": n["doc_key"],
            "file": dm["file"],
            "institution": dm["institution"],
            "doc_title": dm["title"],
            "version": dm["version"],
            "policy_family": dm.get("policy_family"),
            "node_id": nid,
            "node_kind": n["kind"],
            "label": n.get("label"),
            "title": n.get("title"),
            "pages": n["pages"],
            "bbox": n["bbox"],
            "continues_across_pages": len(n["pages"]) > 1,
            "extraction_method": n["method"],
            "ocr_confidence": n["ocr_confidence"],
            "doc_warnings": [w["code"] for w in dm.get("warnings", [])],
            "text": n["text"],
            "original_text": n["original_text"],
            "source_spans": _source_spans(n),
        })

    direct_hits, direct_tokens, dropped_by_budget = _apply_token_budget(raw_direct, max_tokens)

    expanded_context: list[dict] = []
    if method in ("two_stage_graph", "two_stage_global_recovery"):
        expanded_context = expand_structural_context(
            cat, direct_hits, by_id, docs_by_key,
            max_per_hit=max_context_per_hit,
            max_total_tokens=max_context_tokens,
        )
    expanded_tokens = sum(_estimate_tokens(c["text"]) for c in expanded_context)

    return {
        "kind": "hierarchical_retrieval_not_legal_verdict",
        "method": method,
        "regulation_doc_key": q_node["doc_key"],
        "query_node_id": query_node_id,
        "query_pages": q_node["pages"],
        "query_label": q_node.get("label"),
        "query_text": q_node["text"],
        "stage1_selected_policies": selected_pols,
        "stage1_policies": stage1_policies,
        "candidates": direct_hits,
        "expanded_context": expanded_context,
        "token_estimate": {
            "direct_tokens": direct_tokens,
            "expanded_tokens": expanded_tokens,
            "total_tokens": direct_tokens + expanded_tokens,
            "dropped_by_token_budget": dropped_by_budget,
        },
    }


def build_evidence_package(cat: DocumentCatalogue, retrieval_result: dict) -> dict:
    """Assemble reusable Layer 3 -> Layer 4 evidence package (NO compliance verdicts)."""
    q_node = cat.get_node(retrieval_result["query_node_id"])
    reg_meta = cat.get_document(retrieval_result["regulation_doc_key"]) or {}
    direct = retrieval_result["candidates"]
    expanded = retrieval_result.get("expanded_context", [])

    warnings_seen: dict[str, dict] = {}
    missing_or_unresolved: list[str] = []
    for p in retrieval_result["stage1_policies"][: len(retrieval_result["stage1_selected_policies"])]:
        for wc in p.get("warnings", []):
            warnings_seen.setdefault(f"{p['doc_key']}:{wc}", {"doc_key": p["doc_key"], "code": wc})
            if wc == "scanned_tables_not_extracted":
                missing_or_unresolved.append(f"{p['doc_key']}: scanned page tables not extracted (manual verification needed).")
            elif wc == "unreadable_pages":
                missing_or_unresolved.append(f"{p['doc_key']}: contains unreadable page(s).")
            elif wc == "low_ocr_confidence_regions":
                missing_or_unresolved.append(f"{p['doc_key']}: contains low-confidence OCR region(s).")
    if not direct:
        missing_or_unresolved.append("No direct policy sections retrieved.")
    if retrieval_result["token_estimate"].get("dropped_by_token_budget"):
        missing_or_unresolved.append(
            f"{retrieval_result['token_estimate']['dropped_by_token_budget']} direct hit(s) deferred by token budget."
        )

    return {
        "schema": 1,
        "kind": "evidence_package_not_legal_verdict",
        "retrieval_method": retrieval_result["method"],
        "regulation": {
            "doc_key": reg_meta.get("doc_key", retrieval_result["regulation_doc_key"]),
            "title": reg_meta.get("title", "unknown"),
            "node_id": q_node["id"] if q_node else retrieval_result["query_node_id"],
            "label": q_node.get("label") if q_node else None,
            "pages": q_node["pages"] if q_node else [],
            "text": q_node["text"] if q_node else "",
            "source_spans": _source_spans(q_node) if q_node else [],
        },
        "candidate_policies": retrieval_result["stage1_policies"][: len(retrieval_result["stage1_selected_policies"])],
        "direct_evidence": direct,
        "expanded_context": expanded,
        "warnings": list(warnings_seen.values()),
        "missing_or_unresolved_evidence": missing_or_unresolved,
        "token_estimate": retrieval_result["token_estimate"],
    }
