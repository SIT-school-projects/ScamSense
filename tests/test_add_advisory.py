"""scripts/add_advisory.py: curated official advisories. No network: page fetch and AI are faked."""
import json
from datetime import date, timedelta

import pytest

from app.ai import advisories
from scripts import add_advisory as aa

URL = "https://www.police.gov.sg/media-hub/news/2026/03/20260327_advisory_on_phishing_scams"
REPLY = json.dumps({"title": "Fake SingPost WhatsApp messages", "scam_type": "Phishing",
                    "summary": "Scammers pretend to be SingPost. Visit bad.example or call +65 9123 4567.",
                    "red_flags": ["Asks for a small fee", "Link in the message"],
                    "what_to_do": ["Do not click", "Check the official app"]})


@pytest.fixture()
def fake_ai(monkeypatch):
    seen = []
    monkeypatch.setattr(aa.llm, "adaption_complete", lambda s, u, m: seen.append(u) or REPLY)
    return seen


def test_refuses_sites_that_are_not_official():
    with pytest.raises(aa.AddError):
        aa.page_text("https://evil.example/advisory")
    with pytest.raises(aa.AddError):
        aa.build_item({"url": "https://police.gov.sg.evil.xyz/a", "published": "2026-03-27"})


def test_uses_the_excerpt_when_the_page_cannot_be_read(monkeypatch, fake_ai):
    monkeypatch.setattr(aa, "page_text", lambda url: "")
    item = aa.build_item({"url": URL, "published": "2026-03-27", "category": "social_media",
                          "title": "SingPost advisory", "excerpt": "WhatsApp messages pretend to be SingPost."})
    assert item["_from"] == "excerpt"
    assert "WhatsApp messages pretend to be SingPost" in fake_ai[0]
    assert item["published_date"] == date(2026, 3, 27)
    assert item["category"] == "social_media"
    # cleaned like the automatic board: no links or phone numbers in the text
    assert "bad.example" not in item["summary"] and "9123" not in item["summary"]


def test_page_text_is_used_and_wrapped_as_data(monkeypatch, fake_ai):
    monkeypatch.setattr(aa, "page_text", lambda url: "Official scam advisory text " * 30)
    item = aa.build_item({"url": URL, "published": "2026-03-27", "title": "T"})
    assert item["_from"] == "page"
    assert "<<<ADVISORY" in fake_ai[0] and "ADVISORY>>>" in fake_ai[0]


def test_rejects_future_dates_and_missing_text(monkeypatch, fake_ai):
    monkeypatch.setattr(aa, "page_text", lambda url: "")
    future = (date.today() + timedelta(days=3)).isoformat()
    with pytest.raises(aa.AddError):
        aa.build_item({"url": URL, "published": future, "excerpt": "x"})
    with pytest.raises(aa.AddError):
        aa.build_item({"url": URL, "published": "2026-03-27"})


def test_unknown_category_becomes_other(monkeypatch, fake_ai):
    monkeypatch.setattr(aa, "page_text", lambda url: "")
    item = aa.build_item({"url": URL, "published": "2026-03-27", "category": "weird", "excerpt": "x y z"})
    assert item["category"] == "other"


def test_page_text_ignores_soft_404s(monkeypatch):
    class R:
        status_code = 200
        is_redirect = False
        content = b"x"
        text = "<html><body>Page not found</body></html>"

    class C:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url):
            return R()

    monkeypatch.setattr(aa.httpx, "Client", C)
    assert aa.page_text(URL) == ""


def test_curated_file_is_valid_and_official():
    entries = json.loads(open("data/advisories_curated.json", encoding="utf-8").read())
    assert len(entries) >= 8
    for e in entries:
        assert advisories.host_allowed(e["url"])
        assert date.fromisoformat(e["published"]) <= date.today()
        assert e["category"] in advisories.CATEGORIES
        assert e["title"] and e["excerpt"]
