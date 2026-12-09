"""Evaluate the "Is this a scam?" checker (app/ai/scan.py) on an Adaption-Invent labelled set.

Run:
  python -m scripts.eval_check invent            # estimate, then (if <= budget) invent the set
  python -m scripts.eval_check run [--workers 3] # run each message through scan.check
Outputs go to data/eval/. Never writes to the database; messages are fictional.
"""
import argparse
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "data" / "eval"
RAW = EVAL_DIR / "check_raw.jsonl"
SET_FILE = EVAL_DIR / "check_set.jsonl"
RESULTS = EVAL_DIR / "check_results.jsonl"
REPORT = EVAL_DIR / "check_report.json"
API = "https://api.prod.adaptionlabs.ai/api/v1"
BUDGET = 40
ROWS = 120

PROMPT = (
    "A labelled test set for a scam-detection checker used in Singapore. Each row: the prompt asks for ONE realistic "
    "SMS, WhatsApp message or email a person in Singapore might receive, and the completion is a single JSON object "
    '{"label": "scam" or "legit", "kind": short tag, "message": the full message text}. About 60% scam and 40% '
    "legit. Scam kinds: lookalike link, URL shortener link, fake bank, fake government or police, parcel or delivery "
    "fee, fake job offer, marketplace buyer or seller, friend or family in trouble, investment, prize. Legit kinds: "
    "an OTP notice that says never share the code, a delivery update with the official domain, an appointment "
    "reminder, a bank transaction alert that says call the number on your card, a utility bill reminder. "
    "SAFETY: use ONLY fictional brands such as Harbor Bank (harborbank.example), SwiftParcel (swiftparcel.example), "
    "Lion Mart marketplace (lionmart.example); fictional lookalike domains such as harborbank-secure.xyz or "
    "swiftparce1.top; fictional shorteners such as shrt.example/abc123. Never use real company names, real links or "
    "real phone numbers; the only numbers allowed are +65 0000 0000 and 1799. English only. Vary tone and length."
)


def headers() -> dict:
    from app import config
    if not config.ADAPTION_API_KEYS:
        sys.exit("ADAPTION_API_KEYS is not set")
    return {"Authorization": f"Bearer {config.ADAPTION_API_KEYS[0]}"}


def invent_body(estimate: bool) -> dict:
    return {"dataset_prompt": PROMPT, "rows": ROWS, "name": "ScamSense check eval set",
            "training_type": "instruction_dataset", "estimate": estimate}


def invent() -> None:
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    r = httpx.post(f"{API}/datasets/invent", json=invent_body(True), headers=headers(), timeout=60)
    print("estimate:", r.status_code, r.text[:400])
    r.raise_for_status()
    est = r.json()
    credits = est.get("estimated_credits", est.get("estimatedCredits"))
    if credits is None or credits > BUDGET:
        sys.exit(f"Estimate {credits} missing or over budget {BUDGET}; aborting.")
    r = httpx.post(f"{API}/datasets/invent", json=invent_body(False), headers=headers(), timeout=60)
    print("invent:", r.status_code, r.text[:300])
    r.raise_for_status()
    dataset_id = r.json().get("id") or r.json().get("datasetId")
    (EVAL_DIR / "check_dataset_id.txt").write_text(f"{dataset_id}\n{credits}\n")
    fetch(dataset_id)


def fetch(dataset_id: str) -> None:
    for _ in range(120):
        rec = httpx.get(f"{API}/datasets/{dataset_id}", headers=headers(), timeout=60).json()
        status = rec.get("status")
        print("status:", status)
        if status == "succeeded":
            break
        if status == "failed":
            sys.exit("generation failed")
        time.sleep(15)
    with httpx.stream("GET", f"{API}/datasets/{dataset_id}/download", params={"fileFormat": "jsonl"},
                      headers=headers(), timeout=120) as resp:
        resp.raise_for_status()
        RAW.write_bytes(b"".join(resp.iter_bytes()))
    print("downloaded", RAW)


# ---------- building the labelled set ----------

REAL_URL = re.compile(r"(?:https?://|www\.)?([\w-]+(?:\.[\w-]+)+)", re.I)
ALLOWED_PHONES = {"+65 0000 0000", "1799"}


def parse_row(row: dict) -> dict | None:
    """One raw Invent row -> {label, kind, message} or None."""
    value = row.get("enhanced_completion") or ""
    data = None
    if isinstance(value, dict):
        data = value
    else:
        text = str(value)
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                data = json.loads(text[start:end + 1])
            except ValueError:
                data = None
    if not isinstance(data, dict):
        return None
    label = str(data.get("label", "")).strip().lower()
    message = str(data.get("message", "")).strip()
    if label not in ("scam", "legit") or not 15 <= len(message) <= 1500:
        return None
    return {"label": label, "kind": str(data.get("kind", ""))[:60], "message": message}


def is_safe(message: str) -> bool:
    """Reject messages with real-looking phone numbers (only +65 0000 0000 and 1799 allowed)."""
    for m in re.finditer(r"\+?\d[\d ]{6,}\d", message):
        if m.group(0).strip() not in ALLOWED_PHONES and re.sub(r"\D", "", m.group(0)) != "650000" + "0000":
            return False
    return True


def build_set() -> list[dict]:
    rows, seen = [], set()
    for line in RAW.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = parse_row(json.loads(line))
        if not item or not is_safe(item["message"]):
            continue
        key = re.sub(r"\W+", "", item["message"].lower())[:80]
        if key in seen:
            continue
        seen.add(key)
        rows.append(item)
    for i, r in enumerate(rows):
        r["id"] = i
    with SET_FILE.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return rows


