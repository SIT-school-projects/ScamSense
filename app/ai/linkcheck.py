"""Static checks of the links and phone numbers in a message, for POST /api/check.

RESPONSE SHAPE (added to the /api/check response; the page translates the codes):

    "links":  [{"display": "hxxps://dbs-sg-secure[.]com/login",   # defanged, never clickable
                "host": "dbs-sg-secure.com",                      # lowercase, no port, no user@
                "registered_domain": "dbs-sg-secure.com",
                "verdict": "danger" | "warning" | "info" | "unknown",
                "findings": [{"code": str, "param": str | null}, ...]}],     # at most 5 links
    "phones": [{"display": "+65 •••• 1234",                       # all but the last 4 digits masked
                "verdict": "warning" | "info" | "unknown",
                "findings": [{"code": str, "param": str | null}, ...]}]      # at most 5 numbers

Link codes. danger: ip_address, punycode, lookalike (param = the real domain), brand_elsewhere
(param = brand), at_sign, reported_official (param = official source URL).
warning: shortener, suspicious_tld, no_https, many_subdomains, long_random,
message_brand_mismatch (param = brand). info: gov_sg, known_brand (param = brand).
"unknown" means "no red flag found". It does NOT mean safe: scammers can quote real links,
and a real-looking domain can still be in a scam message.

Phone codes: sg_mobile, sg_landline, sg_toll_free, hotline_1799 (info), overseas (warning,
param = "+44"), unusual (warning). A Singapore number does NOT make a message safe: numbers
can be spoofed and +65 numbers are common in scams.

SECURITY: the submitted URL is untrusted. This module NEVER fetches, opens, resolves or follows
it (no HTTP to it, no DNS, no redirect expansion). Everything is string analysis. The one network
call is an optional Adaption web search ABOUT the domain, limited to official Singapore sites.
Nothing is stored or logged.
"""
import ipaddress
import logging
import re
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor

import httpx

from app import config
from app.ai import advisories, llm

log = logging.getLogger(__name__)

MAX_LINKS = 5
MAX_PHONES = 5
MAX_URL_CHARS = 300
PATH_DISPLAY_CHARS = 40
SEARCH_DOMAINS = 2
SEARCH_TIMEOUT = 12
CACHE_SECONDS = 6 * 3600
OFFICIAL_SITES = ["police.gov.sg", "scamshield.gov.sg", "scamalert.sg", "mas.gov.sg", "gov.sg"]

DANGER = {"ip_address", "punycode", "lookalike", "brand_elsewhere", "at_sign", "reported_official"}
WARNING = {"shortener", "suspicious_tld", "no_https", "many_subdomains", "long_random",
           "message_brand_mismatch"}
INFO = {"gov_sg", "known_brand"}

# Best-effort list of real Singapore-relevant official domains. Only used for lookalike detection
# and for context ("this is the brand's real domain"). It is NOT a safe list.
BRANDS = [  # (name, token, domains)
    ("Singpass", "singpass", ["singpass.gov.sg"]),
    ("CPF", "cpf", ["cpf.gov.sg"]),
    ("IRAS", "iras", ["iras.gov.sg"]),
    ("Police", "police", ["police.gov.sg"]),
    ("ScamShield", "scamshield", ["scamshield.gov.sg"]),
    ("ICA", "ica", ["ica.gov.sg"]),
    ("MOM", "mom", ["mom.gov.sg"]),
    ("HDB", "hdb", ["hdb.gov.sg"]),
    ("DBS", "dbs", ["dbs.com.sg", "dbs.com"]),
    ("POSB", "posb", ["posb.com.sg"]),
    ("OCBC", "ocbc", ["ocbc.com"]),
    ("UOB", "uob", ["uob.com.sg"]),
    ("SingPost", "singpost", ["singpost.com"]),
    ("Singtel", "singtel", ["singtel.com"]),
    ("StarHub", "starhub", ["starhub.com"]),
    ("M1", "m1", ["m1.com.sg"]),
    ("Simba", "simba", ["simba.sg"]),
    ("Carousell", "carousell", ["carousell.sg", "carousell.com"]),
    ("Shopee", "shopee", ["shopee.sg"]),
    ("Lazada", "lazada", ["lazada.sg"]),
    ("Grab", "grab", ["grab.com"]),
    ("PayPal", "paypal", ["paypal.com"]),
    ("Apple", "apple", ["apple.com"]),
    ("iCloud", "icloud", ["icloud.com"]),
    ("Google", "google", ["google.com"]),
    ("Microsoft", "microsoft", ["microsoft.com"]),
    ("WhatsApp", "whatsapp", ["whatsapp.com"]),
    ("Facebook", "facebook", ["facebook.com"]),
    ("Instagram", "instagram", ["instagram.com"]),
    ("Telegram", "telegram", ["telegram.org"]),
    ("Netflix", "netflix", ["netflix.com"]),
    ("Amazon", "amazon", ["amazon.sg"]),
]
KNOWN_DOMAINS = {d: name for name, _, domains in BRANDS for d in domains}
GOV_BRANDS = {name for name, _, domains in BRANDS if all(d.endswith(".gov.sg") for d in domains)}
# Words too common to count as a brand when they appear in a sentence or a domain name.
AMBIGUOUS_TOKENS = {"m1", "mom", "ica", "grab", "police"}
LURE_WORDS = {"login", "signin", "verify", "verification", "secure", "security", "account", "update",
              "confirm", "pay", "payment", "otp", "bank", "banking", "auth", "password", "refund",
              "claim", "unlock", "suspend", "suspended", "locked"}

SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "cutt.ly", "shorturl.at",
              "rb.gy", "tiny.cc", "s.id", "linktr.ee", "buff.ly", "rebrand.ly", "t.ly", "bit.do",
              "lnkd.in", "shorte.st", "v.gd", "tr.ee", "qr.net"}
SUSPICIOUS_TLDS = {"xyz", "top", "icu", "click", "buzz", "shop", "live", "online", "site", "info", "cc",
                   "tk", "ml", "ga", "cf", "gq", "vip", "work", "loan", "rest", "club", "link",
                   "monster", "fit", "cyou", "sbs", "bond", "cam", "support", "store", "website"}
MULTI_SUFFIXES = {"com.sg", "gov.sg", "edu.sg", "org.sg", "net.sg", "per.sg", "co.uk", "org.uk",
                  "gov.uk", "ac.uk", "com.my", "gov.my", "com.au", "gov.au", "co.in", "com.cn",
                  "com.hk", "co.id", "co.th", "com.ph", "com.tw", "co.jp", "co.kr", "com.vn",
                  "com.br", "co.nz"}
# TLDs accepted for a bare domain with no scheme ("dbs.com"). Limited so "Mr.Tan" is not a link.
BARE_TLDS = sorted(SUSPICIOUS_TLDS | {"com", "net", "org", "gov", "edu", "sg", "my", "uk", "au", "cn",
                                      "in", "hk", "tw", "jp", "kr", "id", "th", "vn", "ph", "us", "co",
                                      "me", "ly", "to", "io", "ai", "tv", "ws", "app", "dev", "biz",
                                      "pro", "cloud", "tech", "ru", "de", "fr", "nl", "ng", "pk", "bd",
                                      "xyz"}, key=len, reverse=True)

# ---------- extraction ----------

_URL_CHARS = r"A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%\u00a0-\u024f\u0370-\u04ff"
_SCHEME_RE = re.compile(rf"(?<![A-Za-z0-9])https?://[{_URL_CHARS}]+", re.I)
_BARE_RE = re.compile(
    r"(?<![A-Za-z0-9@._\-/])(?:www\.)?(?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+"
    rf"(?:{'|'.join(BARE_TLDS)})(?![A-Za-z0-9\-@])(?::\d{{1,5}})?(?:/[{_URL_CHARS}]*)?", re.I)
# Only real IPv4 addresses (each octet 0-255, no leading zeros) written like a URL host, i.e.
# followed by a :port or a /path. Dates and versions such as 15.03.24.10 are not links.
_OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
_IP_RE = re.compile(rf"(?<![\d.]){_OCTET}(?:\.{_OCTET}){{3}}(?![\d@]|\.\d)"
                    rf"(?::\d{{1,5}}(?:/[{_URL_CHARS}]*)?|/[{_URL_CHARS}]*)")
_DOT_RE = re.compile(r"\s?[\[({]\s*(?:\.|dot)\s*[\])}]\s?", re.I)
_HXXP_RE = re.compile(r"(?<![A-Za-z0-9])hxxp(s?)(?:\[:\]|:)?(?:\[:\]|//)", re.I)
_NUMERIC_HOST_RE = re.compile(r"^(?:0x[0-9a-f]+|\d+)(?:\.(?:0x[0-9a-f]+|\d+)){0,3}$", re.I)
_HOST_RE = re.compile(r"^[^\s/\\?#@]+$")


