"""Incremental, weight-free RRF impact discovery over DocumentCatalogue.

Approaches compared independently (zero LLM calls, zero manually tuned weights):
  - bm25:         Pure lexical BM25 (reuses services.review.preservation.lexical)
  - hierarchy:    RRF(BM25(body), BM25(heading/ToC path + title + label))
  - semantic:     Local Ollama embeddings (nomic-embed-text:latest), cached in SQLite
  - hybrid_graph: RRF(bm25, hierarchy, semantic) + bounded 1-hop structural expansion

Outputs are retrieval CANDIDATES ONLY — never compliance gaps or legal applicability verdicts.
"""
import asyncio
import math
import re
import struct
from typing import Iterable

from services.review.models import LocalModels
from services.review.preservation import lexical

from .catalogue import DocumentCatalogue

METHODS = ("bm25", "hierarchy", "semantic", "hybrid_graph")
RRF_K = 60
EMBED_MODEL = LocalModels.embedder
MAX_EMBED_CHARS = 1800


def _pack_vec(vec: Iterable[float]) -> bytes:
    vals = list(vec)
    return struct.pack(f"<{len(vals)}f", *vals)


def _unpack_vec(blob: bytes) -> tuple[float, ...]:
    n = len(blob) // 4
    return struct.unpack(f"<{n}f", blob)


def _rrf_fuse(rankings: list[list[str]], k: int = RRF_K) -> tuple[list[str], dict[str, float]]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for pos, item_id in enumerate(ranking, 1):
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + pos)
    ordered = sorted(scores.keys(), key=lambda x: (-scores[x], x))
    return ordered, scores


def _topic_only(text: str) -> str:
    """Drop bare numbering/short labels from headings so section '1' never matches unrelated '1'."""
    return re.sub(r"\b\d+[a-z]?\b", " ", text or "")


def _node_hierarchy_text(node: dict, by_id: dict[str, dict], doc_meta: dict) -> str:
    parts = [doc_meta.get("title") or ""]
    for anc_id in node.get("section_path") or []:
        anc = by_id.get(anc_id)
        if anc:
            parts.append(anc.get("title") or anc.get("label") or "")
    if node.get("title"):
        parts.append(str(node["title"]))
    return _topic_only(" | ".join(p for p in parts if p and p != "unknown"))


def _node_embed_text(node: dict, by_id: dict[str, dict], doc_meta: dict) -> str:
    hdr = _node_hierarchy_text(node, by_id, doc_meta)
    body = (node.get("text") or "").strip()
    return f"{hdr}\n{body}"[:MAX_EMBED_CHARS]


async def _embed_missing(cat: DocumentCatalogue, nodes: list[dict], docs_by_key: dict[str, dict], models: LocalModels | None = None) -> dict[str, tuple[float, ...]]:
    ids = [n["id"] for n in nodes]
    cached = cat.load_embeddings(EMBED_MODEL, ids)
    missing = [n for n in nodes if n["id"] not in cached]
    if missing:
        client = models or LocalModels()
        by_id = {n["id"]: n for n in nodes}
        to_save = []
        for i in range(0, len(missing), 16):
            batch = missing[i:i + 16]
            texts = ["search_document: " + _node_embed_text(n, by_id, docs_by_key[n["doc_key"]]) for n in batch]
            vecs = await client.embed(texts)
            dim = len(vecs[0])
            for n, v in zip(batch, vecs, strict=True):
                blob = _pack_vec(v)
                cached[n["id"]] = blob
                to_save.append((n["id"], blob))
            cat.save_embeddings(EMBED_MODEL, dim, to_save)
            to_save.clear()
    return {nid: _unpack_vec(blob) for nid, blob in cached.items()}


def ensure_embeddings(cat: DocumentCatalogue, doc_keys: list[str] | None = None, models: LocalModels | None = None) -> int:
    """Populate SQLite embedding cache for all substantive nodes in `doc_keys`."""
    docs_by_key = {d["doc_key"]: d for d in cat.list_documents()}
    nodes = [
        n for n in cat.get_nodes(doc_keys=doc_keys)
        if n["kind"] in ("heading", "clause", "paragraph", "table", "footnote")
    ]
    before = len(cat.load_embeddings(EMBED_MODEL, [n["id"] for n in nodes]))
    asyncio.run(_embed_missing(cat, nodes, docs_by_key, models=models))
    return len(nodes) - before


def _cosine_scores(q_vec: tuple[float, ...] | list[float], doc_vecs: dict[str, tuple[float, ...]], ids: list[str]) -> list[float]:
    q_norm = math.hypot(*q_vec) or 1.0
    out = []
    for nid in ids:
        dv = doc_vecs.get(nid)
        if not dv or len(dv) != len(q_vec):
            out.append(0.0)
        else:
            d_norm = math.hypot(*dv) or 1.0
            dot = sum(a * b for a, b in zip(q_vec, dv))
            out.append(dot / (q_norm * d_norm))
    return out


