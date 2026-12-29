"""Small controls for benchmark behavior, separate from locked benchmark data."""
import pytest
from services.extraction import assemble
from benchmark.phase25b1.audit import diagnostic, clean, edits, form_fields, in_box, output_for, scan


def label(words):
    return {"words": words, "entities": {"total": "13.20", "date": "2026-02-11"}}


def prediction(*items):
    frame = dict(width=200, height=100, units="rendered_pixels", origin="top_left", dpi=150)
    return assemble([(text, dict(polygon=[[x, 10], [x + 4, 10], [x + 4, 14], [x, 14]]))
                     for x, text in items], frame)


def test_normalization():
    assert clean("a\u0300  B\n c") == "à b c"
    assert clean("₹4,200.05") != clean("4200.05")
    assert clean("2.50 %") != clean("2.50%")


@pytest.mark.parametrize("ref,hyp,op", [("abc", "ab", "delete"), ("pb", "pbb", "insert"),
                                         ("abc", "aBc", "replace")])
def test_distance_direction(ref, hyp, op):
    assert edits(ref, hyp)[op] == 1


def test_missing_page_keeps_denominator():
    stats = scan(label(["no", "fees"]), "")
    assert stats["chars"]["delete"] == 7
    assert stats["words"]["delete"] == stats["missing"] == 2
    assert not stats["total"]["hit"]


def test_order_and_duplicates_are_distinct():
    stats = scan(label(["a a b"]), "b a c")
    assert stats["missing"] == stats["extra"] == 1
    moved = scan(label(["a b"]), "b a")
    assert moved["words"]["replace"] + moved["words"]["delete"] > 0
    assert moved["missing"] == moved["extra"] == 0


def test_amount_is_not_substring_and_reference_can_disagree():
    assert scan(label(["13.20"]), "113.20")["total"] == dict(hit=False, reference=True)
    assert scan(label(["other"]), "13.20")["total"] == dict(hit=True, reference=False)


def test_matching_amount_elsewhere_cannot_rescue_wrong_field():
    form = dict(fields=[("one", [0, 0, 40, 50]), ("two", [45, 0, 65, 50])],
                values={"doc": ["$93.00", "$88"]}, canvas=[100, 50])
    result = form_fields(form, "doc", prediction((0, "$9.30"), (160, "$93.00")))
    assert result == {"one": "different", "two": "empty"}
    assert form_fields(form, "doc", {"status": "failed"}) == {"one": "empty", "two": "empty"}


def test_polygon_centers_scale_and_use_half_open_edges():
    out = prediction((18, "X"), (48, "Y"), (98, "Z"))
    assert in_box(out, [10, 0, 50, 10], [100, 50]) == "x y"


def test_rejection_and_provenance():
    case = {"pdf": "key", "page": 1}
    assert output_for(case, {"sha256": "key", "rejected": "size"})["status"] == "failed"
    out = prediction((4, "note"))
    report = {"sha256": "key", "pages": [{"page": 1, "outputs": {"rapidocr": out}}]}
    assert output_for(case, report) == out
    out["text"] = "edit"
    with pytest.raises(AssertionError):
        output_for(case, report)
    with pytest.raises(AssertionError):
        output_for(case, {"sha256": "wrong", "rejected": "size"})


def test_diagnostic_never_rescores_multiword_labels():
    source = label(["Apr", "USD 13.20"])
    source["entities"]["total"] = "USD 13.20"
    text = "USD 13.20 Apr"
    assert not scan(source, text)["total"]["hit"]
    result = diagnostic(source, text)
    assert result["total"]["multiword"] and result["total"]["phrase_in_output"]
    assert result["order_reversal"]
    assert not diagnostic(source, "USD 13.200")["total"]["phrase_in_output"]
