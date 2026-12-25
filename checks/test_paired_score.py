import pytest

from benchmark.score_us import score


def test_rejected_outputs_count_as_errors_and_raw_labels_survive():
    rows = [
        dict(case="a", expected="conflict", version="prior", seconds=1,
             raw="consistent", accepted_label="consistent", workflow="possible_gap"),
        dict(case="a", expected="conflict", version="trial", seconds=1,
             raw="conflict", error="ValueError"),
    ]
    labels = {"a": "conflict"}
    metrics = score(rows, labels)
    assert metrics["prior"]["raw"]["false_matches"] == 1
    assert metrics["prior"]["workflow"]["detected_conflicts"] == 1
    assert metrics["trial"]["raw"]["exact"] == 1
    assert metrics["trial"]["accepted_label"]["exact"] == 0
    assert metrics["trial"]["workflow"]["counts"] == {"error": 1}
    for invalid in (rows[:1], rows * 2, [rows[0], dict(rows[1], expected="unknown")]):
        with pytest.raises(ValueError):
            score(invalid, labels)
