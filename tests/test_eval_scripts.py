"""No-network tests for the metric calculations in scripts/eval_check.py and eval_trending.py."""
from scripts import eval_check, eval_trending


def row(label, verdict, links=(), risky=False):
    return {"label": label, "verdict": verdict, "links": list(links), "risky_link": risky}


def test_check_metrics():
    results = [
        row("scam", "scam", ["danger"], True),
        row("scam", "legit", ["ok"], True),       # unsafe miss, link not caught
        row("scam", "unsure"),
        row("scam", "scam"),
        row("legit", "legit"),
        row("legit", "unsure"),
        row("legit", "scam"),
        row("legit", "error"),
    ]
    m = eval_check.metrics(results)
    assert m["errors"] == 1 and m["answered"] == 7
    assert m["labelled_scam"] == 4 and m["labelled_legit"] == 3
    assert m["scam_recall"] == 0.5
    assert m["unsafe_misses"] == 1 and m["unsafe_miss_rate"] == 0.25
    assert m["legit_not_called_scam"] == round(2 / 3, 4)
    assert m["unsure_rate"] == round(2 / 7, 4)
    assert m["link_rows_scam"] == 2 and m["link_check_catch_rate"] == 0.5
    assert m["confusion_matrix"]["scam"] == {"scam": 2, "legit": 1, "unsure": 1}


def test_check_metrics_empty():
    m = eval_check.metrics([])
    assert m["scam_recall"] is None and m["unsafe_misses"] == 0


def test_parse_row_and_safety():
    raw = {"enhanced_completion": 'Here: {"label": "Scam", "kind": "bank", "message": "Pay now at harborbank-secure.xyz"}'}
    assert eval_check.parse_row(raw)["label"] == "scam"
    assert eval_check.parse_row({"enhanced_completion": "nothing"}) is None
    assert eval_check.is_safe("Call 1799 or +65 0000 0000")
    assert not eval_check.is_safe("Call 9123 4567 now")


def test_risky_link_detection():
    assert eval_check.has_risky_link("Pay at harborbank-secure.xyz now")
    assert eval_check.has_risky_link("tap https://shrt.example/abc123")
    assert not eval_check.has_risky_link("Your OTP is 123456. Never share it.")


def test_trending_summary():
    runs = [
        {"approved": True, "errors": [], "follows": True},
        {"approved": True, "errors": [], "follows": False},
        {"approved": False, "errors": ["too long"], "follows": None},
        {"approved": False, "errors": ["too long", "bad"], "follows": None},
    ]
    s = eval_trending.summarise(runs)
    assert s["approved_rate"] == 0.5
    assert s["follows_rate_of_approved"] == 0.5
    assert s["validation_errors"] == {"too long": 2, "bad": 1}
    assert s["runs_with_validation_errors"] == 2
