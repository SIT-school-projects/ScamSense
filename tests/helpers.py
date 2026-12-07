from sqlalchemy import select

from app import config
from app.db import Question


def register(client, email="a@example.com", name="Ann", org_code=None, password="password123"):
    body = {"name": name, "email": email, "password": password}
    if org_code:
        body["org_code"] = org_code
    r = client.post("/api/register", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def do_training(client, category):
    # the placeholder training content has correct_index 0
    r = client.post(f"/api/training/{category}/answer", json={"choice": 0})
    assert r.json()["correct"] is True


def take_test(client, Session, category, right=True):
    """Start and submit a test, answering every question right (or all wrong). Returns the submit result."""
    started = client.post(f"/api/tests/{category}/start")
    assert started.status_code == 200, started.text
    data = started.json()
    with Session() as db:
        keys = {
            q.id: q.correct_index
            for q in db.scalars(select(Question).where(Question.id.in_([x["id"] for x in data["questions"]])))
        }
    answers = [keys[q["id"]] if right else (keys[q["id"]] + 1) % 4 for q in data["questions"]]
    r = client.post(f"/api/tests/{data['attempt_id']}/submit", json={"answers": answers})
    assert r.status_code == 200, r.text
    return r.json()


def pass_everything(client, Session):
    for cat in config.ENABLED_CATEGORIES:
        do_training(client, cat)
        assert take_test(client, Session, cat)["passed"] is True
