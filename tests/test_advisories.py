"""Scam Advisory Board: parsing, anti-made-up rules, storage, background refresh, page and API.
No real network: the Adaption call is faked."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from app import config, i18n
from app.ai import advisories
from app.db import Advisory

GOOD = "https://www.police.gov.sg/media-room/news/20260101_advisory"
GOOD2 = "https://www.scamshield.gov.sg/news/one"


def item(url=GOOD, **over):
    base = {"title": "Fake bank SMS", "scam_type": "Phishing", "category": "sms",
            "summary": "Scammers send texts. They ask for your OTP.", "red_flags": ["Asks for OTP", "Has a link"],
            "what_to_do": ["Do not click", "Call your bank"], "source_url": url, "published_date": "2026-01-05"}
    base.update(over)
    return base


def reply(items, results=None, annotations=None):
    """A Responses API reply: a web_search_call with `results` URLs and a message holding the JSON."""
    urls = [i["source_url"] for i in items if isinstance(i, dict) and "source_url" in i] if results is None else results
    return {
        "output": [
            {"type": "web_search_call", "action": {"sources": []}, "results": [{"url": u, "title": "x"} for u in urls]},
            {"type": "message", "content": [{"type": "output_text", "text": "x",
                                             "annotations": [{"type": "url_citation", "url": u} for u in annotations or []]}]},
        ],
        "output_text": "```json\n" + json.dumps({"advisories": items}) + "\n```",
    }


# ---------- parsing and anti-made-up rules ----------


def test_parse_keeps_a_good_item():
    out = advisories.parse_response(reply([item()]))
    assert len(out) == 1
    assert out[0]["source_url"] == GOOD and out[0]["category"] == "sms"
    assert out[0]["published_date"] == date(2026, 1, 5)


def test_invented_url_is_dropped():
    invented = item("https://www.police.gov.sg/made/up")
    assert advisories.parse_response(reply([invented, item()], results=[GOOD])) == [
        advisories.parse_response(reply([item()]))[0]]


def test_url_cited_in_annotations_counts_as_real():
    out = advisories.parse_response(reply([item()], results=[], annotations=[GOOD + "/"]))
    assert len(out) == 1


def test_non_allowlisted_domains_dropped():
    bad = [item("https://evil.example/scam"), item("https://police.gov.sg.evil.example/x"),
           item("https://notgov.sg/x"), item("javascript:alert(1)")]
    assert advisories.parse_response(reply(bad, results=[b["source_url"] for b in bad])) == []


def test_subdomain_of_allowlisted_domain_is_fine():
    assert advisories.host_allowed("https://www.mas.gov.sg/a")
    assert advisories.host_allowed("https://go.gov.sg/x")
    assert not advisories.host_allowed("ftp://mas.gov.sg/a")


@pytest.mark.parametrize("missing", ["title", "summary", "source_url"])
def test_items_missing_required_fields_dropped(missing):
    bad = item()
    bad[missing] = ""
    good = item(GOOD2)
    out = advisories.parse_response(reply([bad, good], results=[GOOD, GOOD2]))
    assert [o["source_url"] for o in out] == [GOOD2]


def test_duplicates_merged_by_url():
    out = advisories.parse_response(reply([item(), item(GOOD + "/", title="Again")]))
    assert len(out) == 1 and out[0]["title"] == "Fake bank SMS"


def test_text_is_cleaned_and_capped():
    dirty = item(summary="Call 6123 4567 or visit https://scam.example/now. See https://www.police.gov.sg/x ok. " + "a" * 900,
                 red_flags=["Text +65 9123 4567", "ok", "ok2", "ok3", "ok4", "ok5"], category="bogus",
                 published_date="not a date")
    out = advisories.parse_response(reply([dirty]))[0]
    assert "6123" not in out["summary"] and "scam.example" not in out["summary"]
    assert "https://www.police.gov.sg/x" in out["summary"]
    assert len(out["summary"]) <= advisories.LIMITS["summary"]
    assert "9123" not in out["red_flags"][0]
    assert len(out["red_flags"]) == 4
    assert out["category"] == "other" and out["published_date"] is None


def test_dates_are_not_mistaken_for_phone_numbers():
    assert advisories.clean_text("On 2026-01-05 it began", 100) == "On 2026-01-05 it began"


def test_reply_without_json_raises():
    with pytest.raises(advisories.AdvisoryError):
        advisories.parse_response({"output": [], "output_text": "sorry"})


def test_request_shape():
    req = advisories.build_request("en")
    tool = req["tools"][0]
    assert tool["type"] == "web_search"
    assert tool["filters"]["allowed_domains"] == advisories.ALLOWED_DOMAINS
    assert tool["user_location"]["country"] == "SG"
    assert req["model"] == config.ADVISORY_MODEL


def test_fetch_posts_to_responses_endpoint(monkeypatch):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k1"])
    seen = {}

    class Resp:
        status_code = 200
        text = ""

        def json(self):
            return reply([item()])

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, headers=headers, json=json)
        return Resp()

    monkeypatch.setattr(advisories.httpx, "post", fake_post)
    assert len(advisories.fetch("en")) == 1
    assert seen["url"] == "https://api.prod.adaptionlabs.ai/api/v1/responses"
    assert seen["headers"]["Authorization"] == "Bearer k1"


def test_fetch_without_key_raises(monkeypatch):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", [])
    with pytest.raises(advisories.AdvisoryError):
        advisories.fetch()


# ---------- translations ----------


def test_translate_items(monkeypatch):
    items = advisories.parse_response(reply([item()]))
    seen = {}

    def fake_complete(system, user, model):
        seen["system"] = system
        row = {"title": "T", "scam_type": "S", "summary": "Sum", "red_flags": ["a"], "what_to_do": ["b"]}
        return json.dumps({"items": [row]})

    monkeypatch.setattr(advisories.llm, "adaption_complete", fake_complete)
    out = advisories.translate_items(items, "ms")
    assert out[0]["title"] == "T"
    assert "not Indonesian" in seen["system"]


def test_translate_wrong_count_or_error_gives_none(monkeypatch):
    items = advisories.parse_response(reply([item()]))
    monkeypatch.setattr(advisories.llm, "adaption_complete", lambda *a: json.dumps({"items": []}))
    assert advisories.translate_items(items, "zh") is None

    def boom(*a):
        raise advisories.llm.LLMError("down")

    monkeypatch.setattr(advisories.llm, "adaption_complete", boom)
    assert advisories.translate_items(items, "ta") is None


# ---------- storage ----------


def test_upsert_by_source_url_keeps_other_languages(Session):
    items = advisories.parse_response(reply([item()]))
    tr = {"zh": [{"title": "中", "scam_type": "s", "summary": "x", "red_flags": [], "what_to_do": []}]}
    with Session() as db:
        advisories.upsert(db, items, tr)
        advisories.upsert(db, [{**items[0], "title": "New title"}])
        rows = db.query(Advisory).all()
    assert len(rows) == 1
    assert rows[0].content["en"]["title"] == "New title"
    assert rows[0].content["zh"]["title"] == "中"


def test_refresh_stores_all_languages(Session, monkeypatch):
    monkeypatch.setattr(advisories, "fetch", lambda lang="en": advisories.parse_response(reply([item()])))
    monkeypatch.setattr(advisories, "translate_items", lambda items, lang: [
        {**{k: items[0][k] for k in ("title", "scam_type", "summary", "red_flags", "what_to_do")}, "title": lang}])
    with Session() as db:
        assert advisories.refresh(db) == 1
        row = db.query(Advisory).one()
    assert set(row.content) == {"en", "zh", "ms", "ta"} and row.content["ta"]["title"] == "ta"


# ---------- stale check and background refresh ----------


@pytest.fixture()
def fake_thread(monkeypatch):
    calls = []
    monkeypatch.setattr(advisories, "_last_attempt", None)

    class FakeThread:
        def __init__(self, target, **kw):
            self.target = target

        def start(self):
            calls.append(1)  # never runs the real refresh; the lock stays held like a running thread

    monkeypatch.setattr(advisories.threading, "Thread", FakeThread)
    yield calls
    if advisories._lock.locked():
        advisories._lock.release()


def seed_row(Session, hours_old):
    with Session() as db:
        db.add(Advisory(source_url=GOOD, category="sms", published_date=date(2026, 1, 5),
                        content={"en": {"title": "t", "scam_type": "s", "summary": "x", "red_flags": [], "what_to_do": []}},
                        fetched_at=datetime.now(timezone.utc) - timedelta(hours=hours_old)))
        db.commit()


def test_stale_starts_exactly_one_refresh(Session, monkeypatch, fake_thread):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    seed_row(Session, 13)
    with Session() as db:
        assert advisories.refresh_if_stale(db) is True
        assert advisories.refresh_if_stale(db) is False  # one already running
    assert fake_thread == [1]


def test_empty_table_counts_as_stale(Session, monkeypatch, fake_thread):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    with Session() as db:
        assert advisories.refresh_if_stale(db) is True


def test_fresh_data_no_refresh(Session, monkeypatch, fake_thread):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    seed_row(Session, 1)
    with Session() as db:
        assert advisories.refresh_if_stale(db) is False
    assert fake_thread == []


def test_no_key_no_refresh(Session, monkeypatch, fake_thread):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", [])
    with Session() as db:
        assert advisories.refresh_if_stale(db) is False
    assert fake_thread == []


def test_failed_attempt_is_not_retried_straight_away(Session, monkeypatch, fake_thread):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    with Session() as db:
        assert advisories.refresh_if_stale(db) is True
        advisories._lock.release()  # the thread finished
        assert advisories.refresh_if_stale(db) is False
    assert fake_thread == [1]


def test_run_refresh_swallows_errors_and_releases_lock(monkeypatch):
    def boom():
        raise RuntimeError("no db")

    monkeypatch.setattr(advisories, "get_session_factory", boom)
    advisories._lock.acquire()
    advisories._run_refresh()  # must not raise
    assert not advisories._lock.locked()


# ---------- page and API ----------


@pytest.fixture()
def seeded(Session):
    seed_row(Session, 1)
    with Session() as db:
        row = db.query(Advisory).one()
        row.content = {
            "en": {"title": "Fake bank SMS", "scam_type": "Phishing", "summary": "Scammers send texts.",
                   "red_flags": ["Asks for OTP"], "what_to_do": ["Call your bank"]},
            **{lang: {"title": f"TITLE-{lang}", "scam_type": f"TYPE-{lang}", "summary": f"SUMMARY-{lang}",
                      "red_flags": [f"FLAG-{lang}"], "what_to_do": [f"DO-{lang}"]} for lang in ("zh", "ms", "ta")},
        }
        db.commit()


@pytest.mark.parametrize("lang", list(i18n.LANGS))
def test_page_in_each_language(client, seeded, lang):
    client.cookies.set("lang", lang)
    html = client.get("/advisories").text
    assert f'<html lang="{lang}"' in html
    cat = i18n.catalog(lang)
    if lang != "en":
        assert f"TITLE-{lang}" in html and f"FLAG-{lang}" in html and f"DO-{lang}" in html
    else:
        assert "Fake bank SMS" in html
    assert cat["advisory.ai_note"] in html
    assert cat["advisory.read_original"] in html
    assert f'href="{GOOD}" target="_blank" rel="noopener noreferrer"' in html
    assert 'href="/training/sms"' in html
    assert cat["advisory.published"].format(date=i18n.translate(lang, "advisory.date_format", day=5,
                                            month=cat["advisory.month_1"], year=2026)) in html
    assert cat["advisory.updated"].split("{")[0] in html


def test_page_is_public_and_plain_when_anonymous(client, seeded):
    r = client.get("/advisories")
    assert r.status_code == 200 and "has-dash" not in r.text and "<h1>" in r.text


def test_page_uses_dash_layout_for_learners(client, seeded):
    from types import SimpleNamespace

    from app.main import app
    from app.routes import pages

    app.dependency_overrides[pages.current_user_optional] = lambda: SimpleNamespace(name="Lee", role="learner", email="l@x")
    html = client.get("/advisories").text
    assert "has-dash" in html and 'href="/advisories" aria-current="page"' in html


def test_other_category_has_no_lesson_link(client, Session, seeded):
    with Session() as db:
        db.query(Advisory).one().category = "other"
        db.commit()
    assert "/training/" not in client.get("/advisories").text


def test_advisory_text_is_escaped(client, Session, seeded):
    with Session() as db:
        row = db.query(Advisory).one()
        row.content = {"en": {"title": "<script>alert(1)</script>", "scam_type": "", "summary": "<b>x</b>",
                              "red_flags": [], "what_to_do": []}}
        db.commit()
    html = client.get("/advisories").text
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html and "<b>x</b>" not in html


def test_empty_state_and_no_key(client):
    html = client.get("/advisories").text
    assert client.get("/advisories").status_code == 200
    assert i18n.catalog("en")["advisory.empty"] in html
    assert client.get("/api/advisories").json() == {"advisories": [], "updated_at": None}


def test_api_shape(client, seeded):
    client.cookies.set("lang", "ms")
    data = client.get("/api/advisories").json()
    assert data["updated_at"]
    row = data["advisories"][0]
    assert row["title"] == "TITLE-ms" and row["source_url"] == GOOD
    assert row["category"] == "sms" and row["published_date"] == "2026-01-05"
    assert set(row) >= {"title", "scam_type", "summary", "red_flags", "what_to_do", "category",
                        "source_url", "published_date"}


def test_page_shows_newest_12_only(client, Session):
    with Session() as db:
        for i in range(15):
            db.add(Advisory(source_url=f"https://www.police.gov.sg/{i}", category="other",
                            published_date=date(2026, 1, 1) + timedelta(days=i),
                            content={"en": {"title": f"Item {i}", "scam_type": "", "summary": "s",
                                            "red_flags": [], "what_to_do": []}}))
        db.commit()
    items = client.get("/api/advisories").json()["advisories"]
    assert len(items) == 12 and items[0]["title"] == "Item 14"


def test_card_links_are_buttons(client, seeded):
    """The source link and the lesson link are real buttons (9 Dec), and the source opens in a new tab."""
    html = client.get("/advisories").text
    assert f'href="{GOOD}" target="_blank" rel="noopener noreferrer" class="button advisory-btn"' in html
    assert 'href="/training/sms" class="button button--secondary advisory-btn"' in html
    assert i18n.catalog("en")["advisory.new_tab"] in html
