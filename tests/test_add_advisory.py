"""scripts/add_advisory.py: curated official advisories. No network: page fetch and AI are faked."""
import json
from datetime import date, timedelta

import pytest

from app.ai import advisories
from app.ai import advisory_pages as aa

URL = "https://www.police.gov.sg/media-hub/news/2026/03/20260327_advisory_on_phishing_scams"
REPLY = json.dumps({"is_scam_advisory": True, "title": "Fake SingPost WhatsApp messages", "scam_type": "Phishing",
                    "summary": "Scammers pretend to be SingPost. Visit bad.example or call +65 9123 4567.",
                    "red_flags": ["Asks for a small fee", "Link in the message"],
                    "what_to_do": ["Do not click", "Check the official app"]})


@pytest.fixture()
def fake_ai(monkeypatch):
    seen = []
    monkeypatch.setattr(aa.llm, "adaption_complete", lambda s, u, m: seen.append(u) or REPLY)
    return seen


def test_refuses_sites_that_are_not_official():
    with pytest.raises(aa.PageError):
        aa.page_text("https://evil.example/advisory")
    with pytest.raises(aa.PageError):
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
    with pytest.raises(aa.PageError):
        aa.build_item({"url": URL, "published": future, "excerpt": "x"})
    with pytest.raises(aa.PageError):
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


# ---------- automatic discovery from the police sitemap (web search is disabled) ----------

SITEMAP = """<?xml version="1.0"?><urlset>
<url><loc>https://www.police.gov.sg/media-hub/news/2026/12/20261202_police_advisory_on_business_email_compromise_scams</loc></url>
<url><loc>https://www.police.gov.sg/media-hub/news/2026/11/20261114_police_advisory_on_phishing_scams_via_apple_imessage</loc></url>
<url><loc>https://www.police.gov.sg/media-hub/news/2026/12/20261203_police_investigate_257_scammers_and_money_mules</loc></url>
<url><loc>https://www.police.gov.sg/media-hub/news/2026/03/20260327_advisory_on_phishing_scams_involving_whatsapp</loc></url>
<url><loc>https://www.police.gov.sg/media-hub/news/2024/01/20240105_police_advisory_on_old_scams</loc></url>
<url><loc>https://www.police.gov.sg/media-hub/news/2026/11/20261106_police_advisory_for_deepavali_eve_celebrations_in_little_india</loc></url>
<url><loc>https://www.police.gov.sg/media-hub/news/2026/04/20260411_advisory_on_public_assembly_on_11_april_2026</loc></url>
<url><loc>https://www.police.gov.sg/media-hub/news/2027/01/20270105_police_advisory_on_future_scams</loc></url>
<url><loc>https://evil.example/media-hub/news/2026/12/20261201_police_advisory_on_fake</loc></url>
</urlset>"""


def test_discover_keeps_recent_official_advisories_newest_first(monkeypatch):
    monkeypatch.setattr(aa, "_get", lambda url, max_bytes: SITEMAP if url == aa.SITEMAP_URL else "")
    found = aa.discover(today=date(2026, 12, 9))
    assert [e["published"] for e in found] == ["2026-12-02", "2026-11-14", "2026-03-27"]
    assert all(advisories.host_allowed(e["url"]) for e in found)          # no evil.example
    assert not any("investigate" in e["url"] for e in found)              # arrests are not advisories
    assert found[0]["title"].startswith("Police advisory on business email")


def test_discover_returns_nothing_when_the_sitemap_is_unreadable(monkeypatch):
    monkeypatch.setattr(aa, "_get", lambda url, max_bytes: "")
    assert aa.discover() == []


def test_refresh_falls_back_to_the_sitemap_when_web_search_fails(Session, monkeypatch):
    from app.db import Advisory

    def no_search(lang="en"):
        raise advisories.AdvisoryError("Adaption error 400: web_search (disabled)")

    monkeypatch.setattr(advisories, "fetch", no_search)
    monkeypatch.setattr(aa, "_get", lambda url, max_bytes: SITEMAP if url == aa.SITEMAP_URL else "")
    monkeypatch.setattr(aa, "page_text", lambda url: "Official scam advisory text " * 30)
    monkeypatch.setattr(aa.llm, "adaption_complete", lambda s, u, m: REPLY)
    monkeypatch.setattr(advisories, "translate_items", lambda items, lang: None)
    with Session() as db:
        db.add(Advisory(source_url=aa.advisories.normalize_url(
            "https://www.police.gov.sg/media-hub/news/2026/12/20261202_police_advisory_on_business_email_compromise_scams"),
            category="email", content={"en": {"title": "x", "scam_type": "x", "summary": "x",
                                               "red_flags": [], "what_to_do": []}}))
        db.commit()
        assert advisories.refresh_from_sitemap(db, limit=1) == 1          # only new ones, capped
        urls = sorted(r.source_url for r in db.query(Advisory).all())
    assert len(urls) == 2 and any("20261114" in u for u in urls)


def test_sitemap_refresh_raises_when_nothing_new(Session, monkeypatch):
    monkeypatch.setattr(aa, "_get", lambda url, max_bytes: "")
    with Session() as db, pytest.raises(advisories.AdvisoryError):
        advisories.refresh_from_sitemap(db)


def test_get_never_requests_other_sites():
    with pytest.raises(aa.PageError):
        aa._get("https://evil.example/sitemap.xml", 1000)


def test_non_scam_advisories_are_not_discovered(monkeypatch):
    """Regression (9 Dec): the Deepavali celebrations advisory was summarised as a scam warning."""
    monkeypatch.setattr(aa, "_get", lambda url, max_bytes: SITEMAP if url == aa.SITEMAP_URL else "")
    urls = " ".join(e["url"] for e in aa.discover(today=date(2026, 12, 9)))
    assert "deepavali" not in urls and "public_assembly" not in urls


def test_page_without_scam_wording_is_rejected(monkeypatch):
    class R:
        status_code = 200
        is_redirect = False
        content = b"x"
        text = "<html><body>" + "Police advisory on road closures and crowd control for the festival. " * 20 + "</body></html>"

    class C:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, url): return R()

    monkeypatch.setattr(aa.httpx, "Client", C)
    assert aa.page_text(URL) == ""


def test_model_must_confirm_it_is_a_scam_advisory(monkeypatch):
    monkeypatch.setattr(aa.llm, "adaption_complete",
                        lambda s, u, m: json.dumps({"is_scam_advisory": False, "title": "Festival", "summary": "Crowds."}))
    with pytest.raises(aa.PageError, match="not a scam advisory"):
        aa.summarise("Deepavali", "Festival crowd advisory")
    assert "is_scam_advisory" in aa.USER
