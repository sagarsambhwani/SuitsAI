"""Optional model readers. Explicit opt-in only. No recognition fallback."""
import os
from functools import lru_cache, partial
from importlib.metadata import version
from io import BytesIO
from math import isfinite

import pymupdf

from . import assemble

DPI = 150
MAX_PIXELS = 20_000_000


def _ocr(engine, pdf, number):
    page = pdf[number - 1]
    bounds = (page.rect * pymupdf.Matrix(DPI / 72, DPI / 72)).irect
    if bounds.width * bounds.height > MAX_PIXELS:
        raise ValueError("Raster limit exceeded")
    pix = page.get_pixmap(dpi=DPI, alpha=False)
    reply = engine(pix.tobytes("png"))
    frame = dict(units="rendered_pixels", origin="top_left", width=pix.width,
                 height=pix.height, dpi=DPI, rotation=page.rotation)
    parts = []
    if reply.txts is None:
        if reply.boxes is not None and len(reply.boxes):
            raise ValueError("No recognition for detected regions")
    else:
        for text, box, score in zip(reply.txts, reply.boxes, reply.scores, strict=True):
            points = [[float(x), float(y)] for x, y in box]
            if len(points) != 4 or not all(isfinite(x) and isfinite(y) for x, y in points):
                raise ValueError("Invalid polygon")
            if not 0 <= float(score) <= 1:
                raise ValueError("Invalid score")
            parts.append((text, dict(kind="ocr", polygon=points, confidence=float(score))))
    return assemble(parts, frame)


def _layout(converter, raw, number, *, layout_roles=False):
    from docling.datamodel.base_models import DocumentStream
    from docling_core.types.doc.document import ContentLayer

    source = DocumentStream(name="source.pdf", stream=BytesIO(raw))
    result = converter.convert(source, page_range=(number, number), raises_on_error=False)
    if result.status.value != "success":
        raise ValueError("Incomplete layout conversion")
    doc = result.document
    size = doc.pages[number].size
    frame = dict(units="docling_page_points", origin="top_left", width=size.width,
                 height=size.height)
    parts = []
    for item, _ in doc.iterate_items(included_content_layers=set(ContentLayer)):
        prov = [p for p in item.prov if p.page_no == number]
        if not prov:
            if getattr(item, "text", "") or item.label.value == "table":
                raise ValueError("Unanchored layout text")
            continue
        if len(prov) != 1:
            raise ValueError("Multiple locations for a single item")
        box = prov[0].bbox.to_top_left_origin(page_height=size.height)
        meta = dict(kind=item.label.value, box=[box.l, box.t, box.r, box.b])
        if item.label.value == "table":
            for cell in item.data.table_cells:
                info = dict(meta, kind="cell", table=item.self_ref,
                            rows=[cell.start_row_offset_idx, cell.end_row_offset_idx],
                            columns=[cell.start_col_offset_idx, cell.end_col_offset_idx],
                            box_scope="table")
                if layout_roles:
                    info.update(column_header=cell.column_header, row_header=cell.row_header)
                if cell.bbox:
                    cb = cell.bbox.to_top_left_origin(page_height=size.height)
                    info.update(box=[cb.l, cb.t, cb.r, cb.b], box_scope="cell")
                parts.append((cell.text, info))
        elif hasattr(item, "text"):
            parts.append((item.text, meta))
    return assemble(parts, frame)


@lru_cache(maxsize=2)
def build(name):
    if name == "rapidocr":
        from rapidocr import RapidOCR
        engine = RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": 3,
                                  "EngineConfig.onnxruntime.inter_op_num_threads": 1})
        return partial(_ocr, engine), dict(package=version("rapidocr"), dpi=DPI,
                                           runtime=version("onnxruntime"))
    if name == "docling":
        if os.environ.get("HF_HUB_OFFLINE") != "1":
            raise RuntimeError("Require a local model cache and HF_HUB_OFFLINE=1")
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.datamodel.pipeline_options import PdfPipelineOptions, TableStructureOptions
        from docling.datamodel.base_models import InputFormat
        opts = PdfPipelineOptions(do_ocr=False, table_structure_options=TableStructureOptions())
        converter = DocumentConverter(format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
        return partial(_layout, converter), dict(package=version("docling"), ocr=False,
                                                 table_mode=opts.table_structure_options.mode.value)
    raise ValueError("Unknown model reader")