def refang(text: str) -> str:
    """Undo common obfuscation: dbs[.]com, dbs(dot)com, hxxps://."""
    text = _HXXP_RE.sub(lambda m: f"http{m.group(1)}://", text)
    return _DOT_RE.sub(".", text)


def extract_urls(text: str) -> list[str]:
    """Links and bare domains in text order, ASCII-boundary safe next to Chinese or Tamil text."""
    text = refang(text or "")
    spans: list[tuple[int, str]] = []
    blank = list(text)
    for pattern in (_SCHEME_RE, _BARE_RE, _IP_RE):
        current = "".join(blank)
        for m in pattern.finditer(current):
            spans.append((m.start(), m.group(0)))
            for i in range(m.start(), m.end()):
                blank[i] = " "
    out, seen = [], set()
    for _, raw in sorted(spans):
        url = raw.rstrip(".,;:!?'\"*>")
        while url.endswith(")") and "(" not in url or url.endswith("]") and "[" not in url:
            url = url[:-1].rstrip(".,;:!?'\"*>")
        url = url[:MAX_URL_CHARS]
        if url and url.lower() not in seen:
            seen.add(url.lower())
            out.append(url)
    return out


# ---------- parsing ----------


def parse_url(raw: str) -> dict | None:
    """{scheme, host, registered_domain, subdomain, path, userinfo, is_ip} from string analysis
    only. Returns None when it does not look like a host."""
    raw = raw.strip()[:MAX_URL_CHARS]
    scheme = None
    m = re.match(r"(?i)(https?)://", raw)
    if m:
        scheme, raw = m.group(1).lower(), raw[m.end():]
    cut = len(raw)
    for ch in "/?#\\":
        i = raw.find(ch)
        if i != -1:
            cut = min(cut, i)
    authority, path = raw[:cut], raw[cut:]
    userinfo = None
    if "@" in authority:
        userinfo, _, authority = authority.rpartition("@")
    host = authority
    if host.startswith("["):  # IPv6 literal
        host = host.split("]")[0].lstrip("[")
    else:
        host = re.sub(r":\d{0,5}$", "", host)
    host = host.lower().rstrip(".")
    if not host or not _HOST_RE.match(host):
        return None
    is_ip = _is_ip(host)
    if not is_ip and ("." not in host or host.rsplit(".", 1)[1].isdigit()):
        return None
    registered = host if is_ip else registered_domain(host)
    sub = "" if is_ip or registered == host else host[: -len(registered) - 1]
    return {"scheme": scheme, "host": host, "registered_domain": registered, "subdomain": sub,
            "path": path, "userinfo": userinfo, "is_ip": is_ip}


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        # also the obfuscated forms: 3232235777, 0xC0A80001, 192.0x2.1.1
        return bool(_NUMERIC_HOST_RE.match(host)) and (host.count(".") == 3 or "." not in host)


def registered_domain(host: str) -> str:
    """Best-effort eTLD+1 (small built-in suffix list, no dependency)."""
    labels = host.split(".")
    if len(labels) <= 2:
        return host
    if ".".join(labels[-2:]) in MULTI_SUFFIXES:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def is_gov_sg(registered: str) -> bool:
    return registered.endswith(".gov.sg")


def is_official(registered: str) -> bool:
    return registered in KNOWN_DOMAINS or is_gov_sg(registered)


# ---------- link findings ----------


def _edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _canon(text: str) -> str:
    """Fold look-alike characters: rn->m, vv->w, 0->o, 1->l, 5->s."""
    return text.replace("rn", "m").replace("vv", "w").translate(str.maketrans("015", "ols"))


def lookalike_of(registered: str) -> str | None:
    """The known domain this one imitates (one edit away, or a digit/letter swap), or None."""
    if registered in KNOWN_DOMAINS or is_gov_sg(registered):
        return None
    for real in KNOWN_DOMAINS:
        if _canon(registered) == _canon(real) or (len(real) >= 9 and _edit_distance(registered, real) == 1):
            return real
    return None


def _tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9]+", text.lower()) if t}