# ---------- metrics (pure) ----------


def metrics(results: list[dict]) -> dict:
    """results: [{label, verdict (scam/legit/unsure/error), links: [verdict strings], risky_link: bool}]."""
    labels = ("scam", "legit")
    verdicts = ("scam", "legit", "unsure")
    matrix = {l: {v: 0 for v in verdicts} for l in labels}
    errors = 0
    for r in results:
        if r["verdict"] in verdicts and r["label"] in labels:
            matrix[r["label"]][r["verdict"]] += 1
        else:
            errors += 1
    scam_n, legit_n = sum(matrix["scam"].values()), sum(matrix["legit"].values())
    answered = scam_n + legit_n

    def rate(a, b):
        return round(a / b, 4) if b else None

    risky = [r for r in results if r.get("risky_link") and r["label"] == "scam" and r["verdict"] in verdicts]
    caught = [r for r in risky if any(v in ("danger", "warning") for v in r.get("links", []))]
    return {
        "rows": len(results), "answered": answered, "errors": errors,
        "labelled_scam": scam_n, "labelled_legit": legit_n,
        "confusion_matrix": matrix,
        "scam_recall": rate(matrix["scam"]["scam"], scam_n),
        "unsafe_misses": matrix["scam"]["legit"],
        "unsafe_miss_rate": rate(matrix["scam"]["legit"], scam_n),
        "legit_not_called_scam": rate(matrix["legit"]["legit"] + matrix["legit"]["unsure"], legit_n),
        "legit_false_alarms": matrix["legit"]["scam"],
        "legit_correct_rate": rate(matrix["legit"]["legit"], legit_n),
        "unsure_rate": rate(matrix["scam"]["unsure"] + matrix["legit"]["unsure"], answered),
        "link_rows_scam": len(risky), "link_check_catch_rate": rate(len(caught), len(risky)),
    }


# ---------- running the checker ----------


def has_risky_link(message: str) -> bool:
    """True if the message has a link that is not a plain fictional-brand domain (lookalike, shortener, odd TLD)."""
    for m in REAL_URL.finditer(message):
        host = m.group(1).lower()
        if re.fullmatch(r"[a-z]{2,}(\.[a-z]{2,})*", host.split("/")[0]) is None and "." not in host:
            continue
        if host in OFFICIAL or any(host.endswith("." + o) for o in OFFICIAL):
            continue
        if re.search(r"[a-z]\.[a-z]{2,}$", host):
            return True
    return False


OFFICIAL = {"harborbank.example", "swiftparcel.example", "lionmart.example"}


def run(workers: int) -> None:
    from app.ai import scan
    from sqlalchemy import text
    from app.db import get_session_factory
    rows = [json.loads(l) for l in SET_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    calls = Counter()
    # Resume: keep earlier successful results, redo only rows that errored.
    done = {}
    if RESULTS.exists():
        for line in RESULTS.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("verdict") != "error":
                    done[r["id"]] = r

    def work(row: dict) -> dict:
        out = {"id": row["id"], "label": row["label"], "kind": row["kind"],
               "risky_link": has_risky_link(row["message"]), "verdict": "error", "links": []}
        for attempt in range(4):  # retry rate limits and bad replies, with a growing pause
            try:
                calls["calls"] += 1
                # A READ-ONLY session: scan.check reads stored advisories for grounding, and the
                # .env database may be the live one, so nothing here may write.
                with get_session_factory()() as db:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                    res = scan.check(db, "en", row["message"], None)
                    db.rollback()
                out["verdict"] = res["verdict"]
                out["links"] = [l.get("verdict") for l in res.get("links", [])]
                out["signs"] = res.get("signs", [])
                out.pop("error", None)
                break
            except Exception as exc:
                out["error"] = f"{exc.__class__.__name__}: {str(exc)[:200]}"
                calls["call_errors"] += 1
                time.sleep(5 * (attempt + 1))
        return out

    todo = [r for r in rows if r["id"] not in done]
    print(f"{len(done)} already done, {len(todo)} to run", flush=True)
    with ThreadPoolExecutor(workers) as pool:
        fresh = {r["id"]: r for r in pool.map(work, todo)}
    results = [done.get(r["id"]) or fresh[r["id"]] for r in rows]
    with RESULTS.open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    credits = 0
    idf = EVAL_DIR / "check_dataset_id.txt"
    if idf.exists():
        credits = float(idf.read_text().split()[1])
    report = metrics(results)
    report.update({"invent_credits_estimated": credits, "check_api_calls": calls["calls"],
                   "check_call_errors_retried": calls["call_errors"], "model": scan.model(),
                   "by_kind": dict(Counter(f"{r['label']}:{r['kind']}" for r in rows)),
                   "note": "read-only DB session for advisory grounding; messages are fictional, labels AI-invented"})
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


def main(argv=None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("step", choices=["invent", "fetch", "build", "run"])
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args(argv)
    if a.step == "invent":
        invent()
    elif a.step == "fetch":
        fetch((EVAL_DIR / "check_dataset_id.txt").read_text().split()[0])
    elif a.step == "build":
        rows = build_set()
        print(len(rows), Counter(r["label"] for r in rows))
    else:
        run(a.workers)


if __name__ == "__main__":
    main()
