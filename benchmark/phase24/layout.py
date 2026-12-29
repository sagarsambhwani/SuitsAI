"""Cache source-linked layout observations locally, before applying any labels."""
import os
import json
from pathlib import Path
from .coverage import manifest, source

os.environ["HF_HUB_OFFLINE"] = "1"
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableStructureOptions
from docling.datamodel.base_models import InputFormat

SAMPLE = {"19846": [(1, 1), (6, 8), (13, 13)], "0ed79": [(1, 1), (3, 4)],
          "f01ba": [(7, 7)], "9e198": [(20, 21)], "80f9f": [(22, 23)],
          "774a8": [(5, 5)], "461ad": [(12, 12)], "6132a": [(8, 8)]}


def extract(converter, row, start, end):
    result = converter.convert(source(row), page_range=(start, end), raises_on_error=False)
    doc = result.document
    out = {}
    for n in range(start, end + 1):
        out[n] = dict(status=result.status.value, text=[], tables=[], notes=[])
    for item in doc.texts:
        for prov in item.prov:
            page = out[prov.page_no]
            page["text"].append(item.text)
            if item.label.value == "footnote":
                page["notes"].append(item.text)
    for table in doc.tables:
        for prov in table.prov:
            grid = [[cell.text for cell in cells] for cells in table.data.grid]
            out[prov.page_no]["tables"].append(grid)
    return out


if __name__ == "__main__":
    opts = PdfPipelineOptions(do_ocr=False, table_structure_options=TableStructureOptions())
    converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    folder = Path("downloads/layout")
    folder.mkdir(exist_ok=True)
    for r in manifest("sources") + manifest("fresh"):
        ranges = [(1, 2)] if r["group"] == "fresh" else SAMPLE.get(r["id"], [])
        for first, last in ranges:
            print(r["id"], first, last, flush=True)
            data = extract(converter, r, first, last)
            for n, page in data.items():
                (folder / f"{r['id']}-{n}.json").write_text(json.dumps(page), encoding="utf8")