def brand_elsewhere(parsed: dict) -> str | None:
    """A known brand named in the subdomain, the domain name or (with a lure word) the path of a
    domain that is not the brand's."""
    reg = parsed["registered_domain"]
    if is_official(reg) or parsed["is_ip"]:
        return None
    label = reg.split(".")[0]
    label_tokens = _tokens(label)
    sub_tokens = _tokens(parsed["subdomain"])
    path_tokens = _tokens(parsed["path"])
    bad_tld = reg.rsplit(".", 1)[-1] in SUSPICIOUS_TLDS
    if "gov.sg" in parsed["subdomain"] or {"gov", "sg"} <= label_tokens | sub_tokens:
        return "gov.sg"
    for name, token, _ in BRANDS:
        if token in AMBIGUOUS_TOKENS:
            continue
        if token in sub_tokens:
            return name
        if token in label_tokens and (len(label_tokens) > 1 or bad_tld):
            return name
        if token in path_tokens and (path_tokens & LURE_WORDS or bad_tld) and reg not in SHORTENERS:
            return name
    return None


def _long_random(parsed: dict) -> bool:
    for label in parsed["host"].split(".")[:-1]:
        digits = sum(c.isdigit() for c in label)
        if len(label) >= 20 or digits >= 6 or label.count("-") >= 3:
            return True
        if len(label) >= 12 and (digits / len(label) > 0.3 or not re.search(r"[aeiou]", label)):
            return True
    return False


def link_findings(parsed: dict) -> list[dict]:
    reg, host = parsed["registered_domain"], parsed["host"]
    out: list[tuple[str, str | None]] = []
    if parsed["is_ip"]:
        out.append(("ip_address", None))
    if "xn--" in host or not host.isascii():
        out.append(("punycode", None))
    if parsed["userinfo"] is not None:
        out.append(("at_sign", None))
    real = None if parsed["is_ip"] else lookalike_of(reg)
    if real:
        out.append(("lookalike", real))
    brand = brand_elsewhere(parsed)
    if brand:
        out.append(("brand_elsewhere", brand))
    if reg in SHORTENERS:
        out.append(("shortener", None))
    if not parsed["is_ip"] and reg.rsplit(".", 1)[-1] in SUSPICIOUS_TLDS:
        out.append(("suspicious_tld", None))
    if parsed["scheme"] == "http":
        out.append(("no_https", None))
    if not parsed["is_ip"] and len(host.split(".")) - len(reg.split(".")) >= 4:
        out.append(("many_subdomains", None))
    if not parsed["is_ip"] and not is_official(reg) and _long_random(parsed):
        out.append(("long_random", None))
    if is_gov_sg(reg):
        out.append(("gov_sg", None))
    if reg in KNOWN_DOMAINS:
        out.append(("known_brand", KNOWN_DOMAINS[reg]))
    return [{"code": c, "param": p} for c, p in out]


def verdict_of(findings: list[dict]) -> str:
    codes = {f["code"] for f in findings}
    if codes & DANGER:
        return "danger"
    if codes & WARNING:
        return "warning"
    if codes & INFO:
        return "info"
    return "unknown"  # no red flags found, which is NOT the same as safe


def defang(parsed: dict) -> str:
    path = parsed["path"]
    shown = path[:PATH_DISPLAY_CHARS] + ("…" if len(path) > PATH_DISPLAY_CHARS else "")
    scheme = {"http": "hxxp://", "https": "hxxps://"}.get(parsed["scheme"] or "", "")
    return (scheme + parsed["host"] + shown).replace(".", "[.]")


_NAME_TOKENS = [(n, t) for n, t, _ in BRANDS if t not in AMBIGUOUS_TOKENS]


def message_brands(text: str) -> list[str]:
    """Known brands the message names in words (links removed first)."""
    plain = refang(text or "")
    for pattern in (_SCHEME_RE, _BARE_RE, _IP_RE):
        plain = pattern.sub(" ", plain)
    return [name for name, token in _NAME_TOKENS
            if re.search(rf"(?<![A-Za-z0-9]){token}(?![A-Za-z0-9])", plain, re.I)]


def _brand_domains(name: str) -> list[str]:
    return next(d for n, _, d in BRANDS if n == name)


# ---------- phone numbers ----------

_PHONE_RE = re.compile(r"(?<![A-Za-z0-9.])\+?\(?\d[\d \-()]{5,20}\d(?![A-Za-z0-9])")
_HOTLINE_RE = re.compile(r"(?<![A-Za-z0-9+.\-])1799(?![A-Za-z0-9\-]|\.\d)")
_DATE_RE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$|^\d{1,2}[/-]\d{1,2}[/-]\d{2,4}$")
_TWO_DIGIT_CODES = {"20", "27", "30", "31", "32", "33", "34", "36", "39", "40", "41", "43", "44", "45",
                    "46", "47", "48", "49", "51", "52", "53", "54", "55", "56", "57", "58", "60", "61",
                    "62", "63", "64", "65", "66", "81", "82", "84", "86", "90", "91", "92", "93", "94", "95",
                    "98"}


