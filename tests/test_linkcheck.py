"""Link and phone number analysis (app/ai/linkcheck.py). No network: the Adaption search is faked."""
import httpx
import pytest

from app import config
from app.ai import linkcheck as lc


def one(text):
    links = lc.analyze(text)["links"]
    assert len(links) == 1, links
    return links[0]


def codes(link):
    return {f["code"] for f in link["findings"]}


def param(link, code):
    return next(f["param"] for f in link["findings"] if f["code"] == code)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    lc.clear_cache()
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", [])

    def no_http(*a, **k):
        raise AssertionError("unexpected HTTP call")

    monkeypatch.setattr(httpx, "post", no_http)
    monkeypatch.setattr(httpx, "get", no_http)
    yield
    lc.clear_cache()


# ---------- extraction ----------


@pytest.mark.parametrize("text, host", [
    ("go to https://evil.example.xyz/a now", "evil.example.xyz"),
    ("go to evil-site.xyz/login now", "evil-site.xyz"),
    ("visit www.dbs.com.sg today", "www.dbs.com.sg"),
    ("click dbs[.]com now", "dbs.com"),
    ("click dbs(dot)com now", "dbs.com"),
    ("click hxxps://dbs-login[.]xyz/x", "dbs-login.xyz"),
    ("请点击https://bad-site.xyz/path链接", "bad-site.xyz"),
    ("请点击bad-site.xyz/path", "bad-site.xyz"),
    ("பாருங்கள்bad-site.xyz", "bad-site.xyz"),
    ("see https://bad-site.xyz/a.", "bad-site.xyz"),
    ("(see bad-site.xyz)", "bad-site.xyz"),
    ("open HTTP://BAD-Site.XYZ:8080/x?y=1", "bad-site.xyz"),
    ("go http://192.168.0.1/login", "192.168.0.1"),
])
def test_extraction(text, host):
    assert one(text)["host"] == host


def test_things_that_are_not_links():
    assert lc.analyze("Mr.Tan said hi, e.g. at 3.5 pm. Mail me@dbs.com")["links"] == []


def test_caps_and_url_length():
    text = " ".join(f"https://site{i}.xyz" for i in range(9))
    assert len(lc.analyze(text)["links"]) == lc.MAX_LINKS
    assert len(lc.extract_urls("https://a.xyz/" + "x" * 1000)[0]) <= lc.MAX_URL_CHARS
    assert len(lc.analyze(" ".join(f"+65 9123 {4000 + i}" for i in range(9)))["phones"]) == lc.MAX_PHONES


def test_duplicates_collapse():
    assert len(lc.analyze("evil.xyz and EVIL.xyz and https://evil.xyz")["links"]) == 2  # same host, different scheme


# ---------- parsing ----------


@pytest.mark.parametrize("host, registered", [
    ("www.dbs.com.sg", "dbs.com.sg"), ("a.b.singpass.gov.sg", "singpass.gov.sg"),
    ("evil.co.uk", "evil.co.uk"), ("x.y.evil.xyz", "evil.xyz"), ("dbs.com", "dbs.com"),
])
def test_registered_domain(host, registered):
    assert lc.registered_domain(host) == registered


def test_parse_pieces():
    p = lc.parse_url("http://user:pw@Sub.Evil.xyz.:81/a/b?c=1")
    assert p["scheme"] == "http" and p["host"] == "sub.evil.xyz" and p["registered_domain"] == "evil.xyz"
    assert p["subdomain"] == "sub" and p["path"] == "/a/b?c=1" and p["userinfo"] == "user:pw"


# ---------- findings ----------


def test_ip_address_and_obfuscated_ip():
    assert "ip_address" in codes(one("http://192.168.1.5/x"))
    p = lc.parse_url("http://3232235777/x")
    assert p["is_ip"] and "ip_address" in {f["code"] for f in lc.link_findings(p)}


def test_punycode():
    assert "punycode" in codes(one("https://xn--dbs-9ua.com/login"))
    assert "punycode" in {f["code"] for f in lc.link_findings(lc.parse_url("https://dbs\u0430.com"))}


