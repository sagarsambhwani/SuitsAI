"""Phase 31D — Post-fix regression verification across all 18 exposed PDFs (8 31B + 10 31C).

NOT a blind evaluation — all 18 PDFs were already exposed in Phases 30–31C.
Original frozen Phase 31B/31C artifacts and reports remain completely untouched.
Zero generative LLM calls. Zero additional holdout PDFs consumed.
"""
from collections import Counter
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import re
import sys
import time

import pymupdf

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from services.reconstruction import reconstruct_document
from services.reconstruction.viewer import build_viewer

DOCS_DIR = Path("F:/NewWorkspace/VoyagerAI-phase23/downloads/docs")
CACHE_DIR = ROOT / "data" / "phase31d" / "cache"
OUT_JSON = ROOT / "benchmark" / "phase31d" / "regression_results.json"
VIEWER_OUT = ROOT / "data" / "phase31d" / "viewer"

# Exact 8 Phase 31B docs (already exposed in 31A/31B)
DOCS_31B = [
    ("pair1_rule", "0ed790586208.pdf"),
    ("pair1_policy", "6132acb3ef34.pdf"),
    ("pair2_rule", "8ed427e18c04.pdf"),
    ("pair2_policy", "048d4ab70e8f.pdf"),
    ("pair3_rule", "198461dac1f0.pdf"),
    ("pair3_policy", "a237106721d1.pdf"),
    ("scan_pure", "8a36b5164927.pdf"),
    ("scan_hybrid", "958e1a7a4199.pdf"),
]

# Exact 10 Phase 31C docs (already exposed in 31C blind validation)
SEL_31C = json.loads((ROOT / "benchmark/phase31c/SELECTION.json").read_text(encoding="utf-8"))
DOCS_31C = [(d["doc_key"], d["file"]) for d in SEL_31C["documents"]]

RE_TOKEN = re.compile(r"[a-z0-9]+", re.IGNORECASE)
# Fixed \b word-boundary regexes for legal/financial token audit.
LEGAL_PATTERNS = {
    "amounts_currencies": re.compile(
        r"(?:\b(?:rs\.?|inr|rupees?)\s*\d[\d,]*(?:\.\d+)?|\u20b9\s*\d[\d,]*(?:\.\d+)?)",
        re.IGNORECASE,
    ),
    "percentages_decimals": re.compile(r"\b\d+(?:\.\d+)?%|\b\d+\.\d+\b"),
    "deadlines_time_units": re.compile(
        r"\b\d+\s*(?:calendar\s+|working\s+|business\s+)?(?:days?|hours?|months?|years?|weeks?)\b",
        re.IGNORECASE,
    ),
    "dates": re.compile(
        r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b|\b\d{1,2}(?:st|nd|rd|th)?\s+"
        r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[,\s]+\d{4}\b",
        re.IGNORECASE,
    ),
    "negations": re.compile(
        r"\b(?:shall\s+not|must\s+not|cannot|may\s+not|not\s+applicable|prohibited|exempt(?:ed)?)\b",
        re.IGNORECASE,
    ),
    "exceptions_conditions": re.compile(
        r"\b(?:except|unless|provided\s+that|subject\s+to|however|notwithstanding)\b",
        re.IGNORECASE,
    ),
}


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


def token_coverage(pdf_path: Path, canonical: dict):
    doc = pymupdf.open(pdf_path)
    native_pages = [p["page"] for p in canonical["pages_meta"] if p["method"].startswith("native")]
    raw_toks = Counter()
    raw_text_all = []
    for pno in native_pages:
        t = doc[pno - 1].get_text("text") or ""
        raw_text_all.append(t)
        raw_toks.update(RE_TOKEN.findall(t.lower()))
    doc.close()

    raw_total = sum(raw_toks.values())
    if raw_total == 0:
        return None, 0, None, {}

    # Subtract intentionally suppressed repeating margin lines & metadata tables for excl-meta coverage.
    sup_toks = Counter()
    for mt in canonical.get("suppressed_metadata_tables", []):
        sup_toks.update(RE_TOKEN.findall((mt.get("preview") or "").lower()))
    # Also compute exact kept tokens from canonical nodes on native pages.
    recon_toks = Counter()
    recon_text_parts = []
    for n in canonical["nodes"]:
        if any(p in native_pages for p in n["pages"]) and n["method"].startswith("native"):
            recon_text_parts.append(n["text"])
            recon_toks.update(RE_TOKEN.findall(n["text"].lower()))

    kept_raw = sum(min(cnt, recon_toks.get(tok, 0)) for tok, cnt in raw_toks.items())
    cov_raw = round(min(1.0, kept_raw / raw_total), 4)
    missing = sum(max(0, cnt - recon_toks.get(tok, 0)) for tok, cnt in raw_toks.items())

    raw_joined = "\n".join(raw_text_all)
    recon_joined = "\n".join(recon_text_parts)
    legal = {}
    for cat, rx in LEGAL_PATTERNS.items():
        rc = Counter(re.sub(r"\s+", " ", m.group(0).strip().lower()) for m in rx.finditer(raw_joined))
        kc = Counter(re.sub(r"\s+", " ", m.group(0).strip().lower()) for m in rx.finditer(recon_joined))
        rt = sum(rc.values())
        kt = sum(min(v, kc.get(k, 0)) for k, v in rc.items())
        missed_samples = [[k, v - kc.get(k, 0)] for k, v in rc.items() if v > kc.get(k, 0)][:5]
        legal[cat] = {
            "raw": rt, "kept": kt, "missed": rt - kt,
            "rate": round(kt / rt, 4) if rt else None,
            "missed_samples": missed_samples,
        }
    return cov_raw, missing, raw_total, legal


