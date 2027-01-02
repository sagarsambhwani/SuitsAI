"""Deterministic PDF reconstruction engine + selective local RapidOCR.

Promoted from Phase 31B (`benchmark/phase31b/reconstruct.py`) with Phase 31D fixes:
  1. Line-level (not block-level) table-overlap exclusion so prose adjacent to
     tables is preserved with tight per-run bounding boxes.
  2. Separate internal `section` vs `clause` targets and external statutory
     reference detection (`reason='external_reference'`) so external Acts are
     never linked to internal clauses.
  3. Explicit scanned-table warning, repeating OCR margin header/footer
     deduplication (digit-normalized), and background-ready async wrapper.
  4. Content + version + config SHA-256 caching under local `data/`.

Zero generative LLM calls. Zero document-specific rules.
"""
import asyncio
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import time

import pymupdf

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CACHE_DIR = ROOT / "data" / "reconstruction_cache"
RECONSTRUCTION_VERSION = "1.0.0"

DEFAULT_CONFIG = {
    "enable_ocr": True,
    "ocr_dpi": 150,
    "ocr_low_conf": 0.70,
    "table_line_overlap_ratio": 0.60,
    "margin_top_ratio": 0.11,
    "margin_bottom_ratio": 0.89,
    "repeat_min_pages": 3,
}

# Strictly generic structural patterns (no bank names, circular codes, or doc-specific phrases).
RE_PAGE_NUM = re.compile(r"^(?:page\s+\d+\s*(?:of|/)\s*\d+|\d{1,4}\s*[|/]\s*\d{1,4}|\d{1,4})$", re.IGNORECASE)
RE_CLAUSE = re.compile(
    r"^(?:[\u201c\"]\s*)?"
    r"(?P<num>\d{1,3}[A-Z]?\.(?:\d+\.)*\d*|\d{1,3}[A-Z]\.|\d{1,2}\.(?=\s+[A-Z])|\(\d{1,2}[a-z]?\)|\([a-z]\)|[ivx]{1,4}\))",
)
RE_SUBCLAUSE_SPLIT = re.compile(
    r"\n(?=(?:\(\d{1,2}[a-z]?\)|\([a-z]\)|\d{1,3}[A-Z]?(?:\.\d+)*\.\s|[ivx]{1,4}\)\s))"
)
RE_HEADING_PREFIX = re.compile(
    r"^(?:chapter|section|part|schedule|appendix|annexure|annex)\s*[–\-:]?\s*(?:[IVXLC]+|\d+|[A-Z])(?:\(\d+\))?\b",
    re.IGNORECASE,
)
RE_STANDALONE_TABLE_CAPTION = re.compile(
    r"^table\s*[-–:]?\s*(\d{1,2}[A-Z]?)\s*(?:[:.\-–]\s*.{0,90})?$",
    re.IGNORECASE,
)
RE_PROSE_NOT_CAPTION = re.compile(
    r"\b(?:of\s+annex(?:ure)?|as\s+per|refer(?:red)?|shall|must|mandatorily|mentioned\s+in|given\s+in|shown\s+in|set\s+out\s+in)\b",
    re.IGNORECASE,
)
RE_TABLE_NUM = re.compile(r"^table\s*[-–:]?\s*(\d{1,2}[A-Z]?)\b", re.IGNORECASE)
RE_FOOTNOTE_START = re.compile(
    r"^(?:[*†‡]+|\d{1,2}\s+(?:[A-Z][a-z]|http|www\.)|note\s*[:\-–]|source\s*[:\-–])",
    re.IGNORECASE,
)
RE_TERMINAL = re.compile(r"[.?!:;”\"\)]\s*$")
RE_CONT_START = re.compile(
    r"^(?:[a-z(\[]|and\b|or\b|to\b|which\b|where\b|provided\b|however,|further,|accordingly,|in\s+case|explanation\s*:)",
    re.IGNORECASE,
)

# Keep 'section' distinct from 'clause'/'paragraph' so external Act sections never link to numbered clauses.
RE_REF_TARGET = [
    ("paragraph", re.compile(r"\b(?:paragraphs?|paras?)\s+(\d{1,3}[A-Z]?(?:\.\d+)*)\b", re.IGNORECASE)),
    ("clause", re.compile(r"\bclauses?\s+(\d{1,3}[A-Z]?(?:\.\d+)*)\b", re.IGNORECASE)),
    ("section", re.compile(r"\bsections?\s+(\d{1,3}[A-Z]?(?:\.\d+)*)\b", re.IGNORECASE)),
    ("table", re.compile(r"\btable\s*[-–]?\s*(\d{1,2}[A-Z]?)\b", re.IGNORECASE)),
    ("annex", re.compile(r"\b(?:annexure|annex)\s*[-–]?\s*([IVXLC]+(?:\(\d+\))?|\d{1,2}(?:\(\d+\))?|[A-Z](?![a-z]))\b", re.IGNORECASE)),
    ("appendix", re.compile(r"\bappendix\s*[-–]?\s*([IVXLC]+|\d{1,2}|[A-Z](?![a-z]))\b", re.IGNORECASE)),
    ("schedule", re.compile(r"\bschedule\s*[-–]?\s*([IVXLC]+|\d{1,2}|[A-Z](?![a-z]))\b", re.IGNORECASE)),
]

# Generic external statutory context detector (no act names or bank names hardcoded).
RE_EXTERNAL_AFTER = re.compile(
    r"^\s*(?:(?:\([a-z0-9]+\)\s*){0,2})"
    r"(?:read\s+with\s+(?:the\s+)?(?:sections?|clauses?|rules?|regulations?|articles?|sub-?sections?)\s+[\dA-Za-z().,\s\-]{1,40}?)?"
    r"of\s+(?:the\s+)?[A-Z][^.;:\n]{0,80}?\b(?:Act|Code|Rules|Regulations?|Directions?|Bill|Order|Constitution|Guidelines?|Circular)\b",
)
RE_EXTERNAL_ACT_PHRASE = re.compile(
    r"\bof\s+the\s+[^.;:\n]{0,70}?\b(?:act|code|rules|regulations?|bill|constitution)\b",
    re.IGNORECASE,
)
RE_EXTERNAL_BEFORE = re.compile(
    r"\b(?:under|pursuant\s+to|in\s+terms\s+of|as\s+defined\s+in)\s+(?:the\s+)?[A-Z][^.;:\n]{0,60}?\b(?:Act|Code|Rules|Regulations?|Constitution)\b[^.;]{0,25}$",
)
RE_EXTERNAL_READ_WITH = re.compile(
    r"^\s*(?:read\s+with\s+(?:sections?|clauses?)\s+[\dA-Za-z()]+\s+){1,2}of\s+(?:the\s+)?",
    re.IGNORECASE,
)


