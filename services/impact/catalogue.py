"""SQLite-backed local document catalogue over services/reconstruction artifacts.

Preserves unknown metadata as 'unknown' / None and never infers legal
applicability solely from filenames or dates. Zero external DB infrastructure.
"""
import json
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = ROOT / "data" / "impact_catalogue.db"

RE_DATE_TEXT = re.compile(
    r"\b(?:date of release|effective date|dated|published on)\s*[:\-]?\s*"
    r"(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4})\b",
    re.IGNORECASE,
)
RE_VERSION_TEXT = re.compile(r"\b(?:version(?:\s+number|\s+no\.?)?|rev\.?)\s*[:\-]?\s*(\d+(?:\.\d+)*)\b", re.IGNORECASE)
# Strict single-line legal-entity header extraction (fail-closed: ambiguous/prose matches remain 'unknown').
RE_RBI_EXACT = re.compile(r"\b(Reserve Bank of India)\b", re.IGNORECASE)
RE_BANK_OF_X = re.compile(r"\b(Bank of [A-Z][a-z]+(?:[ \t]+of[ \t]+[A-Z][a-z]+)?)\b")
RE_UNION_STYLE = re.compile(r"\b([A-Z][a-z]+ Bank of [A-Z][a-z]+)\b")
RE_NAMED_BANK_LTD = re.compile(
    r"\b((?:THE[ \t]+)?[A-Z][A-Za-z&]*(?:[ \t]+[A-Z][A-Za-z&]*){0,2}[ \t]+BANK(?:[ \t]+LIMITED|[ \t]+LTD\.?)?)\b"
)
RE_ORG_BAD_WORDS = re.compile(
    r"\b(?:policy|guidelines|directions|circular|credit|card|customer|protection|compensation|"
    r"transaction|transactions|endeavour|commercial|rural|cooperative|co-operative|member|any|each|every|"
    r"this|that|the bank|our bank|a bank)\b",
    re.IGNORECASE,
)
RE_TITLE_YEAR_VER = re.compile(
    r"\b(?:20\d{2}\s*[-–/]\s*\d{2,4}|20\d{2}|v(?:er(?:sion)?)?\.?\s*\d+(?:\.\d+)*|an\s+inclusive\s+one)\b",
    re.IGNORECASE,
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS documents (
    doc_key TEXT PRIMARY KEY,
    file TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    institution TEXT NOT NULL,
    institution_source TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    title TEXT NOT NULL,
    policy_family TEXT,
    publication_date TEXT,
    effective_date TEXT,
    version TEXT,
    pages INTEGER NOT NULL,
    reconstruction_version TEXT,
    ocr_ran_pages_json TEXT NOT NULL,
    warnings_json TEXT NOT NULL,
    toc_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS nodes (
    node_id TEXT PRIMARY KEY,
    doc_key TEXT NOT NULL REFERENCES documents(doc_key) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    label TEXT,
    title TEXT,
    pages_json TEXT NOT NULL,
    section_path_json TEXT NOT NULL,
    parent_id TEXT,
    bbox_json TEXT,
    method TEXT NOT NULL,
    ocr_confidence REAL,
    is_metadata_header INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL,
    original_text TEXT NOT NULL,
    spans_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nodes_doc_kind ON nodes(doc_key, kind);
CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_key TEXT NOT NULL REFERENCES documents(doc_key) ON DELETE CASCADE,
    src_id TEXT NOT NULL,
    dst_id TEXT NOT NULL,
    edge_type TEXT NOT NULL,
    ref_text TEXT,
    ref_kind TEXT
);
CREATE INDEX IF NOT EXISTS idx_edges_doc_src ON edges(doc_key, src_id);
CREATE INDEX IF NOT EXISTS idx_edges_doc_dst ON edges(doc_key, dst_id);
CREATE TABLE IF NOT EXISTS embeddings (
    node_id TEXT NOT NULL,
    model TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vec_blob BLOB NOT NULL,
    PRIMARY KEY (node_id, model)
);
"""


def _clean_org_candidate(cand: str) -> str | None:
    s = re.sub(r"\s+", " ", cand).strip(" .,:;-–")
    if len(s) < 6 or len(s) > 48:
        return None
    if RE_ORG_BAD_WORDS.search(s):
        return None
    words = s.split()
    if len(words) < 2 or words[0].lower() in ("of", "and", "in", "by", "to", "for", "with", "at"):
        return None
    return s


def _extract_header_metadata(canonical: dict) -> dict:
    """Extract only explicit text-present metadata; leave everything else 'unknown' / None."""
    p1_nodes = [n for n in canonical["nodes"] if 1 in n["pages"] and not n.get("is_metadata_header")]
    # Restrict org detection to title/heading/short cover blocks (first 6 nodes on p.1, <= 180 chars).
    cover_lines = [
        n["text"][:180] for n in p1_nodes[:6]
        if n["kind"] in ("heading", "paragraph", "clause") and len(n["text"]) <= 220
    ]
    cover_text = "\n".join(cover_lines)
    p1_text = " ".join(n["text"] for n in p1_nodes)[:1200]
    first_heading = next(
        (n["title"].strip() for n in canonical["nodes"] if n["kind"] == "heading" and n.get("title")),
        None,
    )
    title = first_heading[:180] if first_heading else "unknown"

    institution = "unknown"
    inst_src = "unknown"
    if RE_RBI_EXACT.search(cover_text):
        institution, inst_src = "Reserve Bank of India", "cover_header"
    else:
        for rx in (RE_UNION_STYLE, RE_BANK_OF_X, RE_NAMED_BANK_LTD):
            for m in rx.finditer(cover_text):
                cleaned = _clean_org_candidate(m.group(1))
                if cleaned:
                    institution, inst_src = cleaned, "cover_header"
                    break
            if institution != "unknown":
                break

    pub_date = None
    eff_date = None
    for m in RE_DATE_TEXT.finditer(p1_text):
        key_word = m.group(0).lower()
        val = m.group(1).strip()
        if "effective" in key_word and eff_date is None:
            eff_date = val
        elif pub_date is None:
            pub_date = val

    m_ver = RE_VERSION_TEXT.search(p1_text)
    version = m_ver.group(1) if m_ver else None

    return {
        "title": title,
        "institution": institution,
        "institution_source": inst_src,
        "publication_date": pub_date,
        "effective_date": eff_date,
        "version": version,
    }


def _normalize_family_title(title: str) -> str:
    if not title or title == "unknown":
        return ""
    s = RE_TITLE_YEAR_VER.sub(" ", title)
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return re.sub(r"\s+", " ", s)


class DocumentCatalogue:
    """Thin SQLite catalogue over canonical reconstruction artifacts."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.executescript(SCHEMA_SQL)
        # Lightweight forward migration for Phase 32A SQLite DBs missing policy_family.
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(documents)").fetchall()}
        if "policy_family" not in cols:
            self.conn.execute("ALTER TABLE documents ADD COLUMN policy_family TEXT")
            self.conn.commit()

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def index_canonical(
        self,
        canonical: dict,
        graph: dict | None = None,
        *,
        doc_type: str = "unknown",
        institution: str | None = None,
        title: str | None = None,
    ) -> dict:
        """Upsert one reconstructed document (and graph edges if provided)."""
        dk = canonical["doc_key"]
        extracted = _extract_header_metadata(canonical)
        inst_val = institution if institution is not None else extracted["institution"]
        inst_src = "caller_metadata" if institution is not None else extracted["institution_source"]
        title_val = title if title is not None else extracted["title"]
        toc = [
            {
                "id": n["id"], "kind": n["kind"], "label": n.get("label"),
                "title": n.get("title"), "page": n["pages"][0], "parent_id": n.get("parent_id"),
            }
            for n in canonical["nodes"]
            if n["kind"] in ("heading", "table") and not n.get("is_metadata_header")
        ]
        rec_ver = (canonical.get("cache_identity") or {}).get("reconstruction_version")

        with self.conn:
            self.conn.execute("DELETE FROM documents WHERE doc_key = ?", (dk,))
            self.conn.execute(
                """
                INSERT INTO documents (
                    doc_key, file, sha256, institution, institution_source, doc_type,
                    title, publication_date, effective_date, version, pages,
                    reconstruction_version, ocr_ran_pages_json, warnings_json, toc_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dk, canonical["file"], canonical["sha256"], inst_val, inst_src, doc_type,
                    title_val, extracted["publication_date"], extracted["effective_date"],
                    extracted["version"], canonical["pages"], rec_ver,
                    json.dumps(canonical.get("ocr_ran_pages", [])),
                    json.dumps(canonical.get("warnings", [])),
                    json.dumps(toc),
                ),
            )
            node_rows = [
                (
                    n["id"], dk, n["kind"], n.get("label"), n.get("title"),
                    json.dumps(n["pages"]), json.dumps(n.get("section_path", [])),
                    n.get("parent_id"), json.dumps(n.get("bbox")), n.get("method", "unknown"),
                    n.get("ocr_confidence"), int(bool(n.get("is_metadata_header"))),
                    n.get("text", ""), n.get("original_text", ""),
                    json.dumps(n.get("spans", [])),
                )
                for n in canonical["nodes"]
            ]
            self.conn.executemany(
                """
                INSERT INTO nodes (
                    node_id, doc_key, kind, label, title, pages_json, section_path_json,
                    parent_id, bbox_json, method, ocr_confidence, is_metadata_header,
                    text, original_text, spans_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                node_rows,
            )
            if graph and graph.get("edges"):
                edge_rows = [
                    (dk, e["from"], e["to"], e["type"], e.get("ref_text"), e.get("ref_kind"))
                    for e in graph["edges"]
                ]
                self.conn.executemany(
                    "INSERT INTO edges (doc_key, src_id, dst_id, edge_type, ref_text, ref_kind) VALUES (?, ?, ?, ?, ?, ?)",
                    edge_rows,
                )
        return self.get_document(dk)

    def index_artifact_dir(self, artifact_dir: str | Path, **kwargs) -> dict:
        d = Path(artifact_dir)
        canonical = json.loads((d / "canonical.json").read_text(encoding="utf-8"))
        gp = d / "graph.json"
        graph = json.loads(gp.read_text(encoding="utf-8")) if gp.exists() else None
        return self.index_canonical(canonical, graph, **kwargs)

    def get_document(self, doc_key: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM documents WHERE doc_key = ?", (doc_key,)).fetchone()
        if not row:
            return None
        return self._doc_row(row)

    def list_documents(self, *, doc_type: str | None = None) -> list[dict]:
        if doc_type:
            rows = self.conn.execute("SELECT * FROM documents WHERE doc_type = ? ORDER BY doc_key", (doc_type,)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM documents ORDER BY doc_key").fetchall()
        return [self._doc_row(r) for r in rows]

    def get_nodes(self, *, doc_keys: list[str] | None = None, include_metadata: bool = False) -> list[dict]:
        where = []
        params = []
        if doc_keys is not None:
            if not doc_keys:
                return []
            placeholders = ",".join("?" for _ in doc_keys)
            where.append(f"doc_key IN ({placeholders})")
            params.extend(doc_keys)
        if not include_metadata:
            where.append("is_metadata_header = 0")
        sql = "SELECT * FROM nodes" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY doc_key, node_id"
        return [self._node_row(r) for r in self.conn.execute(sql, params).fetchall()]

    def get_node(self, node_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM nodes WHERE node_id = ?", (node_id,)).fetchone()
        return self._node_row(row) if row else None

    def refresh_metadata_and_families(self, *, doc_type: str | None = "policy") -> dict[str, list[str]]:
        """Recompute cover-only institution metadata (fail-closed) and group policy versions.

        Never drops older versions and never assumes the newest document is legally applicable.
        """
        docs = self.list_documents(doc_type=doc_type)
        # Re-extract conservative institution metadata for any doc currently tagged text_header.
        with self.conn:
            for d in docs:
                if d["institution_source"] == "text_header":
                    p1_nodes = [
                        n for n in self.get_nodes(doc_keys=[d["doc_key"]])
                        if 1 in n["pages"] and not n.get("is_metadata_header")
                    ]
                    fake_canon = {"nodes": p1_nodes}
                    ext = _extract_header_metadata(fake_canon)
                    self.conn.execute(
                        "UPDATE documents SET institution=?, institution_source=? WHERE doc_key=?",
                        (ext["institution"], ext["institution_source"], d["doc_key"]),
                    )

        # Group versions of the same policy by normalized year/version-stripped title + compatible org.
        docs = self.list_documents(doc_type=doc_type)
        families: dict[str, list[str]] = {}
        assigned: dict[str, str] = {}
        for i, a in enumerate(docs):
            ta = _normalize_family_title(a["title"])
            if len(ta.split()) < 2:
                continue
            ia = a["institution"].lower()
            toc_a = {re.sub(r"\W+", " ", (t.get("title") or "").lower()).strip() for t in a["toc"] if t.get("title")}
            group_members = [a["doc_key"]]
            if a["doc_key"] in assigned:
                continue
            for b in docs[i + 1:]:
                if b["doc_key"] in assigned:
                    continue
                tb = _normalize_family_title(b["title"])
                ib = b["institution"].lower()
                if ta != tb:
                    continue
                # Conflicting known institutions are distinct banks, NEVER merged.
                if ia != "unknown" and ib != "unknown" and ia != ib:
                    continue
                if ia == "unknown" and ib == "unknown":
                    toc_b = {re.sub(r"\W+", " ", (t.get("title") or "").lower()).strip() for t in b["toc"] if t.get("title")}
                    if toc_a and toc_b:
                        jacc = len(toc_a & toc_b) / max(1, len(toc_a | toc_b))
                        if jacc < 0.50:
                            continue
                group_members.append(b["doc_key"])
            if len(group_members) >= 2:
                fam_id = f"family:{ta.replace(' ', '_')[:40]}"
                families[fam_id] = group_members
                for dk in group_members:
                    assigned[dk] = fam_id

        with self.conn:
            for d in docs:
                fam = assigned.get(d["doc_key"])
                self.conn.execute("UPDATE documents SET policy_family=? WHERE doc_key=?", (fam, d["doc_key"]))
        return families

    def get_neighbors(self, doc_key: str, node_id: str) -> list[tuple[str, str]]:
        """1-hop undirected structural neighbors [(neighbor_id, edge_type)]."""
        out = []
        for r in self.conn.execute(
            "SELECT dst_id, edge_type FROM edges WHERE doc_key = ? AND src_id = ?", (doc_key, node_id)
        ):
            if r["dst_id"] != node_id:
                out.append((r["dst_id"], r["edge_type"]))
        for r in self.conn.execute(
            "SELECT src_id, edge_type FROM edges WHERE doc_key = ? AND dst_id = ?", (doc_key, node_id)
        ):
            if r["src_id"] != node_id:
                out.append((r["src_id"], r["edge_type"]))
        return out

    def get_directional_neighbors(self, doc_key: str, node_id: str) -> dict[str, list[str]]:
        """Typed directional neighbors for bounded Phase 32B structural context expansion."""
        res = {"parent": [], "subclauses": [], "referenced": [], "footnotes": []}
        for r in self.conn.execute(
            "SELECT dst_id, edge_type FROM edges WHERE doc_key = ? AND src_id = ?", (doc_key, node_id)
        ):
            et, dst = r["edge_type"], r["dst_id"]
            if dst == node_id:
                continue
            if et == "CONTAINS":
                res["subclauses"].append(dst)
            elif et == "REFERENCES":
                res["referenced"].append(dst)
            elif et == "HAS_FOOTNOTE":
                res["footnotes"].append(dst)
        for r in self.conn.execute(
            "SELECT src_id, edge_type FROM edges WHERE doc_key = ? AND dst_id = ?", (doc_key, node_id)
        ):
            et, src = r["edge_type"], r["src_id"]
            if src == node_id:
                continue
            if et == "CONTAINS":
                res["parent"].append(src)
        return res

    def load_embeddings(self, model: str, node_ids: list[str]) -> dict[str, bytes]:
        if not node_ids:
            return {}
        found = {}
        for i in range(0, len(node_ids), 500):
            chunk = node_ids[i:i + 500]
            ph = ",".join("?" for _ in chunk)
            rows = self.conn.execute(
                f"SELECT node_id, vec_blob FROM embeddings WHERE model = ? AND node_id IN ({ph})",
                [model] + chunk,
            ).fetchall()
            for r in rows:
                found[r["node_id"]] = r["vec_blob"]
        return found

    def save_embeddings(self, model: str, dim: int, items: list[tuple[str, bytes]]) -> None:
        with self.conn:
            self.conn.executemany(
                "INSERT OR REPLACE INTO embeddings (node_id, model, dim, vec_blob) VALUES (?, ?, ?, ?)",
                [(nid, model, dim, blob) for nid, blob in items],
            )

    @staticmethod
    def _doc_row(row: sqlite3.Row) -> dict:
        return {
            "doc_key": row["doc_key"],
            "file": row["file"],
            "sha256": row["sha256"],
            "institution": row["institution"],
            "institution_source": row["institution_source"],
            "doc_type": row["doc_type"],
            "title": row["title"],
            "policy_family": row["policy_family"] if "policy_family" in row.keys() else None,
            "publication_date": row["publication_date"],
            "effective_date": row["effective_date"],
            "version": row["version"],
            "pages": row["pages"],
            "reconstruction_version": row["reconstruction_version"],
            "ocr_ran_pages": json.loads(row["ocr_ran_pages_json"]),
            "warnings": json.loads(row["warnings_json"]),
            "toc": json.loads(row["toc_json"]),
        }

    @staticmethod
    def _node_row(row: sqlite3.Row) -> dict:
        return {
            "id": row["node_id"],
            "doc_key": row["doc_key"],
            "kind": row["kind"],
            "label": row["label"],
            "title": row["title"],
            "pages": json.loads(row["pages_json"]),
            "section_path": json.loads(row["section_path_json"]),
            "parent_id": row["parent_id"],
            "bbox": json.loads(row["bbox_json"]) if row["bbox_json"] else None,
            "method": row["method"],
            "ocr_confidence": row["ocr_confidence"],
            "is_metadata_header": bool(row["is_metadata_header"]),
            "text": row["text"],
            "original_text": row["original_text"],
            "spans": json.loads(row["spans_json"]),
        }
