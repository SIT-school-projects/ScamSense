from scripts import eval_adaption_quality as m


def test_sample_shape():
    rows = m.build_sample()
    assert len(rows) == 80
    for g in ("hand", "adaption"):
        for l in m.LANGS:
            assert sum(1 for r in rows if r["group"] == g and r["lang"] == l) == 10
    assert all("Correct answer:" in r["completion"] and "Official domain:" in r["prompt"] for r in rows)


def test_format_row_marks_correct_option():
    q = {"message_text": "hi", "official_domain": "a.example", "options": ["w", "x", "y", "z"],
         "correct_index": 2, "explanation": "e", "red_flags": ["r1", "r2"], "category": "sms"}
    r = m.format_row(q, "hand", "en")
    assert "Correct answer: C. y" in r["completion"] and "r1; r2" in r["completion"]
    assert "D. z" in r["prompt"]


def test_judge_prompt_single_and_all():
    assert "Judge only this" in m.judge_prompt(["safe"])
    assert all(v in m.judge_prompt() for v in m.CRITERIA.values())


def test_report_parsing():
    parsed = m.parse_evals({"overall": {"status": "succeeded", "score_before": 8, "score_after": 9, "scored_rows": 80},
                            "safe": {"status": "succeeded", "score_before": 6}, "explanation": {"status": "failed"}})
    rep = m.build_report(parsed, {"x": 1}, [])
    assert rep["ran"] and rep["overall_score_before_hand_and_adaption_rows"] == 8
    assert rep["criteria_mean"] == 6