def normalize_text(s: str) -> str:
    s = s.replace("\uf0b7", "- ").replace("\u2022", "- ").replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    s = re.sub(r"([A-Za-z])-\s+([a-z])", r"\1-\2", s)
    return s.strip()


def norm_label_exact(s: str) -> str:
    """Canonical exact label key (no substring matching)."""
    s = s.replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", " ", s).casefold().strip()
    s = re.sub(r"\s*-\s*", " ", s)
    return s.rstrip(".:;,")


def _margin_line_key(s: str) -> str:
    """Digit-normalized key for repeating header/footer dedup across pages."""
    s = re.sub(r"\s+", " ", s).casefold().strip()
    s = re.sub(r"\bpage\s+\d+\s*(?:of|/)\s*\d+\b", "page # of #", s)
    s = re.sub(r"\b\d+\b", "#", s)
    return s


def bbox_overlaps(a, b, tol=2.0) -> bool:
    return not (a[2] <= b[0] + tol or a[0] >= b[2] - tol or a[3] <= b[1] + tol or a[1] >= b[3] - tol)


def bbox_overlap_ratio(inner, outer) -> float:
    """Fraction of `inner`'s area covered by `outer` (in [0.0, 1.0])."""
    ix0 = max(inner[0], outer[0])
    iy0 = max(inner[1], outer[1])
    ix1 = min(inner[2], outer[2])
    iy1 = min(inner[3], outer[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area = max(1e-6, (inner[2] - inner[0]) * (inner[3] - inner[1]))
    return inter / area


def line_inside_table(line_bbox, table_bboxes, threshold: float) -> bool:
    """True only if an individual line belongs inside a table cell, never merely touching an edge."""
    cx = (line_bbox[0] + line_bbox[2]) / 2.0
    cy = (line_bbox[1] + line_bbox[3]) / 2.0
    for tb in table_bboxes:
        if bbox_overlap_ratio(line_bbox, tb) >= threshold:
            return True
        if (tb[0] + 2.0) <= cx <= (tb[2] - 2.0) and (tb[1] + 2.0) <= cy <= (tb[3] - 2.0):
            return True
    return False


def union_bbox(bboxes):
    return [
        round(min(b[0] for b in bboxes), 1),
        round(min(b[1] for b in bboxes), 1),
        round(max(b[2] for b in bboxes), 1),
        round(max(b[3] for b in bboxes), 1),
    ]


def table_signature(rows) -> str:
    flat = " | ".join(re.sub(r"\s+", " ", (c or "").strip()).casefold() for r in rows for c in r)
    return sha256(flat.encode("utf8")).hexdigest()[:16]


def table_to_md(rows) -> str:
    if not rows:
        return ""
    ncols = max(len(r) for r in rows)
    norm_rows = []
    for r in rows:
        cells = [re.sub(r"\s+", " ", (c or "").replace("\uf0b7", "• ")).strip().replace("|", "\\|") for c in r]
        cells += [""] * (ncols - len(cells))
        norm_rows.append(cells)
    out = [
        "| " + " | ".join(norm_rows[0]) + " |",
        "| " + " | ".join(["---"] * ncols) + " |",
    ]
    for r in norm_rows[1:]:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


def is_standalone_table_caption(flat: str) -> bool:
    return (
        bool(RE_STANDALONE_TABLE_CAPTION.match(flat))
        and len(flat) <= 120
        and not RE_PROSE_NOT_CAPTION.search(flat)
    )


def is_subclause_label(lbl: str) -> bool:
    return bool(lbl) and (lbl.startswith("(") or lbl.endswith(")"))


def is_external_statutory_ref(text: str, start: int, end: int, ref_kind: str) -> bool:
    """Detect references pointing to external Acts/Codes/Rules/Regulations rather than this document."""
    after = text[end:end + 140]
    before = text[max(0, start - 90):start]
    if RE_EXTERNAL_AFTER.search(after) or RE_EXTERNAL_ACT_PHRASE.search(after[:110]):
        return True
    if RE_EXTERNAL_READ_WITH.search(after) and RE_EXTERNAL_ACT_PHRASE.search(text[end:end + 220]):
        return True
    if ref_kind in ("section", "clause") and RE_EXTERNAL_BEFORE.search(before):
        return True
    return False


def resolve_references(nodes):
    """Exact context-aware reference resolution.

    Keeps `section` distinct from `clause`/`paragraph`, flags external statutory
    references as `reason='external_reference'`, and leaves ambiguous links
    unresolved.
    """
    by_kind_key = {}
    for n in nodes:
        lbl = n.get("label")
        title = n.get("title") or ""
        nk_lbl = norm_label_exact(lbl) if lbl else ""
        if nk_lbl:
            if n["kind"] == "table" and nk_lbl.startswith("table "):
                by_kind_key.setdefault(("table", nk_lbl.split(" ", 1)[1]), []).append(n["id"])
            elif n["kind"] == "heading":
                m_sec = re.match(r"^section\s+(\d{1,3}[A-Z]?(?:\.\d+)*)\b", title.strip(), re.IGNORECASE)
                if m_sec:
                    by_kind_key.setdefault(("section", norm_label_exact(m_sec.group(1))), []).append(n["id"])
                elif re.match(r"^\d", nk_lbl):
                    by_kind_key.setdefault(("clause", nk_lbl), []).append(n["id"])
                    by_kind_key.setdefault(("paragraph", nk_lbl), []).append(n["id"])
            elif n["kind"] == "clause":
                by_kind_key.setdefault(("clause", nk_lbl), []).append(n["id"])
                by_kind_key.setdefault(("paragraph", nk_lbl), []).append(n["id"])

        if n["kind"] in ("heading", "clause"):
            m = re.match(
                r"^(annexure|annex|appendix|schedule)\s*[-–:]?\s*([IVXLC]+(?:\(\d+\))?|\d{1,2}(?:\(\d+\))?|[A-Z](?![a-z]))\b",
                title.strip(),
                re.IGNORECASE,
            )
            if m:
                kind_key = "annex" if m.group(1).lower().startswith("annex") else m.group(1).lower()
                id_key = norm_label_exact(m.group(2))
                by_kind_key.setdefault((kind_key, id_key), []).append(n["id"])

    edges = []
    unresolved = []
    external = []
    seen = set()
    for n in nodes:
        if n["kind"] in ("caption",):
            continue
        text = n["text"]
        for ref_kind, rx in RE_REF_TARGET:
            for m in rx.finditer(text):
                raw_ref = m.group(0)
                val = norm_label_exact(m.group(1))
                if ref_kind in ("section", "clause", "paragraph") and is_external_statutory_ref(
                    text, m.start(), m.end(), ref_kind
                ):
                    ext_item = {
                        "from": n["id"], "pages": n["pages"], "ref_text": raw_ref,
                        "ref_kind": ref_kind, "reason": "external_reference", "candidates": [],
                    }
                    external.append(ext_item)
                    unresolved.append(ext_item)
                    continue
                raw_cands = list(dict.fromkeys(by_kind_key.get((ref_kind, val), [])))
                if raw_cands == [n["id"]]:
                    continue
                cands = [tid for tid in raw_cands if tid != n["id"]]
                if len(cands) == 1:
                    key = (n["id"], cands[0], "REFERENCES", ref_kind, val)
                    if key not in seen:
                        seen.add(key)
                        edges.append({
                            "from": n["id"], "to": cands[0], "type": "REFERENCES",
                            "ref_text": raw_ref, "ref_kind": ref_kind, "ref_key": val,
                        })
                elif len(cands) > 1:
                    unresolved.append({
                        "from": n["id"], "pages": n["pages"], "ref_text": raw_ref,
                        "ref_kind": ref_kind, "reason": "ambiguous", "candidates": cands,
                    })
                else:
                    unresolved.append({
                        "from": n["id"], "pages": n["pages"], "ref_text": raw_ref,
                        "ref_kind": ref_kind, "reason": "not_found", "candidates": [],
                    })
    return edges, unresolved, external


def _load_rapidocr():
    from services.extraction.models import build
    ocr_fn, meta = build("rapidocr")
    return ocr_fn, meta


def _group_ocr_lines_to_blocks(ocr_out, page_h, page_w, low_conf: float):
    """Sort OCR spans in reading order and group vertically close lines into paragraph blocks."""
    scale_x = page_w / max(1.0, float(ocr_out["frame"]["width"]))
    scale_y = page_h / max(1.0, float(ocr_out["frame"]["height"]))
    items = []
    for sp in ocr_out["spans"]:
        poly = sp["polygon"]
        xs = [p[0] * scale_x for p in poly]
        ys = [p[1] * scale_y for p in poly]
        bbox = [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)]
        txt = ocr_out["text"][sp["start"]:sp["end"]]
        items.append({
            "text": txt,
            "bbox": bbox,
            "polygon_px": poly,
            "confidence": float(sp["confidence"]),
        })
    items.sort(key=lambda x: (round(x["bbox"][1] / 6) * 6, x["bbox"][0]))
    if not items:
        return []
    blocks = []
    cur = [items[0]]
    for it in items[1:]:
        prev = cur[-1]
        lh = max(6.0, prev["bbox"][3] - prev["bbox"][1])
        gap_y = it["bbox"][1] - prev["bbox"][3]
        if gap_y > lh * 1.15 or it["bbox"][1] < prev["bbox"][1] - 4.0:
            blocks.append(cur)
            cur = [it]
        else:
            cur.append(it)
    blocks.append(cur)

    out = []
    for grp in blocks:
        raw_t = "\n".join(x["text"] for x in grp)
        confs = [x["confidence"] for x in grp]
        out.append({
            "kind": "text",
            "original_text": raw_t,
            "text": normalize_text(raw_t),
            "bbox": union_bbox([x["bbox"] for x in grp]),
            "line_items": [
                {"text": x["text"], "bbox": x["bbox"], "confidence": round(x["confidence"], 4)}
                for x in grp
            ],
            "method": "rapidocr",
            "ocr_confidence": round(sum(confs) / len(confs), 4),
            "ocr_min_confidence": round(min(confs), 4),
            "ocr_line_count": len(grp),
            "is_bold": False,
            "max_size": 0.0,
            "min_size": 0.0,
            "low_conf_lines": [
                {"text": x["text"], "bbox": x["bbox"], "confidence": round(x["confidence"], 4)}
                for x in grp if x["confidence"] < low_conf
            ],
        })
    return out


def deduplicate_ocr_margin_lines(stream, page_heights, *, top_ratio=0.12, bottom_ratio=0.88, min_pages=3):
    """Suppress repeating top/bottom header/footer lines on OCR'd pages without touching body prose."""
    key_pages = {}
    for it in stream:
        if it.get("method") != "rapidocr" or it["kind"] != "text":
            continue
        ph = page_heights[it["page"]]
        for li in it.get("line_items") or []:
            y0, y1 = li["bbox"][1], li["bbox"][3]
            if y1 < ph * top_ratio or y0 > ph * bottom_ratio:
                mk = _margin_line_key(li["text"])
                if len(mk) >= 4:
                    key_pages.setdefault(mk, set()).add(it["page"])
    repeating = {mk for mk, pgs in key_pages.items() if len(pgs) >= min_pages}
    if not repeating:
        return stream, []

    kept = []
    suppressed = []
    for it in stream:
        if it.get("method") != "rapidocr" or it["kind"] != "text" or not it.get("line_items"):
            kept.append(it)
            continue
        ph = page_heights[it["page"]]
        rem_lines = []
        changed = False
        for li in it["line_items"]:
            y0, y1 = li["bbox"][1], li["bbox"][3]
            mk = _margin_line_key(li["text"])
            if (y1 < ph * top_ratio or y0 > ph * bottom_ratio) and mk in repeating:
                suppressed.append({
                    "page": it["page"], "reason": "repeating_ocr_margin_line",
                    "text": li["text"][:120],
                })
                changed = True
            else:
                rem_lines.append(li)
        if not changed:
            kept.append(it)
            continue
        if not rem_lines:
            continue
        raw_t = "\n".join(x["text"] for x in rem_lines)
        confs = [x["confidence"] for x in rem_lines]
        updated = dict(it)
        updated["line_items"] = rem_lines
        updated["original_text"] = raw_t
        updated["text"] = normalize_text(raw_t)
        updated["bbox"] = union_bbox([x["bbox"] for x in rem_lines])
        updated["ocr_confidence"] = round(sum(confs) / len(confs), 4)
        updated["ocr_min_confidence"] = round(min(confs), 4)
        updated["ocr_line_count"] = len(rem_lines)
        kept.append(updated)
    return kept, suppressed


def deduplicate_metadata_tables(stream, page_heights, min_pages=3):
    """Suppress repeating top/bottom metadata tables (>=min_pages) while keeping body tables intact."""
    sig_pages = {}
    for it in stream:
        if it["kind"] != "table":
            continue
        ph = page_heights[it["page"]]
        in_margin = it["bbox"][3] < ph * 0.28 or it["bbox"][1] > ph * 0.78
        if in_margin:
            sig = table_signature(it["rows"])
            sig_pages.setdefault(sig, set()).add(it["page"])
    repeating_sigs = {sig for sig, pgs in sig_pages.items() if len(pgs) >= min_pages}
    kept, suppressed = [], []
    seen_first = set()
    for it in stream:
        if it["kind"] == "table":
            sig = table_signature(it["rows"])
            ph = page_heights[it["page"]]
            in_margin = it["bbox"][3] < ph * 0.28 or it["bbox"][1] > ph * 0.78
            if sig in repeating_sigs and in_margin:
                if sig in seen_first:
                    suppressed.append({
                        "page": it["page"], "kind": "repeating_metadata_table",
                        "bbox": it["bbox"], "signature": sig, "preview": it["text"][:120],
                    })
                    continue
                seen_first.add(sig)
                it["is_metadata_header"] = True
        kept.append(it)
    return kept, suppressed


def cache_identity(pdf_bytes: bytes, config: dict | None = None, version: str = RECONSTRUCTION_VERSION) -> dict:
    """Compute deterministic cache identity from PDF SHA-256, engine version, and parser config."""
    pdf_sha = sha256(pdf_bytes).hexdigest()
    eff_cfg = dict(DEFAULT_CONFIG)
    if config:
        eff_cfg.update(config)
    cfg_json = json.dumps(eff_cfg, sort_keys=True, separators=(",", ":"))
    cfg_sha = sha256(cfg_json.encode("utf8")).hexdigest()
    cache_key = sha256(f"{pdf_sha}:{version}:{cfg_sha}".encode("utf8")).hexdigest()
    return {
        "pdf_sha256": pdf_sha,
        "reconstruction_version": version,
        "config": eff_cfg,
        "config_sha256": cfg_sha,
        "cache_key": cache_key,
    }


def _collect_evidence_spans(canonical: dict) -> list[dict]:
    """Flatten canonical node spans with guaranteed page and bbox provenance."""
    spans = []
    for n in canonical["nodes"]:
        for sp in n["spans"]:
            spans.append({
                "id": sp["id"],
                "node_id": n["id"],
                "node_kind": n["kind"],
                "pages": sp["pages"],
                "bbox": n["bbox"],
                "text": sp["text"],
                "kind": sp["kind"],
                "method": sp["method"],
                "ocr_confidence": sp["ocr_confidence"],
            })
    return spans


def _build_warnings(canonical: dict) -> list[dict]:
    warnings = []
    ocr_pages = canonical["ocr_ran_pages"]
    if ocr_pages:
        ocr_tables = sum(
            1 for n in canonical["nodes"]
            if n["kind"] == "table" and n["method"] in ("rapidocr", "hybrid_native_plus_rapidocr")
        )
        if ocr_tables == 0:
            warnings.append({
                "code": "scanned_tables_not_extracted",
                "severity": "warning",
                "pages": ocr_pages,
                "message": (
                    f"OCR ran on {len(ocr_pages)} page(s), but table structure is not extracted on "
                    "scanned/OCR pages. Numeric grids on those pages require manual or future OCR-table review."
                ),
            })
    if canonical["unreadable_pages"]:
        warnings.append({
            "code": "unreadable_pages",
            "severity": "error",
            "pages": canonical["unreadable_pages"],
            "message": f"{len(canonical['unreadable_pages'])} page(s) could not be read reliably.",
        })
    if canonical["uncertain_regions"]:
        warnings.append({
            "code": "low_ocr_confidence_regions",
            "severity": "warning",
            "count": len(canonical["uncertain_regions"]),
            "pages": sorted({u["page"] for u in canonical["uncertain_regions"]}),
            "message": f"{len(canonical['uncertain_regions'])} OCR region(s) flagged below confidence threshold or empty.",
        })
    ext_count = canonical.get("external_references_count", 0)
    if ext_count:
        warnings.append({
            "code": "external_references_unlinked",
            "severity": "info",
            "count": ext_count,
            "message": f"{ext_count} external statutory reference(s) intentionally left unlinked.",
        })
    return warnings


def _build_quality_report(canonical: dict, cache_hit: bool) -> dict:
    return {
        "schema": 1,
        "doc_key": canonical["doc_key"],
        "file": canonical["file"],
        "sha256": canonical["sha256"],
        "cache_key": canonical["cache_identity"]["cache_key"],
        "reconstruction_version": canonical["cache_identity"]["reconstruction_version"],
        "cache_hit": cache_hit,
        "pages": canonical["pages"],
        "native_pages": sum(1 for p in canonical["pages_meta"] if p["method"].startswith("native")),
        "ocr_needed_pages": canonical["ocr_needed_pages"],
        "ocr_ran_pages": canonical["ocr_ran_pages"],
        "unreadable_pages": canonical["unreadable_pages"],
        "uncertain_regions_count": len(canonical["uncertain_regions"]),
        "node_counts": canonical["node_counts"],
        "edge_counts": canonical["edge_counts"],
        "total_spans": canonical["total_spans"],
        "suppressed_metadata_tables_count": len(canonical["suppressed_metadata_tables"]),
        "suppressed_margin_lines_count": canonical["suppressed_margin_lines_count"],
        "unresolved_references_count": canonical["unresolved_references_count"],
        "external_references_count": canonical.get("external_references_count", 0),
        "warnings": canonical["warnings"],
        "elapsed_seconds": canonical["elapsed_seconds"],
        "ocr_seconds": canonical["ocr_seconds"],
        "llm_calls": 0,
    }


def _emit_markdown(canonical: dict) -> str:
    md = [
        f"# {canonical['file']} (`{canonical['doc_key']}`, SHA-256 `{canonical['sha256'][:12]}`)",
        f"*Pages: {canonical['pages']} | OCR pages run: {len(canonical['ocr_ran_pages'])} | "
        f"Unreadable: {len(canonical['unreadable_pages'])} | Unresolved refs: {canonical['unresolved_references_count']} | "
        f"Reconstruction v{canonical['cache_identity']['reconstruction_version']}*\n",
    ]
    for w in canonical.get("warnings", []):
        if w["severity"] in ("warning", "error"):
            md.append(f"> **Warning (`{w['code']}`):** {w['message']}\n")
    for n in canonical["nodes"]:
        pstr = f"p.{n['pages'][0]}" if len(n["pages"]) == 1 else f"p.{n['pages'][0]}–{n['pages'][-1]}"
        badge = f" `[OCR {n['ocr_confidence']:.2f}]`" if n["method"] == "rapidocr" and n["ocr_confidence"] is not None else ""
        meta_tag = " `[metadata]`" if n.get("is_metadata_header") else ""
        if n["kind"] == "heading":
            md.append(f"\n## [{n['id']}] {n['text']} ({pstr}){badge}\n")
        elif n["kind"] == "table":
            md.append(f"\n### [{n['id']}] {n['title']} ({pstr}){meta_tag}\n\n{n['text']}\n")
        elif n["kind"] == "clause":
            md.append(f"\n**[{n['id']}] {n['label']} ({pstr}){badge}:** {n['text']}\n")
        elif n["kind"] == "footnote":
            md.append(f"\n> **Footnote [{n['id']}] ({pstr}):** {n['text']}\n")
        elif n["kind"] == "caption":
            md.append(f"\n*[{n['id']}] {n['text']} ({pstr})*\n")
        else:
            md.append(f"\n[{n['id']}] ({pstr}){badge} {n['text']}\n")
    return "\n".join(md)


def _flush_text_run(run_lines, *, pno, method, all_sizes):
    if not run_lines:
        return None
    raw_lines = [rl["text"] for rl in run_lines]
    orig_t = "\n".join(raw_lines)
    norm_t = normalize_text(orig_t)
    if not norm_t:
        return None
    max_sz = max(rl["max_size"] for rl in run_lines)
    min_sz = min(rl["min_size"] for rl in run_lines)
    bold_chars = sum(rl["bold_chars"] for rl in run_lines)
    total_chars = sum(rl["total_chars"] for rl in run_lines)
    all_sizes.append(max_sz)
    return {
        "kind": "text",
        "page": pno,
        "bbox": union_bbox([rl["bbox"] for rl in run_lines]),
        "original_text": orig_t,
        "text": norm_t,
        "method": method,
        "ocr_confidence": None,
        "is_bold": total_chars > 0 and (bold_chars / total_chars) >= 0.7,
        "max_size": round(max_sz, 1),
        "min_size": round(min_sz, 1),
    }


def _reconstruct_core(raw: bytes, filename: str, key: str, cid: dict) -> tuple[dict, dict, str]:
    t0 = time.perf_counter()
    cfg = cid["config"]
    enable_ocr = bool(cfg["enable_ocr"])
    low_conf = float(cfg["ocr_low_conf"])
    tbl_thresh = float(cfg["table_line_overlap_ratio"])
    top_ratio = float(cfg["margin_top_ratio"])
    bottom_ratio = float(cfg["margin_bottom_ratio"])
    min_repeat_pages = int(cfg["repeat_min_pages"])

    doc = pymupdf.open(stream=raw, filetype="pdf")
    page_heights = {i + 1: pg.rect.height for i, pg in enumerate(doc)}

    # Pass 1: detect repeating top/bottom header/footer text lines on native pages.
    repeat_lines = Counter()
    for pg in doc:
        ph = pg.rect.height
        seen = set()
        for b in pg.get_text("blocks"):
            if b[6] != 0:
                continue
            if b[3] < ph * top_ratio or b[1] > ph * bottom_ratio:
                for line in b[4].splitlines():
                    lt = re.sub(r"\s+", " ", line).strip()
                    if lt and lt not in seen:
                        repeat_lines[lt] += 1
                        seen.add(lt)

    ocr_fn = None
    ocr_meta = None
    stream = []
    pages_meta = []
    suppressed_lines = []
    uncertain_regions = []
    all_sizes = []
    ocr_seconds = 0.0

    for pno, pg in enumerate(doc, 1):
        ph, pw = pg.rect.height, pg.rect.width
        page_area = max(1.0, ph * pw)
        imgs = pg.get_images(full=True)
        img_rects = [r for info in imgs for r in pg.get_image_rects(info[0])]
        img_area = sum(max(0.0, r.width * r.height) for r in img_rects)
        raw_txt = pg.get_text("text") or ""
        nonws = len(re.sub(r"\s+", "", raw_txt))
        mid_garble = len(re.findall(r"\b[A-Za-z]\s+[a-z]{3,}\b", raw_txt))
        page_ocr_needed = (nonws < 80 and len(imgs) > 0) or (img_area / page_area > 0.55 and nonws < 200)

        page_items = []
        page_method = "native"
        page_ocr_conf = None
        page_ocr_error = None
        page_ocr_ran = False
        unreadable_flag = False

        if page_ocr_needed and enable_ocr:
            try:
                if ocr_fn is None:
                    ocr_fn, ocr_meta = _load_rapidocr()
                ot0 = time.perf_counter()
                ocr_out = ocr_fn(doc, pno)
                ocr_seconds += time.perf_counter() - ot0
                page_ocr_ran = True
                page_method = "rapidocr"
                blocks = _group_ocr_lines_to_blocks(ocr_out, ph, pw, low_conf)
                confs = [s["confidence"] for s in ocr_out["spans"]]
                page_ocr_conf = round(sum(confs) / len(confs), 4) if confs else 0.0
                if not blocks:
                    unreadable_flag = True
                    uncertain_regions.append({
                        "page": pno, "reason": "ocr_empty_output",
                        "bbox": [0, 0, round(pw, 1), round(ph, 1)],
                    })
                for blk in blocks:
                    blk["page"] = pno
                    for lc in blk["low_conf_lines"]:
                        uncertain_regions.append({
                            "page": pno, "reason": "low_ocr_confidence",
                            "confidence": lc["confidence"], "bbox": lc["bbox"], "text": lc["text"][:120],
                        })
                    page_items.append(blk)
            except Exception as exc:
                page_ocr_error = f"{type(exc).__name__}: {str(exc)[:120]}"
                unreadable_flag = True
                uncertain_regions.append({
                    "page": pno, "reason": "ocr_failed",
                    "error": page_ocr_error, "bbox": [0, 0, round(pw, 1), round(ph, 1)],
                })
        elif page_ocr_needed and not enable_ocr:
            page_method = "ocr_needed_disabled"
            unreadable_flag = True
            uncertain_regions.append({
                "page": pno, "reason": "ocr_disabled",
                "bbox": [0, 0, round(pw, 1), round(ph, 1)],
            })
        else:
            # Native extraction: tables FIRST, then line-level non-table text extraction.
            found_tables = pg.find_tables().tables if hasattr(pg, "find_tables") else []
            tbl_bboxes = []
            for t in found_tables:
                ext = t.extract()
                if not ext or len(ext) < 2 or max(len(r) for r in ext) < 2:
                    continue
                tbl_bboxes.append(t.bbox)
                clean_rows = [[normalize_text(c or "") for c in r] for r in ext]
                raw_rows = [[c or "" for c in r] for r in ext]
                md_tbl = table_to_md(clean_rows)
                page_items.append({
                    "kind": "table", "page": pno,
                    "bbox": [round(x, 1) for x in t.bbox],
                    "rows": clean_rows,
                    "raw_rows": raw_rows,
                    "headers": clean_rows[0] if clean_rows else [],
                    "nrows": len(clean_rows),
                    "ncols": max(len(r) for r in clean_rows),
                    "original_text": table_to_md(raw_rows),
                    "text": md_tbl,
                    "method": "native_table",
                    "ocr_confidence": None,
                    "is_bold": False, "max_size": 0.0, "min_size": 0.0,
                })

            d = pg.get_text("dict")
            native_bboxes = list(tbl_bboxes)
            for blk in d.get("blocks", []):
                if blk.get("type") != 0:
                    continue
                run_lines = []
                for ln in blk.get("lines", []):
                    lt = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                    if not lt:
                        continue
                    ln_bbox = ln["bbox"]
                    # Blocker 1 fix: filter individual lines inside table cells, NEVER drop adjacent prose whole.
                    if tbl_bboxes and line_inside_table(ln_bbox, tbl_bboxes, tbl_thresh):
                        if run_lines:
                            flushed = _flush_text_run(run_lines, pno=pno, method="native_text", all_sizes=all_sizes)
                            if flushed:
                                page_items.append(flushed)
                                native_bboxes.append(flushed["bbox"])
                            run_lines = []
                        continue
                    flat_ln = re.sub(r"\s+", " ", lt).strip()
                    y0, y1 = ln_bbox[1], ln_bbox[3]
                    if RE_PAGE_NUM.fullmatch(flat_ln) and (y1 < ph * (top_ratio + 0.01) or y0 > ph * (bottom_ratio - 0.01)):
                        suppressed_lines.append({"page": pno, "reason": "page_number", "text": flat_ln})
                        continue
                    if (y1 < ph * top_ratio or y0 > ph * bottom_ratio) and repeat_lines.get(flat_ln, 0) >= min_repeat_pages:
                        suppressed_lines.append({"page": pno, "reason": "repeating_margin_line", "text": flat_ln})
                        continue
                    max_sz, min_sz, bold_chars, total_chars = 0.0, 999.0, 0, 0
                    for sp in ln.get("spans", []):
                        sz = float(sp.get("size", 0.0))
                        t_sp = sp.get("text", "").strip()
                        if t_sp:
                            max_sz = max(max_sz, sz)
                            min_sz = min(min_sz, sz)
                            total_chars += len(t_sp)
                            if sp.get("flags", 0) & 16 or "Bold" in sp.get("font", ""):
                                bold_chars += len(t_sp)
                    run_lines.append({
                        "text": lt,
                        "bbox": ln_bbox,
                        "max_size": max_sz,
                        "min_size": min_sz if min_sz < 999.0 else max_sz,
                        "bold_chars": bold_chars,
                        "total_chars": total_chars,
                    })
                if run_lines:
                    flushed = _flush_text_run(run_lines, pno=pno, method="native_text", all_sizes=all_sizes)
                    if flushed:
                        page_items.append(flushed)
                        native_bboxes.append(flushed["bbox"])

            # Selective region OCR: ONLY if a large image region (>=15% of page) has NO native text inside it.
            if enable_ocr and img_rects:
                empty_large_imgs = [
                    r for r in img_rects
                    if (r.width * r.height) / page_area >= 0.15
                    and not any(bbox_overlaps([r.x0, r.y0, r.x1, r.y1], nb, tol=-2.0) for nb in native_bboxes)
                ]
                if empty_large_imgs:
                    try:
                        if ocr_fn is None:
                            ocr_fn, ocr_meta = _load_rapidocr()
                        ot0 = time.perf_counter()
                        ocr_out = ocr_fn(doc, pno)
                        ocr_seconds += time.perf_counter() - ot0
                        page_ocr_ran = True
                        region_blocks = _group_ocr_lines_to_blocks(ocr_out, ph, pw, low_conf)
                        added_region = 0
                        for rb in region_blocks:
                            cx = (rb["bbox"][0] + rb["bbox"][2]) / 2
                            cy = (rb["bbox"][1] + rb["bbox"][3]) / 2
                            in_empty_img = any(ir.x0 <= cx <= ir.x1 and ir.y0 <= cy <= ir.y1 for ir in empty_large_imgs)
                            overlaps_native = any(bbox_overlaps(rb["bbox"], nb, tol=1.0) for nb in native_bboxes)
                            if in_empty_img and not overlaps_native:
                                rb["page"] = pno
                                page_items.append(rb)
                                added_region += 1
                                for lc in rb["low_conf_lines"]:
                                    uncertain_regions.append({
                                        "page": pno, "reason": "low_ocr_confidence",
                                        "confidence": lc["confidence"], "bbox": lc["bbox"], "text": lc["text"][:120],
                                    })
                        if added_region:
                            page_method = "hybrid_native_plus_rapidocr"
                    except Exception as exc:
                        page_ocr_error = f"{type(exc).__name__}: {str(exc)[:120]}"

        page_items.sort(key=lambda x: (round(x["bbox"][1] / 6) * 6, x["bbox"][0]))
        stream.extend(page_items)
        pages_meta.append({
            "page": pno,
            "width": round(pw, 1),
            "height": round(ph, 1),
            "raw_native_nonws": nonws,
            "images": len(imgs),
            "image_area_ratio": round(img_area / page_area, 3),
            "garble_hits": mid_garble,
            "ocr_needed": page_ocr_needed,
            "ocr_ran": page_ocr_ran,
            "ocr_confidence": page_ocr_conf,
            "ocr_error": page_ocr_error,
            "unreadable": unreadable_flag,
            "method": page_method,
            "items_count": len(page_items),
        })

    body_size = sorted(all_sizes)[len(all_sizes) // 2] if all_sizes else 11.0

    # Blocker 3 fix: deduplicate repeating OCR margin headers/footers across OCR'd pages.
    stream, suppressed_ocr_lines = deduplicate_ocr_margin_lines(
        stream, page_heights, top_ratio=top_ratio + 0.01, bottom_ratio=bottom_ratio - 0.01, min_pages=min_repeat_pages
    )
    suppressed_lines.extend(suppressed_ocr_lines)

    # Deduplicate repeating margin metadata tables (never substantive body clauses).
    stream, suppressed_metadata = deduplicate_metadata_tables(stream, page_heights, min_pages=min_repeat_pages)

    # Expand multi-clause blocks into sub-clause starts cleanly.
    expanded = []
    for it in stream:
        if it["kind"] == "table":
            expanded.append(it)
            continue
        parts = RE_SUBCLAUSE_SPLIT.split(it["text"])
        orig_parts = RE_SUBCLAUSE_SPLIT.split(it["original_text"])
        if len(parts) == len(orig_parts) and len(parts) > 1:
            for p_norm, p_orig in zip(parts, orig_parts):
                p_norm = p_norm.strip()
                if p_norm:
                    expanded.append(dict(it, text=p_norm, original_text=p_orig.strip()))
        elif len(parts) > 1:
            for p_norm in parts:
                p_norm = p_norm.strip()
                if p_norm:
                    expanded.append(dict(it, text=p_norm, original_text=p_norm))
        else:
            expanded.append(it)

    # Build hierarchical nodes + footnotes + tables + cross-page continuations.
    nodes = []
    edges = []
    section_stack = []
    active_parent_clause = None
    last_clause_idx = None
    pending_caption = None
    node_seq = span_seq = table_seq = 0

    def add_node(kind, title, text, orig_text, page, label=None, rows=None, headers=None, bbox=None,
                 method="native_text", ocr_conf=None, parent_override=None, is_meta=False):
        nonlocal node_seq
        node_seq += 1
        nid = f"{key}:N{node_seq:03d}"
        parent_id = parent_override or (section_stack[-1][1] if section_stack else None)
        node = {
            "id": nid, "kind": kind, "label": label, "title": title,
            "pages": [page], "text": text, "original_text": orig_text,
            "section_path": [s[1] for s in section_stack],
            "parent_id": parent_id, "bbox": bbox,
            "method": method, "ocr_confidence": ocr_conf,
            "is_metadata_header": is_meta,
            "spans": [],
        }
        if rows is not None:
            node["rows"] = rows
            node["headers"] = headers or (rows[0] if rows else [])
            node["nrows"] = len(rows)
            node["ncols"] = max((len(r) for r in rows), default=0)
        nodes.append(node)
        if parent_id:
            edges.append({"from": parent_id, "to": nid, "type": "CONTAINS"})
        return len(nodes) - 1

    for it in expanded:
        pno = it["page"]
        ph = page_heights[pno]
        if it["kind"] == "table":
            table_seq += 1
            tnum = None
            title = f"Table-{table_seq}"
            if pending_caption and pno in (pending_caption[0], pending_caption[0] + 1):
                m = RE_TABLE_NUM.search(pending_caption[1])
                if m:
                    tnum = m.group(1)
                    title = pending_caption[1][:120]
            pending_caption = None
            lbl = f"Table {tnum}" if tnum else f"Table-{table_seq}"
            add_node("table", title, it["text"], it["original_text"], pno,
                     label=lbl, rows=it["rows"], headers=it["headers"], bbox=it["bbox"],
                     method=it["method"], ocr_conf=it["ocr_confidence"],
                     is_meta=bool(it.get("is_metadata_header")))
            last_clause_idx = None
            continue

        txt = it["text"]
        orig_txt = it["original_text"]
        flat = re.sub(r"\s+", " ", txt).strip()

        if (
            it["method"] == "native_text"
            and it["bbox"][1] > ph * 0.80
            and RE_FOOTNOTE_START.match(flat)
            and (it["min_size"] < body_size - 0.8 or flat.startswith(("*", "†", "‡")) or flat.lower().startswith("note:"))
        ):
            idx = add_node("footnote", flat[:100], flat, orig_txt, pno,
                           label=flat.split()[0][:10], bbox=it["bbox"],
                           method=it["method"], ocr_conf=it["ocr_confidence"])
            for prev_n in reversed(nodes[:idx]):
                if pno in prev_n["pages"] and prev_n["kind"] in ("clause", "table", "paragraph"):
                    edges.append({"from": prev_n["id"], "to": nodes[idx]["id"], "type": "HAS_FOOTNOTE", "page": pno})
                    break
            continue

        if is_standalone_table_caption(flat):
            pending_caption = (pno, flat)
            lbl = f"Table {RE_TABLE_NUM.search(flat).group(1)}"
            add_node("caption", flat[:120], flat, orig_txt, pno, label=lbl, bbox=it["bbox"],
                     method=it["method"], ocr_conf=it["ocr_confidence"])
            last_clause_idx = None
            continue

        if pending_caption and len(flat) > 60:
            pending_caption = None

        mc = RE_CLAUSE.match(flat)
        if mc:
            lbl = mc.group("num").rstrip(".").strip()
            is_sub = is_subclause_label(lbl)
            if len(flat) < 140 and (it["is_bold"] or flat.endswith(":")) and not is_sub:
                idx = add_node("heading", flat[:140], flat, orig_txt, pno, label=lbl, bbox=it["bbox"],
                               method=it["method"], ocr_conf=it["ocr_confidence"])
                section_stack = [s for s in section_stack if s[0] < 2]
                section_stack.append((2, nodes[idx]["id"]))
                active_parent_clause = None
                last_clause_idx = None
            elif is_sub and active_parent_clause is not None:
                parent_id, parent_lbl = active_parent_clause
                full_lbl = f"{parent_lbl}{lbl}" if parent_lbl else lbl
                idx = add_node("clause", f"{full_lbl}: {flat[:100]}", flat, orig_txt, pno,
                               label=full_lbl, bbox=it["bbox"], method=it["method"],
                               ocr_conf=it["ocr_confidence"], parent_override=parent_id)
                last_clause_idx = idx
            else:
                idx = add_node("clause", f"{lbl}: {flat[:100]}", flat, orig_txt, pno,
                               label=lbl, bbox=it["bbox"], method=it["method"], ocr_conf=it["ocr_confidence"])
                if not is_sub:
                    active_parent_clause = (nodes[idx]["id"], lbl)
                last_clause_idx = idx
            continue

        is_major = (
            RE_HEADING_PREFIX.match(flat) and len(flat) < 150
        ) or (
            it["is_bold"] and len(flat) < 110 and not flat.endswith(".")
        ) or (
            it["max_size"] > 0 and it["max_size"] >= body_size + 2.0 and len(flat) < 120
        )
        if is_major:
            lvl = 1 if (it["max_size"] >= body_size + 2.0 or RE_HEADING_PREFIX.match(flat)) else 2
            section_stack = [s for s in section_stack if s[0] < lvl]
            idx = add_node("heading", flat[:140], flat, orig_txt, pno, label=flat[:40], bbox=it["bbox"],
                           method=it["method"], ocr_conf=it["ocr_confidence"])
            section_stack.append((lvl, nodes[idx]["id"]))
            active_parent_clause = None
            last_clause_idx = None
            continue

        if last_clause_idx is not None:
            prev = nodes[last_clause_idx]
            prev_page = prev["pages"][-1]
            same_or_next = pno in (prev_page, prev_page + 1)
            prev_incomplete = not RE_TERMINAL.search(prev["text"])
            if same_or_next and (prev_incomplete or RE_CONT_START.match(flat)):
                if pno not in prev["pages"]:
                    prev["pages"].append(pno)
                    edges.append({"from": prev["id"], "to": prev["id"], "type": "CONTINUES_ON",
                                  "from_page": prev_page, "to_page": pno})
                prev["text"] = prev["text"] + " " + flat
                prev["original_text"] = prev["original_text"] + "\n" + orig_txt
                if it["method"] == "rapidocr" and prev["method"] != "rapidocr":
                    prev["method"] = "hybrid_native_plus_rapidocr"
                continue

        last_clause_idx = add_node("paragraph", flat[:100], flat, orig_txt, pno, bbox=it["bbox"],
                                   method=it["method"], ocr_conf=it["ocr_confidence"])

    for n in nodes:
        if n["kind"] == "table":
            span_seq += 1
            n["spans"].append({
                "id": f"{key}:S{span_seq:03d}", "pages": n["pages"],
                "text": n["text"], "original_text": n["original_text"],
                "kind": "table", "method": n["method"], "ocr_confidence": n["ocr_confidence"],
            })
        else:
            sents = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(“\"\(])", n["text"])
            merged = []
            for s in sents:
                s = s.strip()
                if not s:
                    continue
                if merged and re.search(r"(?:Rs|No|e\.g|i\.e|viz|Sec|Mr|Mrs|Dr|etc)\.$", merged[-1], re.I):
                    merged[-1] += " " + s
                else:
                    merged.append(s)
            for s in (merged or [n["text"]]):
                span_seq += 1
                n["spans"].append({
                    "id": f"{key}:S{span_seq:03d}", "pages": n["pages"],
                    "text": s, "kind": "sentence",
                    "method": n["method"], "ocr_confidence": n["ocr_confidence"],
                })

    ref_edges, unresolved_refs, external_refs = resolve_references(nodes)
    edges.extend(ref_edges)
    elapsed = round(time.perf_counter() - t0, 3)

    canonical = {
        "schema": 3,
        "doc_key": key,
        "file": filename,
        "sha256": cid["pdf_sha256"],
        "cache_identity": cid,
        "pages": len(doc),
        "ocr_engine": ocr_meta,
        "ocr_needed_pages": [p["page"] for p in pages_meta if p["ocr_needed"]],
        "ocr_ran_pages": [p["page"] for p in pages_meta if p["ocr_ran"]],
        "unreadable_pages": [p["page"] for p in pages_meta if p["unreadable"]],
        "uncertain_regions": uncertain_regions,
        "suppressed_metadata_tables": suppressed_metadata,
        "suppressed_margin_lines_count": len(suppressed_lines),
        "suppressed_margin_lines_sample": suppressed_lines[:20],
        "node_counts": dict(Counter(n["kind"] for n in nodes)),
        "edge_counts": dict(Counter(e["type"] for e in edges)),
        "unresolved_references_count": len(unresolved_refs),
        "unresolved_references": unresolved_refs,
        "external_references_count": len(external_refs),
        "external_references": external_refs,
        "total_spans": span_seq,
        "elapsed_seconds": elapsed,
        "ocr_seconds": round(ocr_seconds, 3),
        "pages_meta": pages_meta,
        "nodes": nodes,
    }
    canonical["warnings"] = _build_warnings(canonical)

    graph = {
        "schema": 3,
        "doc_key": key,
        "sha256": cid["pdf_sha256"],
        "nodes": [
            {
                "id": n["id"], "kind": n["kind"], "label": n["label"],
                "title": n["title"], "pages": n["pages"], "parent_id": n["parent_id"],
                "method": n["method"],
            }
            for n in nodes
        ],
        "edges": edges,
        "unresolved_references": unresolved_refs,
        "external_references": external_refs,
        "edge_counts": canonical["edge_counts"],
    }
    markdown = _emit_markdown(canonical)
    doc.close()
    return canonical, graph, markdown


def reconstruct_document(
    pdf_path: str | Path,
    *,
    doc_key: str | None = None,
    enable_ocr: bool = True,
    config: dict | None = None,
    cache_dir: str | Path | None = None,
    force: bool = False,
) -> dict:
    """Reconstruct a PDF into canonical JSON, Markdown, graph, evidence spans, quality, and warnings.

    Cached by SHA-256(pdf_bytes) + RECONSTRUCTION_VERSION + SHA-256(effective config).
    Zero generative LLM calls.
    """
    path = Path(pdf_path)
    raw = path.read_bytes()
    eff_cfg = dict(DEFAULT_CONFIG)
    eff_cfg["enable_ocr"] = bool(enable_ocr)
    if config:
        eff_cfg.update(config)
    cid = cache_identity(raw, eff_cfg, RECONSTRUCTION_VERSION)
    key = doc_key or f"doc-{cid['pdf_sha256'][:8]}"

    root_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
    artifact_dir = root_dir / f"{cid['pdf_sha256'][:16]}-{cid['cache_key'][:12]}"
    canonical_path = artifact_dir / "canonical.json"
    md_path = artifact_dir / "document.md"
    graph_path = artifact_dir / "graph.json"
    quality_path = artifact_dir / "quality.json"

    cache_hit = False
    if (
        not force
        and canonical_path.exists()
        and md_path.exists()
        and graph_path.exists()
        and quality_path.exists()
    ):
        canonical = json.loads(canonical_path.read_text(encoding="utf8"))
        stored_cid = canonical.get("cache_identity", {})
        if stored_cid.get("cache_key") == cid["cache_key"]:
            markdown = md_path.read_text(encoding="utf8")
            graph = json.loads(graph_path.read_text(encoding="utf8"))
            cache_hit = True

    if not cache_hit:
        artifact_dir.mkdir(parents=True, exist_ok=True)
        canonical, graph, markdown = _reconstruct_core(raw, path.name, key, cid)
        quality = _build_quality_report(canonical, cache_hit=False)
        canonical_path.write_text(json.dumps(canonical, indent=2), encoding="utf8")
        md_path.write_text(markdown, encoding="utf8")
        graph_path.write_text(json.dumps(graph, indent=2), encoding="utf8")
        quality_path.write_text(json.dumps(quality, indent=2), encoding="utf8")
    else:
        quality = _build_quality_report(canonical, cache_hit=True)

    return {
        "canonical": canonical,
        "markdown": markdown,
        "graph": graph,
        "evidence_spans": _collect_evidence_spans(canonical),
        "quality": quality,
        "warnings": canonical["warnings"],
        "unresolved_regions": canonical["uncertain_regions"],
        "artifact_dir": str(artifact_dir),
        "cache_hit": cache_hit,
    }


async def reconstruct_document_async(pdf_path: str | Path, **kwargs) -> dict:
    """Background-thread wrapper so CPU OCR never blocks an async event loop."""
    return await asyncio.to_thread(reconstruct_document, pdf_path, **kwargs)