@pytest.mark.parametrize("domain, real", [
    ("paypa1.com", "paypal.com"), ("rnicrosoft.com", "microsoft.com"), ("d8s.com.sg", "dbs.com.sg"),
    ("dbss.com.sg", "dbs.com.sg"), ("goog1e.com", "google.com"), ("0cbc.com", "ocbc.com"),
])
def test_lookalike(domain, real):
    link = one(f"https://{domain}/")
    if real:
        assert "lookalike" in codes(link) and param(link, "lookalike") == real and link["verdict"] == "danger"
    else:
        assert "lookalike" not in codes(link)


def test_unrelated_domain_is_not_a_lookalike():
    assert "lookalike" not in codes(one("https://some-shop.org/"))
    assert "lookalike" not in codes(one("https://pineapple-recipes.org/"))


def test_exact_brand_is_not_a_lookalike():
    assert "lookalike" not in codes(one("https://www.dbs.com.sg/"))


@pytest.mark.parametrize("url", [
    "https://dbs.com.sg.secure-login.xyz/x", "https://dbs.evil.com/", "https://dbs-sg-secure.com/login",
    "https://evil.com/dbs/login", "https://iras.gov.sg.evil.top/",
])
def test_brand_elsewhere(url):
    link = one(url)
    assert "brand_elsewhere" in codes(link) and link["verdict"] == "danger"


def test_brand_in_a_news_path_is_not_danger():
    assert "brand_elsewhere" not in codes(one("https://news-site.com/articles/dbs-profits-rise"))
    assert "brand_elsewhere" not in codes(one("https://www.google.com/search?q=dbs+login"))


def test_at_sign():
    link = one("http://www.dbs.com.sg@evil-host.com/x")
    assert "at_sign" in codes(link) and link["host"] == "evil-host.com" and "dbs" not in link["display"]


@pytest.mark.parametrize("url, code", [
    ("https://bit.ly/3abc", "shortener"), ("https://tinyurl.com/x", "shortener"),
    ("https://shop-now.xyz/", "suspicious_tld"), ("http://example.org/", "no_https"),
    ("https://a.b.c.d.example.org/", "many_subdomains"),
    ("https://x7k2m9q4w8z1p3.example.org/", "long_random"), ("https://my-free-gift-card-now.org/", "long_random"),
])
def test_warning_codes(url, code):
    link = one(url)
    assert code in codes(link) and link["verdict"] in ("warning", "danger")


def test_gov_sg_and_known_brand_are_info_only():
    link = one("https://www.cpf.gov.sg/member")
    assert codes(link) == {"gov_sg", "known_brand"} and link["verdict"] == "info"
    assert param(link, "known_brand") == "CPF"
    assert "gov_sg" not in codes(one("https://evilgov.sg/"))
    assert "gov_sg" not in codes(one("https://gov.sg.evil.xyz/"))


def test_unknown_is_never_safe():
    link = one("https://some-shop.org/about")
    assert link["verdict"] == "unknown" and not link["findings"]
    assert "safe" not in str(lc.analyze("https://some-shop.org/about")).lower()


def test_message_brand_mismatch():
    link = one("DBS: please check https://some-shop.org/about")
    assert ("message_brand_mismatch", "DBS") in {(f["code"], f["param"]) for f in link["findings"]}
    assert link["verdict"] == "warning"
    assert "message_brand_mismatch" not in codes(one("DBS: please check https://www.dbs.com.sg/about"))
    assert "message_brand_mismatch" not in codes(one("CPF: see https://www.iras.gov.sg/"))
    assert "message_brand_mismatch" not in codes(one("Grab this https://some-shop.org/"))  # common word


def test_verdict_levels():
    assert lc.verdict_of([]) == "unknown"
    assert lc.verdict_of([{"code": "known_brand", "param": "DBS"}]) == "info"
    assert lc.verdict_of([{"code": "known_brand", "param": "DBS"}, {"code": "no_https", "param": None}]) == "warning"
    assert lc.verdict_of([{"code": "no_https", "param": None}, {"code": "at_sign", "param": None}]) == "danger"


