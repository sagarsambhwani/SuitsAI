"""Controls use invented content and separate acquisition and geometry checks."""
from copy import deepcopy
import json
import sys

import pymupdf
import pytest

from services.extraction import assemble, extract_pdf
from services.structure import reconstruct
from services.structure.__main__ import main


def part(text, kind="text", box=(10, 10, 90, 20), **fields):
    return text, dict(kind=kind, box=list(box), **fields)


def cell(text, row, col, *, height=1, width=1, name="table", **flags):
    return part(text, "cell", (10*col, 10*row, 10*(col+width), 10*(row+height)),
                table=name, columns=[col, col+width], rows=[row, row+height], **flags)


def fixture(*pages):
    data = dict(schema=1, sha256="a"*64, aligned=True, versions={}, errors={},
                page_counts=dict(pypdf=len(pages), pymupdf=len(pages)), pages=[])
    frame = dict(origin="top_left", units="docling_page_points", width=100, height=100)
    for n, parts in enumerate(pages, 1):
        text = " ".join(v for v, _ in parts)
        outputs = dict(docling=assemble(parts, frame.copy()),
                       pypdf=assemble([(text, {"kind": "page"})], None))
        data["pages"].append(dict(page=n, outputs=outputs))
    return data


def reasons(g):
    return {r["reason"] for r in g["review"]}


def test_provenance_without_mutation_and_multiple_matches():
    data = fixture([part("two words"), part("Δ"), part("Δ")])
    data["pages"][0]["outputs"]["pypdf"] = assemble([("two\nwords Δ Δ", {"kind":"page"})], None)
    pristine = deepcopy(data)
    g = reconstruct(data)
    assert data == pristine
    assert g["fragments"]["1:docling:0"]["canonical"] == dict(status="unique", start=0, end=9)
    assert "alignment_ambiguous" in reasons(g)
    assert g["pages"][0]["readers"]["docling"]["unmapped_native_nonspace"] == 2
    for f in g["fragments"].values():
        s = f["span"]
        assert data["pages"][0]["outputs"][f["reader"]]["text"][s["start"]:s["end"]] == f["text"]


@pytest.mark.parametrize("mode", ["missing", "text", "page", "extent", "digest", "bounds"])
def test_corrupt_data_fails_closed(mode):
    data = fixture([cell("Blue", 2, 3)])
    o = data["pages"][0]["outputs"]["docling"]
    if mode == "missing":
        o["spans"].clear()
    elif mode == "text":
        o["text"] = "ABCD"
    elif mode == "page":
        data["pages"].append(data["pages"][0])
    elif mode == "extent":
        o["spans"][0]["rows"] = [1, 1]
    elif mode == "digest":
        o["spans"][0]["sha256"] = "b"*64
    else:
        o["spans"][0]["box"][0] = float("nan")
    with pytest.raises(ValueError):
        reconstruct(data)


def test_misaligned_counts_isolate_pages():
    data = fixture([part("A*"), part("* B", "footnote")])
    data.update(aligned=False, page_counts=dict(pypdf=1, pymupdf=2))
    g = reconstruct(data)
    assert not g["notes"]
    assert {"alignment_unavailable", "page_counts_disagree", "pages_not_supplied"} <= reasons(g)


def test_column_order_and_collisions():
    g = reconstruct(fixture([part("D", box=[60, 70, 80, 80]), part("C", box=[60, 5, 80, 10]),
                             part("A", box=[0, 5, 20, 10]), part("B", box=[0, 70, 20, 80])]))
    order = g["pages"][0]["readers"]["docling"]["order_proposal"]
    assert [g["fragments"][k]["text"] for (k,) in order] == list("ABCD")
    assert "unresolved_order" in reasons(reconstruct(fixture([part("x"), part("y")])))


def test_heading_scope_and_note_links():
    parts = [part("Scope", "section_header"), part("Lime†"), part("† Note", "footnote"),
             part("Second", "section_header"), part("B")]
    g = reconstruct(fixture(parts))
    assert [s["members"] for s in g["sections"]] == [["1:docling:1"], ["1:docling:4"]]
    assert g["notes"][0]["definition"] == "1:docling:2"


@pytest.mark.parametrize("duplicate", [part("Two[3]"), part("[3] Next", "footnote")])
def test_reused_marker_not_guessed(duplicate):
    g = reconstruct(fixture([part("One[3]"), duplicate, part("[3] Blue", "footnote")]))
    assert not g["notes"] and "ambiguous_note" in reasons(g)


def test_marker_never_crosses_new_heading_or_missing_page():
    a, b = [part("Moss*")], [part("* Scope", "footnote")]
    g = reconstruct(fixture(a, b))
    assert not g["notes"] and "possible_next_page_note" in reasons(g)
    for data in (fixture(a, [part("Change", "section_header"), *b]), fixture(a, [], b)):
        if len(data["pages"]) == 3:
            data["pages"].pop(1)
        assert "possible_next_page_note" not in reasons(reconstruct(data))


