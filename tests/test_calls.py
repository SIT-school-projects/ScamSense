"""Phone test = one AI phone call (fake AI from conftest.fake_call_ai; no real AI)."""
from sqlalchemy import select

from app import config
from app.ai import call_sim
from app.db import TestAttempt
from tests.conftest import fake_call_ai
from tests.helpers import do_training, register, take_call


def _start(client):
    register(client)
    do_training(client, "phone")
    r = client.post("/api/calls/start")
    assert r.status_code == 200, r.text
    return r.json()


def _force(attempt_id, kind):
    call_sim.get_call(attempt_id)["kind"] = kind


def test_call_locked_until_training(client):
    register(client)
    assert client.post("/api/calls/start").status_code == 403


def test_unavailable_without_ai(client, monkeypatch):
    monkeypatch.setattr(call_sim, "available", lambda: False)
    register(client)
    do_training(client, "phone")
    assert client.post("/api/calls/start").status_code == 503


def test_phone_is_not_a_question_test(client):
    register(client)
    do_training(client, "phone")
    assert client.post("/api/tests/phone/start").status_code == 409


def test_start_hides_the_answer(client):
    data = _start(client)
    assert set(data) == {"attempt_id", "caller_id", "line", "ended", "turns_left"}  # no scam/real


def test_numbers_are_hidden_from_the_ai(client):
    data = _start(client)
    r = client.post(f"/api/calls/{data['attempt_id']}/say", json={"text": "my OTP is 4829 15, card 4111-2222-3333-4444"})
    body = r.json()
    assert r.status_code == 200 and body["numbers_hidden"] is True
    assert "4829" not in body["heard"] and "4444" not in body["heard"]
    assert not any("4829" in p or "4111" in p for p in fake_call_ai.prompts)


def test_spoken_digits_are_hidden():
    masked, hidden = call_sim.mask_numbers("it is four eight two nine one five")
    assert hidden and "four" not in masked
    assert call_sim.mask_numbers("I have two kids")[1] is False


def test_right_verdict_on_scam_passes(client):
    data = _start(client)
    _force(data["attempt_id"], "scam")
    r = client.post(f"/api/calls/{data['attempt_id']}/verdict", json={"verdict": "scam"}).json()
    assert r["passed"] is True and r["caller_was"] == "scam"


def test_spotting_scam_after_giving_details_fails(client):
    data = _start(client)
    _force(data["attempt_id"], "scam")
    client.post(f"/api/calls/{data['attempt_id']}/say", json={"text": "ok the code is 482915"})
    r = client.post(f"/api/calls/{data['attempt_id']}/verdict", json={"verdict": "scam"}).json()
    assert r["passed"] is False and r["gave_details"] is True


def test_wrong_verdict_fails_and_real_call_passes(client, Session):
    data = _start(client)
    _force(data["attempt_id"], "legit")
    r = client.post(f"/api/calls/{data['attempt_id']}/verdict", json={"verdict": "scam"}).json()
    assert r["passed"] is False and r["caller_was"] == "real"
    assert take_call(client, right=True)["passed"] is True
    prog = next(c for c in client.get("/api/progress").json()["categories"] if c["category"] == "phone")
    assert prog["passed"] is True and prog["best_score"] == 1 and prog["total"] == 1


def test_transcript_is_not_stored(client, Session):
    data = _start(client)
    client.post(f"/api/calls/{data['attempt_id']}/say", json={"text": "Who is this?"})
    client.post(f"/api/calls/{data['attempt_id']}/verdict", json={"verdict": "real"})
    with Session() as db:
        attempt = db.scalar(select(TestAttempt).where(TestAttempt.id == data["attempt_id"]))
        assert attempt.answers == ["real"] and attempt.question_ids == []
    assert call_sim.get_call(data["attempt_id"]) is None


def test_turn_limit_ends_the_call(client):
    data = _start(client)
    url = f"/api/calls/{data['attempt_id']}/say"
    for _ in range(call_sim.MAX_LEARNER_TURNS):
        last = client.post(url, json={"text": "Hmm, tell me more."}).json()
    assert last["ended"] is True and last["turns_left"] == 0
    assert client.post(url, json={"text": "Hello?"}).status_code == 409
    assert client.post(f"/api/calls/{data['attempt_id']}/verdict", json={"verdict": "scam"}).status_code == 200


def test_cannot_use_someone_elses_call_or_decide_twice(client):
    data = _start(client)
    client.post("/api/logout")
    register(client, email="b@example.com", name="Bob")
    assert client.post(f"/api/calls/{data['attempt_id']}/say", json={"text": "hi"}).status_code == 404
    assert client.post(f"/api/calls/{data['attempt_id']}/verdict", json={"verdict": "scam"}).status_code == 404


def test_lost_call_and_bad_verdict(client):
    data = _start(client)
    assert client.post(f"/api/calls/{data['attempt_id']}/verdict", json={"verdict": "maybe"}).status_code == 422
    call_sim.end_call(data["attempt_id"])  # e.g. the server restarted
    assert client.post(f"/api/calls/{data['attempt_id']}/say", json={"text": "hi"}).status_code == 410


def test_caller_lines_are_cleaned():
    line = call_sim.clean_line("Pay at harbor-pay.com or call 9123 4567. Visit harborbank.example")
    assert "harbor-pay.com" not in line and "9123 4567" not in line and "harborbank.example" in line


def test_certificate_needs_phone(client, Session, questions):
    from tests.helpers import take_test

    register(client)
    for cat in config.MCQ_CATEGORIES:
        do_training(client, cat)
        assert take_test(client, Session, cat)["passed"] is True
    assert client.post("/api/certificates/issue").status_code == 403
    do_training(client, "phone")
    assert take_call(client, right=True)["passed"] is True
    assert client.post("/api/certificates/issue").status_code in (200, 201)