def test_display_is_defanged_and_short():
    link = one("https://bad-site.xyz/" + "a" * 100 + ".html")
    d = link["display"]
    assert d.startswith("hxxps://bad-site[.]xyz/") and "." not in d.replace("[.]", "") and d.endswith("…")
    assert len(d) <= len("hxxps://bad-site[.]xyz") + lc.PATH_DISPLAY_CHARS + 1
    assert "://" in d and "http" not in d.replace("hxxp", "")
    assert one("http://bad-site.xyz")["display"] == "hxxp://bad-site[.]xyz"
    assert one("bad-site.xyz")["display"] == "bad-site[.]xyz"


def test_prompt_notes():
    notes = lc.prompt_notes(lc.analyze("see paypa1.com or call +44 20 7946 0958"))
    assert "lookalike: paypal.com" in notes and "overseas" in notes and "7946" not in notes


# ---------- phones ----------


@pytest.mark.parametrize("text, display, code", [
    ("call +65 9123 4567", "+65 •••• 4567", "sg_mobile"),
    ("call 9123 4567", "•••• 4567", "sg_mobile"),
    ("call 6123-4567.", "•••• 4567", "sg_landline"),
    ("call 65 81234567", "+65 •••• 4567", "sg_mobile"),
    ("call 1800 123 4567", "•••• 4567", "sg_toll_free"),
    ("call +44 20 7946 0958", "+44 •••• 0958", "overseas"),
    ("call 0044 20 7946 0958", "+44 •••• 0958", "overseas"),
    ("call +1 (415) 555-2671", "+1 •••• 2671", "overseas"),
    ("call 3123 4567", "•••• 4567", "unusual"),
    ("call +65 1234 567", "+65 •••• 4567", "unusual"),
    ("请拨打+65 9123 4567联系", "+65 •••• 4567", "sg_mobile"),
])
def test_phone_codes_and_masking(text, display, code):
    phones = lc.analyze(text)["phones"]
    assert len(phones) == 1, phones
    assert phones[0]["display"] == display and phones[0]["findings"][0]["code"] == code
    assert len([c for c in phones[0]["display"] if c.isdigit()]) <= 6  # only the last 4 digits (and the country code)


def test_phone_params_and_verdicts():
    p = {x["findings"][0]["code"]: x for x in lc.analyze("+44 20 7946 0958, 9123 4567, 1799").get("phones")}
    assert p["overseas"]["findings"][0]["param"] == "+44" and p["overseas"]["verdict"] == "warning"
    assert p["sg_mobile"]["verdict"] == "unknown"
    assert p["hotline_1799"]["verdict"] == "info" and p["hotline_1799"]["display"] == "1799"


def test_not_phones():
    assert lc.analyze("on 2024-05-12 pay $1000000 ref 12345678 code 123456")["phones"] == []


# ---------- official-source search ----------


def search_reply(url, title="Scam alert", text=""):
    return {"output": [{"type": "web_search_call", "results": [{"url": url, "title": title, "text": text}]}]}


def test_search_counts_only_real_matches(monkeypatch):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    good = "https://www.police.gov.sg/Media-Room/News/scam"
    replies = iter([
        search_reply(good, text="Fake site dbs-sg-secure.com reported"),   # official + names the domain
        search_reply(good, text="General advice, no domain here"),          # official, domain absent
        search_reply("https://evil.example/x", text="dbs-sg-secure.com"),   # domain present, not official
    ])
    monkeypatch.setattr(lc, "_call_search", lambda payload: next(replies))
    assert lc.search_official("dbs-sg-secure.com") == good
    assert lc.search_official("other-a.xyz") is None
    assert lc.official_match({"output": [{"type": "message", "content": [{"annotations": [
        {"type": "url_citation", "url": good, "title": "Alert about evil.xyz"}]}]}]}, "evil.xyz") == good