def _country_code(digits: str) -> str:
    if digits[0] in "17":
        return digits[0]
    return digits[:2] if digits[:2] in _TWO_DIGIT_CODES else digits[:3]


def _sg_national(digits: str) -> str | None:
    if len(digits) == 8 and digits[0] in "89":
        return "sg_mobile"
    if len(digits) == 8 and digits[0] == "6":
        return "sg_landline"
    if len(digits) == 11 and digits.startswith("1800"):
        return "sg_toll_free"
    return None


def _mask(digits: str, prefix: str) -> str:
    return f"{prefix} •••• {digits[-4:]}".strip()


def phone_info(raw: str) -> dict | None:
    text = raw.strip()
    plus = text.startswith("+")
    digits = re.sub(r"\D", "", text)
    if _DATE_RE.match(text) or not 8 <= len(digits) <= 15:
        return None
    if not plus and digits.startswith("00") and len(digits) >= 10:
        plus, digits = True, digits[2:]
    separated = bool(re.search(r"[ \-()]", text))
    if plus:
        code = _country_code(digits)
        if code == "65":
            kind = _sg_national(digits[2:]) if len(digits) == 10 else None
            if kind:
                return {"display": _mask(digits, "+65"), "findings": [{"code": kind, "param": None}]}
            return {"display": _mask(digits, "+65"), "findings": [{"code": "unusual", "param": None}]}
        return {"display": _mask(digits, f"+{code}"), "findings": [{"code": "overseas", "param": f"+{code}"}]}
    if len(digits) == 10 and digits.startswith("65") and _sg_national(digits[2:]):
        return {"display": _mask(digits, "+65"), "findings": [{"code": _sg_national(digits[2:]), "param": None}]}
    kind = _sg_national(digits)
    if kind:
        return {"display": _mask(digits, ""), "findings": [{"code": kind, "param": None}]}
    if not separated:
        return None  # a long plain number (an amount, an account number) is not a phone number
    return {"display": _mask(digits, ""), "findings": [{"code": "unusual", "param": None}]}


def phone_verdict(findings: list[dict]) -> str:
    codes = {f["code"] for f in findings}
    if codes & {"overseas", "unusual"}:
        return "warning"
    if "hotline_1799" in codes:
        return "info"
    return "unknown"


def analyze_phones(text: str) -> list[dict]:
    plain = refang(text or "")
    for pattern in (_SCHEME_RE, _BARE_RE, _IP_RE):
        plain = pattern.sub(" ", plain)
    found: list[tuple[int, dict]] = []
    for m in _PHONE_RE.finditer(plain):
        info = phone_info(m.group(0))
        if info:
            found.append((m.start(), info))
    for m in _HOTLINE_RE.finditer(plain):
        found.append((m.start(), {"display": "1799", "findings": [{"code": "hotline_1799", "param": None}]}))
    out, seen = [], set()
    for _, info in sorted(found, key=lambda f: f[0]):
        if info["display"] in seen:
            continue
        seen.add(info["display"])
        out.append({"display": info["display"], "verdict": phone_verdict(info["findings"]),
                    "findings": info["findings"]})
    return out[:MAX_PHONES]


# ---------- the whole analysis ----------


def analyze(text: str) -> dict:
    """{"links": [...], "phones": [...]} from the text alone (no network)."""
    links, seen = [], set()
    named = message_brands(text)
    for raw in extract_urls(text):
        parsed = parse_url(raw)
        if not parsed:
            continue
        display = defang(parsed)
        if display in seen:
            continue
        seen.add(display)
        findings = link_findings(parsed)
        reg = parsed["registered_domain"]
        for brand in named:
            ok = reg in _brand_domains(brand) or (brand in GOV_BRANDS and is_gov_sg(reg))
            if not ok:
                findings.append({"code": "message_brand_mismatch", "param": brand})
                break
        links.append({"display": display, "host": parsed["host"], "registered_domain": reg,
                      "verdict": verdict_of(findings), "findings": findings})
        if len(links) == MAX_LINKS:
            break
    return {"links": links, "phones": analyze_phones(text)}