def _rank_positive(ids: list[str], scores: list[float]) -> list[str]:
    paired = [(i, s) for i, s in zip(ids, scores) if s > 0]
    paired.sort(key=lambda x: (-x[1], x[0]))
    return [i for i, _ in paired]


def _rank_all(ids: list[str], scores: list[float]) -> list[str]:
    paired = list(zip(ids, scores))
    paired.sort(key=lambda x: (-x[1], x[0]))
    return [i for i, _ in paired]


def _query_node_text(cat: DocumentCatalogue, query_node: dict) -> str:
    doc_meta = cat.get_document(query_node["doc_key"]) or {}
    anc_titles = []
    for aid in query_node.get("section_path") or []:
        anc = cat.get_node(aid)
        if anc and anc.get("title"):
            anc_titles.append(anc["title"])
    hdr = " | ".join(p for p in [doc_meta.get("title", ""), *anc_titles] if p and p != "unknown")
    return f"{hdr}\n{query_node['text']}"[:MAX_EMBED_CHARS]


def _format_candidate(node: dict, doc_meta: dict, rank: int, score: float, method: str, reasons: list[str]) -> dict:
    return {
        "kind": "retrieval_candidate_not_legal_verdict",
        "rank": rank,
        "score": round(score, 6),
        "method": method,
        "retrieval_reasons": reasons,
        "doc_key": node["doc_key"],
        "file": doc_meta["file"],
        "institution": doc_meta["institution"],
        "doc_title": doc_meta["title"],
        "node_id": node["id"],
        "node_kind": node["kind"],
        "label": node.get("label"),
        "title": node.get("title"),
        "pages": node["pages"],
        "bbox": node["bbox"],
        "extraction_method": node["method"],
        "ocr_confidence": node["ocr_confidence"],
        "doc_warnings": [w["code"] for w in doc_meta.get("warnings", [])],
        "text": node["text"],
        "original_text": node["original_text"],
    }


def _build_corpus_cache(cat: DocumentCatalogue, policy_keys: list[str]):
    docs_by_key = {d["doc_key"]: d for d in cat.list_documents() if d["doc_key"] in policy_keys}
    nodes = [
        n for n in cat.get_nodes(doc_keys=policy_keys)
        if n["kind"] in ("heading", "clause", "paragraph", "table", "footnote")
    ]
    by_id = {n["id"]: n for n in nodes}
    ids = [n["id"] for n in nodes]
    body_texts = [n["text"] for n in nodes]
    hier_texts = [_node_hierarchy_text(n, by_id, docs_by_key[n["doc_key"]]) for n in nodes]
    return docs_by_key, nodes, by_id, ids, body_texts, hier_texts


