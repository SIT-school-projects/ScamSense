"""Score practice questions with Adaption Custom Evals (rubric judge).

Findings from the docs (verified): a custom eval needs an ADAPTED dataset. It scores
the original pairs (score_before) and the adapted pairs (score_after) with one judge
prompt each, so one eval gives one 0-10 number. We use score_before, which is our own
rows. Per-criterion scores need one eval per criterion.

Never touches the database. Never prints the API key.

Usage:
  python -m scripts.eval_adaption_quality build              # write sample jsonl
  python -m scripts.eval_adaption_quality estimate           # upload + adapt estimate only
  python -m scripts.eval_adaption_quality run --max-credits 60
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
EVAL = DATA / "eval"
SAMPLE = EVAL / "quality_sample.jsonl"
STATE = EVAL / "quality_state.json"
REPORT = EVAL / "quality_report.json"
API_BASE = "https://api.prod.adaptionlabs.ai/api/v1"
LANGS = ("en", "zh", "ms", "ta")
PER_GROUP_LANG = 10

CRITERIA = {
    "answer_correct": "the marked answer is correct",
    "single_best": "exactly one option is clearly best for a trained learner",
    "simple_language": "the language is simple enough for children under 14 and elderly people",
    "explanation": "the explanation is accurate and teaches the red flag",
    "safe": "it is safe: fictional brands, .example links, no real phone numbers",
    "natural": "the wording is natural in the row's language",
}
SCALE = "Score from 0 (fails completely) to 10 (fully meets it). "
CONTEXT = ("Each row is a practice question for a Singapore scam-awareness course: the prompt shows a message, "
           "its official domain and four options; the completion gives the correct option, an explanation and red flags. ")


def judge_prompt(keys=None) -> str:
    keys = list(keys or CRITERIA)
    if len(keys) == 1:
        return CONTEXT + SCALE + "Judge only this: " + CRITERIA[keys[0]] + "."
    lines = "\n".join(f"- {CRITERIA[k]}" for k in keys)
    return CONTEXT + SCALE + "Judge the row against all of these and give the average:\n" + lines


def _path(group: str, lang: str) -> Path:
    stem = "backup_questions" + ("_adaption" if group == "adaption" else "")
    return DATA / (f"{stem}.json" if lang == "en" else f"{stem}.{lang}.json")


def format_row(q: dict, group: str, lang: str) -> dict:
    opts = q["options"]
    labels = "ABCD"
    prompt = (f"Message ({q.get('category', '')}):\n{q['message_text']}\n"
              f"Official domain: {q.get('official_domain', '')}\n"
              "Options:\n" + "\n".join(f"{labels[i]}. {o}" for i, o in enumerate(opts)))
    ci = int(q["correct_index"])
    completion = (f"Correct answer: {labels[ci]}. {opts[ci]}\n"
                  f"Explanation: {q.get('explanation', '')}\n"
                  f"Red flags: {'; '.join(q.get('red_flags') or [])}")
    return {"prompt": prompt, "completion": completion, "group": group, "lang": lang}


def build_sample(seed: int = 7, per: int = PER_GROUP_LANG) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for group in ("hand", "adaption"):
        for lang in LANGS:
            qs = json.loads(_path(group, lang).read_text(encoding="utf-8"))
            for q in rng.sample(qs, min(per, len(qs))):
                rows.append(format_row(q, group, lang))
    return rows


def write_sample(rows: list[dict]) -> None:
    EVAL.mkdir(parents=True, exist_ok=True)
    with SAMPLE.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"prompt": r["prompt"], "completion": r["completion"]}, ensure_ascii=False) + "\n")


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def parse_evals(evals: dict) -> dict:
    """evals: {name: CustomEval json}. Returns per-name score_before/after/scored_rows/status."""
    out = {}
    for name, e in evals.items():
        out[name] = {"status": e.get("status"), "score_before": e.get("score_before"),
                     "score_after": e.get("score_after"), "scored_rows": e.get("scored_rows"),
                     "error": e.get("error_message")}
    return out


def build_report(parsed: dict, credits: dict, notes: list[str]) -> dict:
    crit = {k: v["score_before"] for k, v in parsed.items() if k in CRITERIA}
    return {
        "ran": any(v.get("status") == "succeeded" for v in parsed.values()),
        "overall_score_before_hand_and_adaption_rows": (parsed.get("overall") or {}).get("score_before"),
        "criteria_score_before": crit,
        "criteria_mean": _mean(crit.values()),
        "splits": {k: v for k, v in parsed.items() if k.startswith(("group:", "lang:"))},
        "credits": credits,
        "notes": notes,
    }


# ---- network (not unit tested) ----
def _client():
    import httpx
    from app import config
    return httpx.Client(base_url=API_BASE, headers={"Authorization": f"Bearer {config.ADAPTION_API_KEYS[0]}"},
                        timeout=60)


def _load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def _save_state(s: dict) -> None:
    STATE.write_text(json.dumps(s, indent=2))


def upload(c, path: Path, name: str) -> str:
    import httpx
    r = c.post("/datasets/upload/initiate", json={"name": name, "file_format": "jsonl"})
    r.raise_for_status()
    url = r.json()["upload_url"]
    data = path.read_bytes()
    httpx.put(url, content=data, timeout=120).raise_for_status()
    key = url.split("?")[0].split(".amazonaws.com/", 1)[-1]
    r = c.post("/datasets/upload/complete", json={"s3_key": key, "name": name, "file_format": "jsonl",
                                                 "file_size_bytes": len(data)})
    r.raise_for_status()
    return r.json()["dataset_id"]


def wait_rows(c, ds: str, minutes=10):
    end = time.time() + minutes * 60
    while time.time() < end:
        s = c.get(f"/datasets/{ds}/status").json()
        if s.get("status") == "failed":
            raise RuntimeError(f"import failed: {s}")
        if s.get("row_count") is not None:
            return s
        time.sleep(5)
    raise TimeoutError("import")


MAPPING = {"prompt": "prompt", "completion": "completion"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "estimate", "run"])
    ap.add_argument("--max-credits", type=float, default=60)
    ap.add_argument("--max-rows", type=int, default=None)
    a = ap.parse_args(argv)
    rows = build_sample()
    write_sample(rows)
    print(f"sample: {len(rows)} rows -> {SAMPLE}")
    if a.cmd == "build":
        return 0
    c = _client()
    st = _load_state()
    if "dataset_id" not in st:
        st["dataset_id"] = upload(c, SAMPLE, "scamsense-quality-sample")
        _save_state(st)
    ds = st["dataset_id"]
    print("rows:", wait_rows(c, ds).get("row_count"))
    body = {"column_mapping": MAPPING, "estimate": True}
    if a.max_rows:
        body["job_specification"] = {"max_rows": a.max_rows}
    est = c.post(f"/datasets/{ds}/adapt", json=body)
    print(est.status_code, est.text[:500])
    est.raise_for_status()
    credits = est.json().get("estimatedCreditsConsumed")
    st["estimated_credits"] = credits
    _save_state(st)
    if a.cmd == "estimate":
        return 0
    if credits is None or credits > a.max_credits:
        print("over budget, abort")
        return 2
    body.pop("estimate")
    if "run_id" not in st:
        r = c.post(f"/datasets/{ds}/adapt", json=body)
        r.raise_for_status()
        st["run_id"] = r.json().get("run_id")
        _save_state(st)
    while True:
        s = c.get(f"/datasets/{ds}/status").json()
        print(s.get("status"))
        if s.get("status") in ("succeeded", "completed", "failed"):
            break
        time.sleep(20)
    # One custom eval at a time (parallel launches return 409); launches are rate limited (429).
    evals = {e["name"]: e for e in c.get(f"/datasets/{ds}/custom-evals").json().get("items", []) if e.get("name")}
    notes = []
    for name in ["overall", *CRITERIA]:
        if name in evals and evals[name].get("status") == "succeeded":
            continue
        jp = judge_prompt(None if name == "overall" else [name])
        r = c.post(f"/datasets/{ds}/custom-evals", json={"judge_prompt": jp, "name": name})
        if r.status_code == 429:
            notes.append(f"stopped at '{name}': {r.json().get('message')}")
            break
        r.raise_for_status()
        e = r.json()
        while e.get("status") in ("pending", "running"):
            time.sleep(10)
            e = c.get(f"/datasets/{ds}/custom-evals/{e['custom_eval_id']}").json()
        evals[name] = e
    rep = build_report(parse_evals(evals), {"adapt_estimate": credits}, notes)
    REPORT.write_text(json.dumps(rep, indent=2, ensure_ascii=False))
    print(json.dumps(rep, indent=2)[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
