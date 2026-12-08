from app.report import build_report


def test_empty_class_does_not_crash():
    assert build_report({"A": [], "B": [4, 6]}) == {"A": 0, "B": 5}