def test_nested_headers_and_spans_are_explicit():
    cells = [cell("Top", 0, 0, width=3, column_header=True),
             cell("Term", 1, 1, column_header=True), cell("When", 1, 2, column_header=True),
             cell("Zone", 2, 0, height=2, row_header=True), cell("25", 2, 1), cell("Other", 3, 2)]
    t, = reconstruct(fixture(cells))["tables"]
    assert t["rows"][2]["cells"][0] == t["rows"][3]["cells"][0]
    assert t["bindings"][0]["headers"] == ["1:docling:0", "1:docling:1"]
    assert t["bindings"][1]["headers"] == ["1:docling:3"]
    assert t["bindings"][2]["headers"] == ["1:docling:0", "1:docling:2"]


def test_ambiguous_header_and_collision_do_not_bind():
    g = reconstruct(fixture([cell("A", 0, 0, column_header=True),
                             cell("B", 0, 1, column_header=True), cell("wide", 1, 0, width=2)]))
    assert not g["tables"][0]["bindings"] and "ambiguous_column_header" in reasons(g)
    g = reconstruct(fixture([cell("H", 0, 0, column_header=True), cell("X", 1, 0), cell("Y", 1, 0)]))
    assert "overlapping_cells" in reasons(g) and not g["tables"][0]["bindings"]


def test_boundary_candidates_only_and_stable_page_order():
    a = [cell("x", 0, 0), cell("y", 0, 1)]
    data = fixture(a, a)
    g = reconstruct(data)
    data["pages"].reverse()
    assert g == reconstruct(data)
    assert len(g["tables"]) == 2 and "possible_table_continuation" in reasons(g)
    assert "possible_table_continuation" not in reasons(reconstruct(fixture(a, [part("New", "section_header"), *a])))
    assert "unresolved_table_boundary" in reasons(reconstruct(fixture(a, [cell("z", 0, 1)])))


def test_scan_and_failed_readers_are_visible():
    data = fixture([])
    out = data["pages"][0]["outputs"]
    out["docling"] = dict(status="failed", error="ValueError")
    out["rapidocr"] = assemble([("Scan", dict(kind="ocr", polygon=[[1,2],[2,2],[2,3],[1,3]]))],
                               dict(width=10, height=10, units="rendered_pixels", origin="top_left"))
    g = reconstruct(data)
    assert {"verify_ocr", "layout_unavailable", "reader_failed", "blank"} <= reasons(g)
    assert g["fragments"]["1:rapidocr:0"]["region"] == [0.1, 0.2, 0.2, 0.3]


def test_real_pdf_rotation_and_no_overwrite(tmp_path, monkeypatch):
    with pymupdf.open() as doc:
        p = doc.new_page()
        for n in (40, 120):
            p.insert_text((50, n), str(n))
        p.set_rotation(90)
        data = extract_pdf(doc.tobytes())
    src, dest = tmp_path / "in.json", tmp_path / "out.json"
    src.write_text(json.dumps(data))
    monkeypatch.setattr(sys, "argv", ["structure", str(src), str(dest)])
    main()
    assert "unresolved_order" in reasons(json.loads(dest.read_bytes()))
    with pytest.raises(SystemExit):
        main()


def test_intervening_material_keeps_blocked_boundary_inspectable():
    for kind in ("section_header", "caption", "text"):
        data = fixture([cell("A", 0, 0), part("material", kind)], [cell("B", 0, 0)])
        g = reconstruct(data)
        blocked, = [i for i in g["review"] if i["reason"] == "blocked_table_boundary"]
        assert blocked["barriers"] == ["intervening_content"]
        assert blocked["fragments"] == ["1:docling:0", "1:docling:1", "2:docling:0"]
        assert "possible_table_continuation" not in reasons(g)


def test_scoring_counts_duplicates_and_penalizes_swaps_and_gaps():
    from benchmark.phase25c.audit import ElementTree, compare, predicted, reference, measurements
    gold = ElementTree.fromstring("""<document><table><region page="1">
      <cell start-row="1" end-row="2" start-col="0"><content>A</content></cell>
      <cell start-row="1" start-col="1"><content>B</content></cell>
      <cell start-row="2" start-col="1"><content>B</content></cell>
    </region></table></document>""")
    ref = reference(gold, 1)
    assert ref["neighbors"]["A", "B"] == 2
    assert compare(ref, measurements())["neighbors"] == dict(hit=0, predicted=0, reference=2)
    graph = reconstruct(fixture([cell("B", 0, 0), cell("A", 0, 1, height=2), cell("B", 1, 0)]))
    scores = compare(ref, predicted(graph, 1))
    assert scores["text"]["hit"] == scores["shape"]["hit"] == 3
    assert scores["neighbors"]["hit"] == 0
