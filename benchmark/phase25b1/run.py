"""Replay only the frozen OCR path. Keep page text in the ignored run folder."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import pymupdf
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from services.extraction import extract_pdf
from services.extraction.models import DPI

HERE = Path(__file__).parent
DATA = Path("downloads")


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return sha256(data).hexdigest()


def wrap(image, dpi):
    stream = BytesIO()
    photo = ImageReader(BytesIO(image))
    width, height = (n * 72 / dpi for n in photo.getSize())
    document = Canvas(stream, pagesize=(width, height), invariant=True)
    document.drawImage(photo, 0, 0, width=width, height=height)
    document.showPage()
    document.save()
    return stream.getvalue()


def sources():
    files = read(HERE / "sources.json")
    for name, src in files.items():
        if digest((DATA / name).read_bytes()) != src["sha256"]:
            raise ValueError(f"Changed input {name}")
    return files


def receipts():
    from pyarrow.parquet import ParquetFile

    table = ParquetFile(DATA / "receipts.parquet")
    keys = table.read(columns=["key"]).column(0).to_pylist()
    assert len(set(keys)) == len(keys) == 361
    keep = set(sorted(keys, key=lambda k: digest(k.encode()))[:24])
    for batch in table.iter_batches(batch_size=8, use_threads=False):
        for r in batch.to_pylist():
            if r["key"] in keep:
                yield r


def prepare():
    files = sources()
    form = read(HERE / "forms.json")
    out = DATA / "cases"
    out.mkdir()
    manifest = []

    def add(name, group, source, pdf, page):
        (out / (name + ".pdf")).write_bytes(pdf)
        manifest.append(dict(id=name, group=group, source=source, pdf=digest(pdf), page=page))

    for row in receipts():
        image = row["image"]["bytes"]
        add(row["key"], "scan", digest(image), wrap(image, DPI), 1)
    for name in form["values"]:
        data = (DATA / name).read_bytes()
        page = form["page"]
        add(name[:-4], "original", files[name]["sha256"], data, page)
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            raster = doc[page - 1].get_pixmap(dpi=75, alpha=False).tobytes("png")
        add(name[:-4] + "-75", "low", files[name]["sha256"], wrap(raster, 75), 1)
    assert len(manifest) == len({r["pdf"] for r in manifest}) == 30
    assert len({r["source"] for r in manifest}) == 27
    seen = {r["sha256"] for r in read(HERE.parent / "phase25b/manifest.json")}
    for path in (HERE.parent / "exposure").glob("*.json"):
        seen.update(read(path)["sources"].values())
    assert seen.isdisjoint({r["source"] for r in manifest})
    path = HERE / "cases.json"
    if path.exists():
        assert read(path) == manifest
    else:
        with path.open("x", encoding="utf8") as stream:
            print(json.dumps(manifest, indent=2), file=stream)


def run(out):
    import rapidocr

    out.mkdir()
    weights = Path(rapidocr.__file__).parent / "models"
    models = {p.name: digest(p.read_bytes()) for p in sorted(weights.glob("*.onnx"))}
    if len(models) != 3:
        raise RuntimeError("Use a clean cache containing the three benchmark models")
    (out / "weights.json").write_text(json.dumps(models, indent=2), encoding="utf8")
    for case in read(HERE / "cases.json"):
        key = case["id"]
        raw = (DATA / "cases" / (key + ".pdf")).read_bytes()
        assert digest(raw) == case["pdf"]
        print(key, flush=True)
        try:
            result = extract_pdf(raw, readers=["rapidocr"], pages=[case["page"]])
        except ValueError as exc:
            result = dict(sha256=case["pdf"], rejected=str(exc))
        (out / (key + ".json")).write_text(json.dumps(result, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", nargs="?", type=Path)
    args = parser.parse_args()
    if args.out:
        run(args.out)
    else:
        prepare()
