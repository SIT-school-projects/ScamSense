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


# ---------- other languages (docs/I18N_PLAN.md section 7) ----------
import pytest  # noqa: E402

from app.i18n import PROMPT_NAMES, translate  # noqa: E402


@pytest.mark.parametrize("text", [
    "kod saya 四 八 二 九 一 五",
    "四八二九一五",
    "验证码是 零，九，幺，两，三",
    "kod saya empat lapan dua sembilan satu lima",
    "Kosong, Sembilan, Satu, Tiga, Lima",
    "ஒன்று இரண்டு மூன்று நான்கு ஐந்து",
    "எண் ஆறு, ஏழு, எட்டு, ஒன்பது, பூஜ்ஜியம்",
    "ரெண்டு மூணு நாலு அஞ்சு",
])
def test_spoken_digits_in_other_languages_are_hidden(text):
    masked, hidden = call_sim.mask_numbers(text)
    assert hidden is True and call_sim.HIDDEN in masked


@pytest.mark.parametrize("text", [
    "我有两个孩子，三个孙子",
    "一二三",
    "saya ada dua anak dan tiga cucu",
    "satu dua tiga",
    "எனக்கு இரண்டு பிள்ளைகள் உள்ளனர்",
    "ஆறு ஏழு எட்டு",
    "ஆறுதல் ஏழுமலை",
])
def test_ordinary_words_in_other_languages_are_not_hidden(text):
    assert call_sim.mask_numbers(text) == (text, False)


@pytest.mark.parametrize("lang, text", [
    ("zh", "验证码是 四八二九一五"),
    ("ms", "kodnya empat lapan dua sembilan satu lima"),
    ("ta", "குறியீடு ஒன்று இரண்டு மூன்று நான்கு ஐந்து"),
])
def test_spoken_digits_never_reach_the_ai(client, lang, text):
    client.cookies.set("lang", lang)
    data = _start(client)
    _force(data['attempt_id'], "scam")
    r = client.post(f"/api/calls/{data['attempt_id']}/say", json={"text": text})
    assert r.status_code == 200 and r.json()["numbers_hidden"] is True
    assert call_sim.HIDDEN not in r.json()["heard"]  # shown in the learner's language
    assert not any(word in p for p in fake_call_ai.prompts for word in ("四八二", "lapan dua", "மூன்று நான்கு"))
    verdict = client.post(f"/api/calls/{data['attempt_id']}/verdict", json={"verdict": "scam"}).json()
    assert verdict["gave_details"] is True


@pytest.mark.parametrize("lang", ["en", "zh", "ms", "ta"])
def test_call_is_in_the_learners_language(client, Session, lang):
    client.cookies.set("lang", lang)
    data = _start(client)
    with Session() as db:
        assert db.get(TestAttempt, data["attempt_id"]).lang == lang
    assert call_sim.get_call(data["attempt_id"])["lang"] == lang
    first_prompts = list(fake_call_ai.prompts)
    client.post(f"/api/calls/{data['attempt_id']}/say", json={"text": "Who is this?"})
    _force(data["attempt_id"], "legit")
    r = client.post(f"/api/calls/{data['attempt_id']}/verdict", json={"verdict": "real"}).json()
    assert r["summary"] == translate(lang, "callapi.well_done_real")
    assert r["summary"] != "callapi.well_done_real" and call_sim.HIDDEN not in r["summary"]
    assert first_prompts


@pytest.mark.parametrize("lang", ["en", "zh", "ms", "ta"])
def test_prompts_name_the_language(lang):
    seen = []
    original = call_sim._ask
    from tests.conftest import fake_call_ai  # never the real AI: tests must run offline and cost nothing
    fake_call_ai.prompts = []
    call_sim._ask = lambda system, user, model: (seen.append(system + "\n" + user) or fake_call_ai(system, user, model))
    try:
        call = call_sim.new_call(9001, "scam", lang)
        call_sim.caller_line(call)
        call_sim.add_learner_line(call, "hello")
        call_sim.judge(call)
    finally:
        call_sim._ask = original
        call_sim.end_call(9001)
    assert len(seen) == 2 and all(PROMPT_NAMES[lang] in s for s in seen)
    assert call_sim.SPOKEN_EXAMPLES[lang] in seen[0]