def audit_doc(res: dict):
    c = res["canonical"]
    g = res["graph"]
    md = res["markdown"]
    page_dims = {pm["page"]: (pm["width"], pm["height"]) for pm in c["pages_meta"]}

    missing_in_md = sum(1 for n in c["nodes"] if f"[{n['id']}]" not in md)
    bad_table_in_md = 0
    malformed_tables = 0
    for n in c["nodes"]:
        if n["kind"] == "table":
            if n.get("headers"):
                fh = re.sub(r"\s+", " ", (n["headers"][0] or "")).strip()
                if fh and fh[:25].replace("|", "\\|") not in md:
                    bad_table_in_md += 1
            if not n.get("rows") or n.get("ncols", 0) < 2:
                malformed_tables += 1

    bad_spans = sum(
        1 for sp in res["evidence_spans"]
        if not sp["pages"] or any(not (1 <= p <= c["pages"]) for p in sp["pages"])
    )
    bad_bboxes = 0
    for n in c["nodes"]:
        bb = n.get("bbox")
        if not bb or len(bb) != 4:
            bad_bboxes += 1
            continue
        pw, ph = page_dims[n["pages"][0]]
        if bb[2] < bb[0] or bb[3] < bb[1] or bb[0] < -5 or bb[1] < -5 or bb[2] > pw + 10 or bb[3] > ph + 10:
            bad_bboxes += 1

    g_ids = {n["id"] for n in g["nodes"]}
    dangling = sum(1 for e in g["edges"] if e["from"] not in g_ids or e["to"] not in g_ids)
    inversions = sum(
        1 for e in g["edges"]
        if e["type"] == "CONTINUES_ON" and e.get("to_page", 0) < e.get("from_page", 0)
    )

    # Dup body nodes (exact normalized text >= 40 chars across clause/paragraph)
    seen_body = set()
    dup_body = 0
    for n in c["nodes"]:
        if n["kind"] in ("clause", "paragraph"):
            nt = re.sub(r"\s+", " ", n["text"].strip().lower())
            if len(nt) >= 40:
                if nt in seen_body:
                    dup_body += 1
                else:
                    seen_body.add(nt)

    return {
        "nodes_total": len(c["nodes"]),
        "spans_total": len(res["evidence_spans"]),
        "parity_ok": missing_in_md == 0 and bad_table_in_md == 0,
        "provenance_ok": bad_spans == 0 and bad_bboxes == 0,
        "dangling_edges": dangling,
        "page_order_inversions": inversions,
        "malformed_tables": malformed_tables,
        "dup_body_nodes": dup_body,
    }