def prompt_notes(analysis: dict) -> str:
    """Short factual lines for the model prompt (data, not instructions). Empty if nothing found."""
    lines = []
    for link in analysis["links"]:
        host = re.sub(r"[^a-z0-9.\-:]", "?", link["host"])[:80]
        facts = [f["code"] + (f": {re.sub(r'[^A-Za-z0-9.]', '', f['param'] or '')}" if f["param"] else "")
                 for f in link["findings"]]
        lines.append(f"- link host {host}: " + (", ".join(facts) if facts else "no red flags found by code"))
    for phone in analysis["phones"]:
        lines.append(f"- phone {phone['display']}: " + ", ".join(f["code"] for f in phone["findings"]))
    return "\n".join(lines)


# ---------- official-source search (optional, the only network call) ----------

_cache: dict[str, tuple[float, str | None]] = {}
CACHE_MAX = 500  # domains come from user text, so the cache is capped (oldest evicted first)
_cache_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="linkcheck")


def _call_search(payload: dict) -> dict:
    """One Adaption Responses API call. Only ever sent to the Adaption URL."""
    keys = config.ADAPTION_API_KEYS
    key, wait = llm._take_key(keys)
    if wait > 0:
        time.sleep(min(wait, 3))
    resp = httpx.post(advisories.RESPONSES_URL, json=payload, headers={"Authorization": f"Bearer {key}"},
                      timeout=SEARCH_TIMEOUT)
    if resp.status_code != 200:
        raise RuntimeError(f"search status {resp.status_code}")
    return resp.json()


def _search_payload(domain: str) -> dict:
    return {
        "model": config.ADVISORY_MODEL,
        "instructions": "Search only the official Singapore sources you are given. Reply with JSON only.",
        "input": (f'Does the domain "{domain}" appear in an official Singapore scam alert or advisory? '
                  'Reply with {"listed": true or false}.'),
        "tools": [{"type": "web_search", "search_context_size": "low",
                   "filters": {"allowed_domains": list(OFFICIAL_SITES)},
                   "user_location": {"type": "approximate", "country": "SG"}}],
        "temperature": 0,
        "max_output_tokens": 200,
    }


def official_match(response: dict, domain: str) -> str | None:
    """URL of a returned result that is on an official site AND whose title/text contains the domain."""
    domain = domain.lower()
    for item in response.get("output") or []:
        if not isinstance(item, dict):
            continue
        candidates = []
        if item.get("type") == "web_search_call":
            candidates += [r for r in item.get("results") or [] if isinstance(r, dict)]
        for part in item.get("content") or []:
            for note in (part.get("annotations") or []) if isinstance(part, dict) else []:
                if isinstance(note, dict) and note.get("type") == "url_citation":
                    candidates.append(note)
        for c in candidates:
            url = c.get("url")
            if not isinstance(url, str) or not advisories.host_allowed(url):
                continue
            blob = " ".join(str(c.get(k) or "") for k in ("title", "text", "snippet", "content")).lower()
            if domain in blob:
                return url
    return None


def search_official(domain: str) -> str | None:
    """Official source URL naming this domain in a scam alert, else None. Cached 6 hours.
    Any failure means no finding (and is not cached)."""
    now = time.time()
    with _cache_lock:
        hit = _cache.get(domain)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    try:
        url = official_match(_call_search(_search_payload(domain)), domain)
    except Exception as exc:  # never let the search break the check
        log.info("official search skipped (%s)", exc.__class__.__name__)
        return None
    with _cache_lock:
        _cache.pop(domain, None)
        _cache[domain] = (now, url)
        while len(_cache) > CACHE_MAX:
            del _cache[next(iter(_cache))]
    return url


def search_targets(analysis: dict) -> list[str]:
    out = []
    for link in analysis["links"]:
        reg = link["registered_domain"]
        if (reg not in out and not is_official(reg) and reg not in SHORTENERS and "." in reg
                and not _is_ip(link["host"])):
            out.append(reg)
    return out[:SEARCH_DOMAINS]


def start_search(analysis: dict) -> dict[str, Future]:
    """Begin the official-source searches in the background. Empty without an API key."""
    if not config.ADAPTION_API_KEYS:
        return {}
    return {d: _pool.submit(search_official, d) for d in search_targets(analysis)}


def finish_search(analysis: dict, futures: dict[str, Future]) -> None:
    """Add reported_official findings (and update verdicts) from finished searches."""
    deadline = time.time() + SEARCH_TIMEOUT
    for domain, future in futures.items():
        try:
            url = future.result(timeout=max(0.1, deadline - time.time()))
        except Exception:
            continue
        if not url:
            continue
        for link in analysis["links"]:
            if link["registered_domain"] == domain:
                link["findings"].append({"code": "reported_official", "param": url})
                link["verdict"] = verdict_of(link["findings"])


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()
