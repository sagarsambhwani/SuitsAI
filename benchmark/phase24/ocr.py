"""OCR sampled scans from rejected files and human-annotated external pages."""
import hashlib
import json
from pathlib import Path

import pymupdf
from rapidocr import RapidOCR
from .coverage import manifest, source, contains

SCANS = {
    "011f3": (1, ["Equal Opportunity Policy", "Rights of Persons with Disabilities", "Superannuation"]),
    "2656f": (2, ["Document Version Date", "January 2024", "19.01.2024"]),
    "8a36b": (2, ["7 working days", "one month", "60 days"]),
    "958e1": (20, ["Annexure 18", "Acquisition", "Page 214 of 261"]),
    "d540f": (3, ["Scope and Commitment", "Universal Declaration of Human Rights", "Diversity, Equity and Inclusion"]),
    "9b3ae": (2, ["Computation of Adjusted PAT", "minus 50 per cent", "Section 17"]),
    "b908d": (2, ["Section 35 AC", "conflict of interest", "political party sponsored projects"]),
}


def checked(name, expected):
    raw = (Path("downloads") / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Changed external data")
    return raw


def samples():
    for row in manifest("sources"):
        key = row["id"]
        if key not in SCANS:
            continue
        n, phrases = SCANS[key]
        with pymupdf.open(source(row)) as doc:
            page = doc[n - 1]
            if page.get_text().strip():
                raise ValueError("Expected an image-only page")
            yield key, "scan", phrases, page.get_pixmap(dpi=150).tobytes("png")
    meta = manifest("external")
    pages = json.loads(checked("OmniDocBench.json", meta["annotation_sha256"]))
    lookup = {x["page_info"]["image_path"]: x for x in pages}
    for row in meta["samples"]:
        name = row["file"]
        blocks = [s["text"] for s in lookup[name]["layout_dets"]
                  if s["category_type"] == "text_block" and not s["ignore"]
                  and len(s.get("text", "")) >= 20 and "$" not in s["text"] and "\\" not in s["text"]]
        if len(blocks) != row["count"]:
            raise ValueError("Annotation count changed")
        yield name, row["group"], blocks, checked(name, row["sha256"])


if __name__ == "__main__":
    engine = RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": 3,
                              "EngineConfig.onnxruntime.inter_op_num_threads": 1})
    for key, group, labels, image in samples():
        result = engine(image)
        text = "\n".join(result.txts or [])
        hits = [contains(text, [x]) for x in labels]
        print(json.dumps(dict(id=key, group=group, chars=len(text), hits=hits)), flush=True)