@pytest.mark.parametrize("lang", ["zh", "ms", "ta"])
def test_fallbacks_are_translated(monkeypatch, lang):
    import json

    monkeypatch.setattr(call_sim, "_ask", lambda s, u, m: json.dumps({"line": "", "hang_up": False}))
    call = call_sim.new_call(9002, "scam", lang)
    assert call_sim.caller_line(call) == translate(lang, "call.hello") != "Hello?"
    call_sim.add_learner_line(call, "kod 123456")

    def broken(*args):
        raise call_sim.llm.LLMError("down")
    monkeypatch.setattr(call_sim, "_ask", broken)
    review = call_sim.judge(call)
    call_sim.end_call(9002)
    assert review["red_flags"] == [translate(lang, f"call.trick.{call['subtype']}.{i}") for i in (1, 2)]
    assert review["what_they_gave"] == [translate(lang, "callapi.gave_number")]
    assert not any(f.startswith("call.") for f in review["red_flags"])


def test_call_locale_files_match():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent / "app" / "locales"
    files = {c: json.loads((root / c / "call.json").read_text(encoding="utf-8")) for c in ("en", "zh", "ms", "ta")}
    import re

    for code, data in files.items():
        assert data.keys() == files["en"].keys(), code
        assert all(k.startswith(("call.", "callapi.")) for k in data), code
        for key, text in data.items():
            assert set(re.findall(r"\{(\w+)\}", text)) == set(re.findall(r"\{(\w+)\}", files["en"][key])), (code, key)
    for scenario in call_sim.SCAM_SCENARIOS + call_sim.REAL_SCENARIOS:
        assert f"call.trick.{scenario[0]}.1" in files["en"] and f"call.trick.{scenario[0]}.2" in files["en"]


def test_link_glued_to_chinese_text_is_cleaned():
    # needs the validators._DOMAIN_RE fix for non-English text (agent 4)
    line = call_sim.clean_line("请到harbor-pay.com查看，或访问harborbank.example了解")
    assert "harbor-pay.com" not in line and "harborbank.example" in line

# ---- fixer B: masking and strict parsing ----

@pytest.mark.parametrize("text", ["it is 1,2,3,4,5,6", "pin 1/2/3/4", "code 4.5.6.7", "num 12 34-56.78",
                                  "my cvv is 123", "the 3-digit security code is 987", "CVC 456 ok"])
def test_separated_digits_and_cvv_are_hidden(text):
    masked, hidden = call_sim.mask_numbers(text)
    assert hidden and not any(d in masked for d in ("1,2", "1/2", "4.5", "123", "987", "456", "34-56"))


@pytest.mark.parametrize("text", ["I have 2 kids", "I am 67", "see you at 10:30", "it costs $5.50", "123 is my number",
                                  "I paid $1,250 today", "I have 3 kids, 2 dogs"])
def test_small_numbers_times_and_prices_stay(text):
    assert call_sim.mask_numbers(text) == (text, False)


def _call_with(monkeypatch, reply):
    import json
    monkeypatch.setattr(call_sim, "_ask", lambda s, u, m: reply if isinstance(reply, str) else json.dumps(reply))
    return call_sim.new_call(987001, "scam")


def test_null_or_empty_line_uses_fallback(monkeypatch):
    from app.i18n import translate
    for line in (None, "", "   "):
        call = _call_with(monkeypatch, {"line": line, "hang_up": False})
        assert call_sim.caller_line(call) == translate("en", "call.hello")
    call_sim.end_call(987001)


def test_hang_up_is_parsed_strictly(monkeypatch):
    for value, expected in ((True, True), ("true", True), ("false", False), ("no", False), (False, False), (None, False)):
        call = _call_with(monkeypatch, {"line": "Hi", "hang_up": value})
        call_sim.caller_line(call)
        assert bool(call.get("ended")) is expected, value
    call_sim.end_call(987001)


def test_judge_strict_bool_and_string_list(monkeypatch):
    call = _call_with(monkeypatch, {"line": "Hi"})
    call_sim.caller_line(call)
    call_sim.add_learner_line(call, "hello")
    import json
    reply = {"gave_details": "false", "what_they_gave": "my code", "red_flags": ["x"], "good_moves": [], "tip": ""}
    monkeypatch.setattr(call_sim, "_ask", lambda s, u, m: json.dumps(reply))
    out = call_sim.judge(call)
    assert out["gave_details"] is False and out["what_they_gave"] == ["my code"]
    call_sim.end_call(987001)