def discover_clause_impacts(
    cat: DocumentCatalogue,
    query_node_id: str,
    policy_keys: list[str],
    *,
    method: str = "hybrid_graph",
    limit: int = 10,
    expand_seeds: int = 5,
    max_expand_per_seed: int = 2,
    corpus_cache=None,
    query_vecs: dict[str, tuple[float, ...]] | None = None,
    doc_vecs: dict[str, tuple[float, ...]] | None = None,
) -> dict:
    """Rank relevant policy sections for a single regulation clause."""
    if method not in METHODS:
        raise ValueError(f"Unknown method: {method}")
    q_node = cat.get_node(query_node_id)
    if not q_node:
        raise ValueError(f"Query node not found: {query_node_id}")
    q_text = _query_node_text(cat, q_node)

    docs_by_key, nodes, by_id, ids, body_texts, hier_texts = corpus_cache or _build_corpus_cache(cat, policy_keys)

    bm25_scores = list(lexical(q_text, body_texts))
    bm25_rank = _rank_positive(ids, bm25_scores)
    bm25_map = dict(zip(ids, bm25_scores))

    hier_scores = list(lexical(q_text, hier_texts))
    hier_rank_only = _rank_positive(ids, hier_scores)
    hier_fused, hier_rrf = _rrf_fuse([bm25_rank, hier_rank_only])
    hier_map = dict(zip(ids, hier_scores))

    sem_rank: list[str] = []
    sem_map: dict[str, float] = {}
    if method in ("semantic", "hybrid_graph"):
        if doc_vecs is None:
            doc_vecs = asyncio.run(_embed_missing(cat, nodes, docs_by_key))
        if query_vecs is not None and query_node_id in query_vecs:
            qv = query_vecs[query_node_id]
        else:
            qv = tuple(asyncio.run(LocalModels().embed(["search_query: " + q_text]))[0])
        cos = _cosine_scores(qv, doc_vecs, ids)
        sem_map = dict(zip(ids, cos))
        sem_rank = _rank_all(ids, cos)

    reasons: dict[str, list[str]] = {}
    if method == "bm25":
        ordered = bm25_rank[:limit]
        score_map = bm25_map
        for nid in ordered:
            reasons[nid] = [f"bm25_body={bm25_map.get(nid, 0.0):.2f}"]
    elif method == "hierarchy":
        ordered = hier_fused[:limit]
        score_map = hier_rrf
        for nid in ordered:
            r = []
            if bm25_map.get(nid, 0.0) > 0:
                r.append(f"bm25_body={bm25_map[nid]:.2f}")
            if hier_map.get(nid, 0.0) > 0:
                r.append(f"bm25_heading={hier_map[nid]:.2f}")
            reasons[nid] = r or ["rrf_hierarchy"]
    elif method == "semantic":
        ordered = sem_rank[:limit]
        score_map = sem_map
        for nid in ordered:
            reasons[nid] = [f"cosine={sem_map.get(nid, 0.0):.4f}"]
    else:
        fused, fused_scores = _rrf_fuse([bm25_rank, hier_fused, sem_rank])
        score_map = dict(fused_scores)
        for nid in fused[: max(limit, expand_seeds)]:
            r = []
            if bm25_map.get(nid, 0.0) > 0:
                r.append(f"bm25={bm25_map[nid]:.2f}")
            if hier_map.get(nid, 0.0) > 0:
                r.append(f"heading={hier_map[nid]:.2f}")
            if sem_map.get(nid, 0.0) > 0:
                r.append(f"semantic={sem_map[nid]:.3f}")
            reasons[nid] = r

        # Bounded 1-hop structural expansion from top seeds (CONTAINS / REFERENCES / HAS_FOOTNOTE).
        expanded = []
        seen = set()
        for seed in fused[:expand_seeds]:
            if seed not in seen:
                expanded.append(seed)
                seen.add(seed)
            seed_node = by_id.get(seed)
            if not seed_node:
                continue
            added = 0
            for nb_id, etype in cat.get_neighbors(seed_node["doc_key"], seed):
                if added >= max_expand_per_seed:
                    break
                if nb_id in seen or nb_id not in by_id:
                    continue
                if etype in ("REFERENCES", "HAS_FOOTNOTE", "CONTAINS"):
                    expanded.append(nb_id)
                    seen.add(nb_id)
                    score_map[nb_id] = score_map.get(nb_id, 0.0)
                    reasons[nb_id] = reasons.get(nb_id, []) + [f"structural_expansion:{etype}:{seed}"]
                    added += 1
        # Keep top fused hits first, inserting newly expanded neighbors right after seeds
        # up to `limit`, preserving ranking transparency.
        ordered = expanded[:limit]

    candidates = [
        _format_candidate(by_id[nid], docs_by_key[by_id[nid]["doc_key"]], idx, score_map.get(nid, 0.0), method, reasons.get(nid, []))
        for idx, nid in enumerate(ordered, 1)
    ]
    return {
        "kind": "clause_impact_discovery_not_legal_verdict",
        "method": method,
        "regulation_doc_key": q_node["doc_key"],
        "query_node_id": query_node_id,
        "query_pages": q_node["pages"],
        "query_label": q_node.get("label"),
        "query_text": q_node["text"],
        "candidates": candidates,
    }


def _clean_title(title: str | None) -> str:
    return "" if not title or title == "unknown" else title


def _policy_summary_text(cat: DocumentCatalogue, doc_meta: dict) -> str:
    toc_titles = " ".join((t.get("title") or t.get("label") or "") for t in doc_meta.get("toc", []))
    nodes = cat.get_nodes(doc_keys=[doc_meta["doc_key"]])
    body = " ".join(n["text"] for n in nodes if n["kind"] in ("heading", "clause", "paragraph", "table"))
    return f"{_clean_title(doc_meta.get('title'))}\n{toc_titles}\n{body}"[:20000]


def _policy_heading_text(doc_meta: dict) -> str:
    toc_titles = " ".join((t.get("title") or t.get("label") or "") for t in doc_meta.get("toc", []))
    return _topic_only(f"{_clean_title(doc_meta.get('title'))} {toc_titles}")


