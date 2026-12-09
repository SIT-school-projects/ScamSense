"""Adaptive questions (9 Dec): scam slots practise the red flags a learner has missed before.
No network: the pipeline is faked."""
import types
import uuid

import pytest

from app import config
from app.ai import generator, live_test, pipeline
from app.db import Question, TestAttempt
from tests.helpers import answer_all, do_training, register
from tests.test_flow import _fake_trace
from tests.test_trending import add_adv

KINDS = ["scam", "legit", "scam", "legit", "scam"]
DEFAULT_FLAGS = ["lookalike domain", "artificial urgency"]


# ---------- slot planning ----------
def test_no_weak_flags_means_no_adaptive_slots():
    assert live_test.plan_adaptive(KINDS, []) == {}


def test_one_weak_flag_one_scam_slot():
    plan = live_test.plan_adaptive(KINDS, ["lookalike domain"])
    assert list(plan.values()) == ["lookalike domain"]
    assert all(KINDS[s] == "scam" for s in plan)


def test_at_most_two_slots_most_missed_first():
    for _ in range(20):
        plan = live_test.plan_adaptive(KINDS, ["request for OTP or password", "lookalike domain", "artificial urgency"])
        assert len(plan) == 2
        assert all(KINDS[s] == "scam" for s in plan)
        assert set(plan.values()) == {"request for OTP or password", "lookalike domain"}


def test_setting_zero_turns_it_off(monkeypatch):
    monkeypatch.setattr(config, "ADAPTIVE_SLOTS_PER_TEST", 0)
    assert live_test.plan_adaptive(KINDS, ["lookalike domain"]) == {}


# ---------- recipe ----------
def test_recipe_uses_given_flags_for_scam_only():
    r = generator.build_recipe("sms", kind="scam", red_flags=["lookalike domain"])
    assert r["red_flags"] == ["lookalike domain"]
    legit = generator.build_recipe("sms", kind="legit", red_flags=["lookalike domain"])
    assert all(t in generator.SAFE_TRAITS for t in legit["red_flags"])


def test_recipe_ignores_unknown_flags_and_keeps_two_at_most():
    r = generator.build_recipe("sms", kind="scam", red_flags=["not a real flag"])
    assert 1 <= len(r["red_flags"]) <= 2 and all(f in generator.RED_FLAGS for f in r["red_flags"])
    r = generator.build_recipe("sms", kind="scam", red_flags=generator.RED_FLAGS[:4])
    assert r["red_flags"] == generator.RED_FLAGS[:2]


def test_advisory_flags_win_over_given_flags():
    hint = generator.advisory_hint_text({"title": "T", "scam_type": "S", "summary": "x", "red_flags": ["Asks for OTP"]})
    r = generator.build_recipe("sms", kind="scam", advisory_id=1, advisory_hint=hint, red_flags=["lookalike domain"])
    assert r["red_flags"] != ["lookalike domain"]


# ---------- live flow ----------
@pytest.fixture()
def live(monkeypatch):
    state = types.SimpleNamespace(calls=[])

    def fake_run_pipeline(category=None, kind=None, existing_texts=None, lang="en", advisory_id=None,
                          advisory_hint=None, red_flags=None, **_):
        state.calls.append({"kind": kind, "red_flags": red_flags, "advisory_id": advisory_id})
        trace = _fake_trace(category, kind, uuid.uuid4().hex + " " + uuid.uuid4().hex, lang=lang)
        flags = (red_flags or DEFAULT_FLAGS) if kind == "scam" else []
        trace["recipe"].update(red_flags=flags, advisory_id=advisory_id if kind == "scam" else None,
                               advisory_hint=advisory_hint)
        return trace

    monkeypatch.setattr(config, "LLM_API_KEYS", ["fake-key"])
    monkeypatch.setattr(live_test, "_spawn", lambda fn, *args: fn(*args))
    monkeypatch.setattr(pipeline, "run_pipeline", fake_run_pipeline)
    return state


def start(client):
    r = client.post("/api/tests/sms/start")
    assert r.status_code == 200, r.text
    return r.json()["attempt_id"]


def right(n, key):
    return key


def wrong(n, key):
    return (key + 1) % 4


def test_first_test_is_not_adaptive(client, Session, live):
    register(client)
    do_training(client, "sms")
    start(client)
    assert len(live.calls) == 5 and all(c["red_flags"] is None for c in live.calls)


def test_missed_flags_come_back_in_the_next_test(client, Session, live):
    register(client)
    do_training(client, "sms")
    answer_all(client, Session, start(client), wrong)
    live.calls.clear()
    attempt = start(client)
    adaptive = [c for c in live.calls if c["red_flags"]]
    assert len(adaptive) == 2 and all(c["kind"] == "scam" for c in adaptive)
    assert sorted(f for c in adaptive for f in c["red_flags"]) == sorted(DEFAULT_FLAGS)
    with Session() as db:
        ids = db.get(TestAttempt, attempt).question_ids
        tags = [db.get(Question, i).flag_tags for i in ids]
    assert sorted(t for t in tags if len(t) == 1) == [["artificial urgency"], ["lookalike domain"]]


def test_no_misses_means_no_adaptive_slots(client, Session, live):
    register(client)
    do_training(client, "sms")
    answer_all(client, Session, start(client), right)
    live.calls.clear()
    start(client)
    assert all(c["red_flags"] is None for c in live.calls)


def test_misses_carry_over_to_another_category(client, Session, live):
    register(client)
    do_training(client, "sms")
    answer_all(client, Session, start(client), wrong)
    do_training(client, "email")
    live.calls.clear()
    assert client.post("/api/tests/email/start").status_code == 200
    assert len([c for c in live.calls if c["red_flags"]]) == 2


def test_adaptive_slots_come_before_advisory_slots(client, Session, live):
    add_adv(Session, "https://www.police.gov.sg/a", age_days=1)
    add_adv(Session, "https://www.police.gov.sg/b", age_days=2)
    register(client)
    do_training(client, "sms")
    answer_all(client, Session, start(client), wrong)
    live.calls.clear()
    start(client)
    scams = [c for c in live.calls if c["kind"] == "scam"]
    assert len(scams) == config.SCAM_PER_TEST
    assert len([c for c in scams if c["red_flags"]]) == 2
    assert len([c for c in scams if c["advisory_id"]]) == 1  # only one scam slot was left
    assert not any(c["red_flags"] and c["advisory_id"] for c in scams)


def test_weak_flags_skip_flags_never_missed(client, Session, live):
    register(client)
    do_training(client, "sms")
    attempt = start(client)
    answer_all(client, Session, attempt, right)
    with Session() as db:
        user_id = db.get(TestAttempt, attempt).user_id
        assert live_test.weak_flags(db, user_id) == []