def test_search_finding_added_with_param(monkeypatch):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    good = "https://www.scamshield.gov.sg/alerts/1"
    monkeypatch.setattr(lc, "_call_search", lambda p: search_reply(good, text="beware some-shop.org"))
    analysis = lc.analyze("see https://some-shop.org/about")
    lc.finish_search(analysis, lc.start_search(analysis))
    link = analysis["links"][0]
    assert ("reported_official", good) in {(f["code"], f["param"]) for f in link["findings"]}
    assert link["verdict"] == "danger"


def test_search_skipped_without_key_and_for_known_domains(monkeypatch):
    analysis = lc.analyze("see https://some-shop.org/about")
    assert lc.start_search(analysis) == {}  # no key
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    assert lc.search_targets(lc.analyze("https://www.dbs.com.sg https://x.gov.sg https://bit.ly/a http://1.2.3.4")) == []
    many = lc.analyze("https://a-one.org https://b-two.org https://c-three.org")
    assert lc.search_targets(many) == ["a-one.org", "b-two.org"]


def test_search_failure_gives_no_finding_and_is_not_cached(monkeypatch):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    calls = []

    def boom(payload):
        calls.append(1)
        raise httpx.ConnectError("down")

    monkeypatch.setattr(lc, "_call_search", boom)
    assert lc.search_official("some-shop.org") is None
    assert lc.search_official("some-shop.org") is None
    assert len(calls) == 2


def test_search_is_cached_for_six_hours(monkeypatch):
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    calls = []
    monkeypatch.setattr(lc, "_call_search", lambda p: calls.append(1) or search_reply("https://x.example"))
    lc.search_official("some-shop.org")
    lc.search_official("some-shop.org")
    assert len(calls) == 1
    lc._cache["some-shop.org"] = (lc._cache["some-shop.org"][0] - lc.CACHE_SECONDS - 1, None)
    lc.search_official("some-shop.org")
    assert len(calls) == 2


def test_search_payload_is_limited_to_official_sites():
    tool = lc._search_payload("evil.xyz")["tools"][0]
    assert tool["type"] == "web_search" and tool["user_location"]["country"] == "SG"
    assert tool["filters"]["allowed_domains"] == lc.OFFICIAL_SITES


def test_only_the_adaption_url_is_ever_posted(monkeypatch):
    """The submitted host is never contacted: the one HTTP call goes to the Adaption URL."""
    monkeypatch.setattr(config, "ADAPTION_API_KEYS", ["k"])
    urls = []

    class Resp:
        status_code = 200

        def json(self):
            return {"output": []}

    monkeypatch.setattr(httpx, "post", lambda url, **kw: urls.append(url) or Resp())
    analysis = lc.analyze("see https://evil-host.xyz/login and http://10.0.0.1/x and bit.ly/a")
    lc.finish_search(analysis, lc.start_search(analysis))
    assert urls == [lc.advisories.RESPONSES_URL]


# ---- fixer B: IP validation, cache cap ----

@pytest.mark.parametrize("text", ["on 15.03.24.10 we met", "version 10.20.30.400 is out", "build 1.2.3.4 done",
                                  "see 10.20.30.400/login", "date 15.03.24.10/5"])
def test_dates_and_versions_are_not_ip_links(text):
    assert lc.extract_urls(text) == []


@pytest.mark.parametrize("text, host", [("go to http://192.168.1.10/login", "192.168.1.10"),
                                        ("pay at 8.8.8.8/pay now", "8.8.8.8")])
def test_real_ip_links_are_found(text, host):
    urls = lc.extract_urls(text)
    assert len(urls) == 1 and lc.parse_url(urls[0])["host"] == host and lc.parse_url(urls[0])["is_ip"]


def test_search_cache_is_capped(monkeypatch):
    monkeypatch.setattr(lc, "_call_search", lambda payload: {})
    monkeypatch.setattr(lc, "official_match", lambda data, domain: None)
    lc.clear_cache()
    for i in range(lc.CACHE_MAX + 25):
        lc.search_official(f"d{i}.example")
    assert len(lc._cache) == lc.CACHE_MAX
    assert "d0.example" not in lc._cache and f"d{lc.CACHE_MAX + 24}.example" in lc._cache
    lc.clear_cache()