def discover_policy_impacts(
    cat: DocumentCatalogue,
    reg_doc_key: str,
    policy_keys: list[str],
    *,
    method: str = "hybrid_graph",
    limit: int = 10,
    query_vecs: dict[str, tuple[float, ...]] | None = None,
    doc_vecs: dict[str, tuple[float, ...]] | None = None,
) -> dict:
    """Rank potentially affected bank policies for an entire regulatory document."""
    if method not in METHODS:
        raise ValueError(f"Unknown method: {method}")
    reg_meta = cat.get_document(reg_doc_key)
    if not reg_meta:
        raise ValueError(f"Regulation not found: {reg_doc_key}")
    reg_nodes = cat.get_nodes(doc_keys=[reg_doc_key])
    reg_toc = " ".join((t.get("title") or "") for t in reg_meta.get("toc", []))
    reg_query = (
        f"{_clean_title(reg_meta.get('title'))} {reg_toc} "
        + " ".join(n["text"] for n in reg_nodes if n["kind"] in ("heading", "clause"))
    )[:6000]

    pol_metas = [cat.get_document(pk) for pk in policy_keys]
    pol_metas = [m for m in pol_metas if m is not None]
    p_ids = [m["doc_key"] for m in pol_metas]
    p_bodies = [_policy_summary_text(cat, m) for m in pol_metas]
    p_heads = [_policy_heading_text(m) for m in pol_metas]

    bm25_scores = list(lexical(reg_query, p_bodies))
    bm25_map = dict(zip(p_ids, bm25_scores))
    bm25_rank = _rank_positive(p_ids, bm25_scores)

    head_scores = list(lexical(reg_query, p_heads))
    head_map = dict(zip(p_ids, head_scores))
    head_rank = _rank_positive(p_ids, head_scores)
    hier_rank, hier_rrf = _rrf_fuse([bm25_rank, head_rank])

    sem_rank: list[str] = []
    sem_map: dict[str, float] = {}
    if method in ("semantic", "hybrid_graph"):
        corpus_docs, corpus_nodes, _, c_ids, _, _ = _build_corpus_cache(cat, p_ids)
        if doc_vecs is None:
            doc_vecs = asyncio.run(_embed_missing(cat, corpus_nodes, corpus_docs))
        if query_vecs is not None and reg_doc_key in query_vecs:
            qv = query_vecs[reg_doc_key]
        else:
            qv = tuple(asyncio.run(LocalModels().embed(["search_query: " + reg_query[:MAX_EMBED_CHARS]]))[0])
        cos_all = _cosine_scores(qv, doc_vecs, c_ids)
        best_by_doc: dict[str, list[float]] = {pk: [] for pk in p_ids}
        for nid, sc in zip(c_ids, cos_all):
            dk = nid.split(":", 1)[0]
            if dk in best_by_doc:
                best_by_doc[dk].append(sc)
        # Aggregate per policy using mean of top-3 matching section cosine similarities (unweighted).
        for pk, vals in best_by_doc.items():
            top3 = sorted(vals, reverse=True)[:3]
            sem_map[pk] = sum(top3) / len(top3) if top3 else 0.0
        sem_rank = _rank_all(p_ids, [sem_map[pk] for pk in p_ids])

    if method == "bm25":
        ordered = bm25_rank[:limit]
        score_map = bm25_map
    elif method == "hierarchy":
        ordered = hier_rank[:limit]
        score_map = hier_rrf
    elif method == "semantic":
        ordered = sem_rank[:limit]
        score_map = sem_map
    else:
        fused, fused_scores = _rrf_fuse([bm25_rank, hier_rank, sem_rank])
        ordered = fused[:limit]
        score_map = fused_scores

    meta_by_id = {m["doc_key"]: m for m in pol_metas}
    candidates = []
    for idx, pk in enumerate(ordered, 1):
        m = meta_by_id[pk]
        r = []
        if bm25_map.get(pk, 0.0) > 0:
            r.append(f"bm25_doc={bm25_map[pk]:.2f}")
        if head_map.get(pk, 0.0) > 0:
            r.append(f"bm25_toc={head_map[pk]:.2f}")
        if sem_map.get(pk, 0.0) > 0:
            r.append(f"sem_top3={sem_map[pk]:.3f}")
        candidates.append({
            "kind": "policy_impact_candidate_not_legal_verdict",
            "rank": idx,
            "score": round(score_map.get(pk, 0.0), 6),
            "method": method,
            "retrieval_reasons": r,
            "doc_key": pk,
            "file": m["file"],
            "institution": m["institution"],
            "institution_source": m["institution_source"],
            "title": m["title"],
            "pages": m["pages"],
            "ocr_ran_pages": len(m["ocr_ran_pages"]),
            "warnings": [w["code"] for w in m["warnings"]],
        })
    return {
        "kind": "policy_impact_discovery_not_legal_verdict",
        "method": method,
        "regulation_doc_key": reg_doc_key,
        "regulation_title": reg_meta["title"],
        "catalogue_size": len(pol_metas),
        "candidates": candidates,
    }
