import json
from pathlib import Path

from app import config
from app.db import Question


def register(client, email="a@example.com", name="Ann", org_code=None, password="password123"):
    body = {"name": name, "email": email, "password": password}
    if org_code:
        body["org_code"] = org_code
    r = client.post("/api/register", json=body)
    assert r.status_code == 201, r.text
    return r.json()


TRAINING_DIR = Path(__file__).resolve().parent.parent / "app" / "content" / "training"


def do_training(client, category):
    # the answer key stays server-side, so read it from the content file
    mq = json.loads((TRAINING_DIR / f"{category}.json").read_text(encoding="utf-8"))["mini_question"]
    r = client.post(f"/api/training/{category}/answer", json={"choice": mq["correct_index"]})
    assert r.json()["correct"] is True


def answer_all(client, Session, attempt_id, choose):
    """Fetch and answer the questions one by one. `choose(n, correct_index)` returns the choice.
    Returns (served questions, answer responses)."""
    served, replies = [], []
    for n in range(config.QUESTIONS_PER_TEST):
        r = client.get(f"/api/tests/{attempt_id}/questions/{n}")
        assert r.status_code == 200, r.text
        q = r.json()
        served.append(q)
        with Session() as db:
            key = db.get(Question, q["id"]).correct_index
        r = client.post(f"/api/tests/{attempt_id}/answer", json={"n": n, "choice": choose(n, key)})
        assert r.status_code == 200, r.text
        replies.append(r.json())
    return served, replies


def take_call(client, right=True, say=None):
    """Phone test: start a call, optionally say something, then give the right (or wrong) verdict."""
    from app.ai import call_sim

    started = client.post("/api/calls/start")
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attempt_id"]
    if say:
        assert client.post(f"/api/calls/{attempt_id}/say", json={"text": say}).status_code == 200
    was_scam = call_sim.get_call(attempt_id)["kind"] == "scam"
    verdict = "scam" if was_scam == right else "real"
    r = client.post(f"/api/calls/{attempt_id}/verdict", json={"verdict": verdict})
    assert r.status_code == 200, r.text
    return r.json()


def take_test(client, Session, category, right=True):
    """Start a test and answer every question right (or all wrong). Returns the result payload."""
    if category == config.CALL_CATEGORY:
        return take_call(client, right)
    started = client.post(f"/api/tests/{category}/start")
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attempt_id"]
    answer_all(client, Session, attempt_id, lambda n, key: key if right else (key + 1) % 4)
    r = client.get(f"/api/tests/{attempt_id}/result")
    assert r.status_code == 200, r.text
    return r.json()


def pass_everything(client, Session):
    for cat in config.ENABLED_CATEGORIES:
        do_training(client, cat)
        assert take_test(client, Session, cat)["passed"] is True