def main():
    t0 = time.perf_counter()
    results = []
    viewer_recs = []
    pdf_map = {}

    for suite, docs in [("31B", DOCS_31B), ("31C", DOCS_31C)]:
        for dk, fn in docs:
            pdf_path = DOCS_DIR / fn
            print(f"[{suite}] {dk} ({fn}) ...", flush=True)
            res = reconstruct_document(pdf_path, doc_key=dk, enable_ocr=True, cache_dir=CACHE_DIR)
            c = res["canonical"]
            q = res["quality"]
            aud = audit_doc(res)
            cov_raw, miss, raw_tok_total, legal = token_coverage(pdf_path, c)
            warn_codes = [w["code"] for w in res["warnings"]]

            rec = {
                "suite": suite,
                "doc_key": dk,
                "file": fn,
                "pages": c["pages"],
                "native_pages": q["native_pages"],
                "ocr_ran_pages": len(c["ocr_ran_pages"]),
                "unreadable_pages": len(c["unreadable_pages"]),
                "uncertain_regions": len(c["uncertain_regions"]),
                "cov_raw_native": cov_raw,
                "missing_raw_tokens": miss,
                "suppressed_meta_tables": len(c["suppressed_metadata_tables"]),
                "suppressed_margin_lines": c["suppressed_margin_lines_count"],
                "tables_total": c["node_counts"].get("table", 0),
                "footnotes": c["node_counts"].get("footnote", 0),
                "cross_page": c["edge_counts"].get("CONTINUES_ON", 0),
                "ref_resolved": c["edge_counts"].get("REFERENCES", 0),
                "ref_unresolved": c["unresolved_references_count"],
                "ref_external": c["external_references_count"],
                "warnings": warn_codes,
                "elapsed_seconds": c["elapsed_seconds"],
                "ocr_seconds": c["ocr_seconds"],
                "audit": aud,
                "legal_tokens": legal,
            }
            if dk in ("b02_rbi_fmrd", "b03_rbi_dpss", "b05_pol_comp", "b08_pol_disc"):
                rec["ref_edges_sample"] = [
                    {"ref": e["ref_text"], "from": e["from"], "to": e["to"], "kind": e["ref_kind"]}
                    for e in res["graph"]["edges"] if e["type"] == "REFERENCES"
                ][:10]
                rec["external_refs_sample"] = [
                    {"ref": x["ref_text"], "from": x["from"], "kind": x["ref_kind"]}
                    for x in c["external_references"]
                ][:8]
            if dk == "b07_pol_card":
                md_norm = re.sub(r"\s+", " ", res["markdown"]).lower()
                rec["b07_targeted_checks"] = {
                    "has_01_10_2022_p29": "compounding of interest w.e.f., 01.10.2022" in md_norm,
                    "has_30_days_p29": "communicated with 30 days" in md_norm,
                    "has_25pct_p7_a": "term deposits with 25% margin" in md_norm,
                    "has_25pct_p7_b": "minimum margin of 25%" in md_norm,
                    "count_01_10_2022": len(re.findall(r"01\.10\.2022", md_norm)),
                    "count_25pct": len(re.findall(r"25%", md_norm)),
                    "count_30_days": len(re.findall(r"30\s*days", md_norm)),
                }
            if dk in ("b07_pol_card", "b02_rbi_fmrd", "b09_scan_hr", "scan_hybrid"):
                viewer_recs.append(c)
                pdf_map[dk] = pdf_path
            results.append(rec)

    # Cache hit & invalidation verification on b02_rbi_fmrd (digital, fast)
    b02_path = DOCS_DIR / "4d6aa3b02d5a.pdf"
    r_hit = reconstruct_document(b02_path, doc_key="b02_rbi_fmrd", enable_ocr=True, cache_dir=CACHE_DIR)
    r_inv = reconstruct_document(b02_path, doc_key="b02_rbi_fmrd", enable_ocr=False, cache_dir=CACHE_DIR)

    # Build representative local HTML viewer showing fixed b07, b02, scanned warning on b09, OCR dedup on scan_hybrid
    viewer_html = build_viewer(viewer_recs, pdf_map, out_dir=VIEWER_OUT)

    ws_mb, peak_mb = process_memory_mb()
    # Aggregate legal token stats across 8 digital/hybrid 31C PDFs
    agg_31c = {}
    for cat in LEGAL_PATTERNS:
        r_sum = sum(x["legal_tokens"][cat]["raw"] for x in results if x["suite"] == "31C" and x["legal_tokens"])
        k_sum = sum(x["legal_tokens"][cat]["kept"] for x in results if x["suite"] == "31C" and x["legal_tokens"])
        agg_31c[cat] = {"kept": k_sum, "raw": r_sum, "rate": round(k_sum / r_sum, 4) if r_sum else None}

    out = {
        "phase": "31d_regression_verification",
        "note": "Post-fix regression results on already-exposed 31B (8) + 31C (10) PDFs. NOT blind results.",
        "new_holdouts_consumed": 0,
        "llm_calls": 0,
        "total_wall_seconds": round(time.perf_counter() - t0, 2),
        "rss_mb": ws_mb,
        "peak_rss_mb": peak_mb,
        "cache_check": {
            "exact_repeat_cache_hit": r_hit["cache_hit"],
            "config_change_cache_hit": r_inv["cache_hit"],
            "different_artifact_dir": r_hit["artifact_dir"] != r_inv["artifact_dir"],
        },
        "viewer_html": str(viewer_html),
        "legal_tokens_31c_regression": agg_31c,
        "documents": results,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"DONE wall={out['total_wall_seconds']}s ws={ws_mb}MB peak={peak_mb}MB -> {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()
