"""Prepare a fixed sample from the pinned archive. Only the extraction command sees PDFs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tarfile
from xml.etree import ElementTree

from services.extraction import extract_pdf

URL = "https://huggingface.co/datasets/bsmock/ICDAR-2013-Table-Competition-Corrected/resolve/bdb9585690d261e568fd86e3db78df5f24fbf3ae/ICDAR-2013-Table-Competition-Corrected.tar.gz"
HASH = "fbea3d39d186256c56cca5640c197af458d06e1f73210adb78526b92068c193a"
HERE = Path(__file__).parent
DATA = Path("downloads")


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return sha256(data).hexdigest()


def prepare():
    archive = DATA / "icdar.tar.gz"
    if digest(archive.read_bytes()) != HASH:
        raise ValueError("Unexpected archive")
    prior = {c["sha256"] for c in read(HERE.parent / "phase25b/manifest.json")}
    prior.update(c["source"] for c in read(HERE.parent / "phase25b1/cases.json"))
    for path in (HERE.parent / "exposure").glob("*.json"):
        prior.update(read(path)["sources"].values())
    out = DATA / "inputs"
    out.mkdir()
    cases = []
    with tarfile.open(archive) as tar:
        for split in ("eu", "us"):
            folder = "competition-dataset-" + split
            files = {}
            for p in map(Path, tar.getnames()):
                if p.parent.name == folder and p.suffix == ".pdf":
                    pdf = tar.extractfile(p.as_posix()).read()
                    xml = tar.extractfile(p.with_name(p.stem + "-str.xml").as_posix()).read()
                    files[digest(pdf)] = (p.stem, pdf, xml)
            for i, key in enumerate(sorted(files)):
                name, pdf, xml = files[key]
                tables = ElementTree.fromstring(xml).findall("table")
                regions = [[int(r.attrib["page"]) for r in t.findall("region")] for t in tables]
                multi = [sorted(set(t)) for t in regions if len(set(t)) > 1]
                pages = {n for t in multi for n in t}
                if i < 6:
                    pages.add(min(n for t in regions for n in t))
                if not pages:
                    continue
                assert key not in prior
                cases.append(dict(id=name, split=split, source=key, labels=digest(xml),
                                  pages=sorted(pages), multi=multi))
                (out / (name + ".pdf")).write_bytes(pdf)
                (out / (name + ".xml")).write_bytes(xml)
    assert len(cases) == len({c["id"] for c in cases}) == len({c["source"] for c in cases})
    manifest = HERE / "manifest.json"
    if manifest.exists():
        assert cases == read(manifest)
    else:
        with manifest.open("x", encoding="utf8") as f:
            print(json.dumps(cases, indent=2), file=f)


def run():
    folder = DATA / "readers"
    folder.mkdir()
    for c in read(HERE / "manifest.json"):
        key = c["id"]
        print(key, c["pages"], flush=True)
        pdf = (DATA / "inputs" / (key + ".pdf")).read_bytes()
        assert digest(pdf) == c["source"]
        try:
            report = extract_pdf(pdf, pages=c["pages"], layout_roles=True,
                                 readers=("pypdf", "pymupdf", "docling"))
        except ValueError as exc:
            report = dict(sha256=c["source"], rejected=str(exc))
        (folder / (key + ".json")).write_text(json.dumps(report, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "extract"])
    args = parser.parse_args()
    (prepare if args.mode == "prepare" else run)()
