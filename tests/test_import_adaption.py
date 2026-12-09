"""scripts/import_adaption_dataset.py and loading its output with scripts/seed_backup.py. No network."""
import json

import pytest
from sqlalchemy import func, select

from app.db import Question
from scripts import import_adaption_dataset as imp
from scripts import seed_backup

SCAM_MSG = "SwiftParcel: Your parcel is on hold. Pay $2 at swiftparcel-redeliver.example today or it goes back."
LEGIT_MSG = "Harbor Bank: Your monthly statement is ready. Log in to the Harbor Bank app to view it."


def row(message=SCAM_MSG, code="original", lang_name="original", **key):
    answer = {"category": "sms", "kind": "scam", "brand_name": "SwiftParcel",
              "official_domain": "swiftparcel.example", "red_flags": ["lookalike link", "rush to pay"],
              "explanation": "The link is not the real SwiftParcel site and it rushes you."}
    answer.update(key)
    return {"enhanced_prompt": message, "enhanced_completion": json.dumps(answer),
            "target_language": lang_name, "target_language_code": code, "translation_join_id": "j1"}


def good_options(q, counters):
    counters.add()
    scam = q["kind"] == "scam"
    return {**q, "options_model": "fake", "correct_index": 1, "options": [
        "Scam: real couriers never send any text messages about parcels.",
        ("Scam: the link is not swiftparcel.example and it rushes you to pay." if scam else
         "Legitimate: it asks you to open the official app yourself, with no link."),
        "Legitimate: couriers often ask for small fees by text, so paying is normal.",
        ("Legitimate: the fee is only $2, so it is too small to be a scam." if scam else
         "Scam: every message about a bank statement is always a trick."),
    ]}


def agreeing_checker(q, lang):
    return {"model": "fake-checker", "best_index": q["correct_index"], "ambiguous": False,
            "none_correct": False, "reason": "ok", "agrees": True}


# ---------- parsing and mapping ----------

def test_good_row_is_kept_by_the_prefilter():
    q, reason = imp.prefilter(row())
    assert reason is None
    assert (q["category"], q["kind"], q["lang"], q["brand_name"]) == ("sms", "scam", "en", "SwiftParcel")
    assert q["message_text"] == SCAM_MSG and q["difficulty"] == "easy" and q["scam_subtype"] == "adaption_invented"


@pytest.mark.parametrize("bad_row, reason", [
    (row(message="SwiftParcel: Pay $2 at https://swiftparcel-fee.com now."), "real_url_or_domain"),
    (row(message="SwiftParcel: Pay $2 now, call +65 9123 4567."), "phone_number"),
    (row(brand_name="SpeedyPost", official_domain="speedypost.example"), "unknown_brand"),
    (row(brand_name="SwiftParcel", official_domain="harborbank.example"), "unknown_brand"),  # pair must match
    ({**row(), "enhanced_completion": "{not json"}, "bad_json"),
    (row(category="phone"), "phone_category"),
    (row(category="letter"), "unknown_category"),
    (row(kind="maybe"), "unknown_kind"),
    (row(code="fr-FR", lang_name="French"), "unknown_language"),
])
def test_bad_rows_are_dropped(bad_row, reason):
    assert imp.prefilter(bad_row) == (None, reason)


def test_fake_phone_number_and_example_domain_are_allowed():
    q, reason = imp.prefilter(row(message="SwiftParcel: Pay $2 at swiftparcel-pay.example or call +65 0000 0000."))
    assert reason is None and q


@pytest.mark.parametrize("code, name, lang", [
    ("original", "original", "en"), ("zh-Hans-SG", "Chinese", "zh"), ("zh-SG", "Chinese", "zh"),
    ("ms-Latn-SG", "Malay", "ms"), ("ms-SG", "Malay", "ms"), ("ta-Taml-SG", "Tamil", "ta"), ("ta_SG", "Tamil", "ta"),
    ("fr-FR", "French", None),
])
def test_language_mapping(code, name, lang):
    assert imp.map_lang({"target_language_code": code, "target_language": name}) == lang


def test_completion_parsing_is_lenient():
    assert imp.parse_completion('```json\n{"kind": "scam"}\n```') == {"kind": "scam"}
    assert imp.parse_completion('Answer: {"kind": "legit"} done') == {"kind": "legit"}
    assert imp.parse_completion({"kind": "scam"}) == {"kind": "scam"}
    assert imp.parse_completion("[1, 2]") is None
    assert imp.parse_completion(None) is None


def test_quoted_message_is_taken_out_of_a_request_verbatim():
    q, _ = imp.prefilter(row(message=f'Assess this SMS for the workshop: "{SCAM_MSG}" Judge if it is a scam.'))
    assert q["message_text"] == SCAM_MSG
    zh = "SwiftParcel：您的包裹被扣留。请今天到 swiftparcel-redeliver.example 支付 $2。"
    q, _ = imp.prefilter(row(message=f"请帮忙看看这条短信：“{zh}”请判断。", code="zh-Hans-SG"))
    assert q["message_text"] == zh and q["lang"] == "zh"


@pytest.mark.parametrize("prompt, reason", [
    ("Analyze this message for scam risk: SwiftParcel: pay $2 at swiftparcel-fee.example", "not_a_message"),
    (f'Alert 1: "{SCAM_MSG}" Alert 2: "SwiftParcel: Your parcel arrives tomorrow, no action needed."',
     "multiple_messages"),
    ('Is this real? "Your parcel is on hold, pay $2 at parcel-fee.example now."', "brand_not_in_message"),
])
def test_requests_without_one_clear_message_are_dropped(prompt, reason):
    assert imp.prefilter(row(message=prompt)) == (None, reason)


def test_leading_channel_label_is_removed():
    q, _ = imp.prefilter(row(message="SMS: " + SCAM_MSG))
    assert q["message_text"] == SCAM_MSG


@pytest.mark.parametrize("category, kind, want", [
    ("短信", "诈骗", ("sms", "scam")), ("电邮", "合法", ("email", "legit")),
    ("media_sosial", "penipuan", ("social_media", "scam")), ("e-mel", "sah", ("email", "legit")),
    ("மின்னஞ்சல்", "மோசடி", ("email", "scam")),
])
def test_translated_answer_key_values(category, kind, want):
    assert (imp.norm_category(category), imp.norm_kind(kind)) == want


def test_translated_answer_key_names():
    r = {"enhanced_prompt": SCAM_MSG, "target_language_code": "ms-Latn-SG", "target_language": "Malay",
         "enhanced_completion": json.dumps({"kategori": "sms", "jenis": "penipuan", "nama_jenama": "SwiftParcel",
                                            "domain_rasmi": "swiftparcel.example", "tanda_amaran": ["x"],
                                            "penjelasan": "y"})}
    q, reason = imp.prefilter(r)
    assert reason is None and (q["lang"], q["kind"], q["red_flags"]) == ("ms", "scam", ["x"])


def test_category_and_kind_spellings():
    q, _ = imp.prefilter(row(category="Social Media", kind="Legitimate", brand_name="Chirply",
                             official_domain="chirply.example", message="Chirply: New dark mode is out today."))
    assert (q["category"], q["kind"], q["red_flags"]) == ("social_media", "legit", [])


# ---------- options, validators and checker (fakes) ----------

def test_good_row_becomes_a_backup_item():
    counters = imp.Counters()
    importer = imp.Importer({}, {lang: [] for lang in imp.LANGS}, counters, good_options, agreeing_checker)
    entry = importer.process(0, row())
    assert entry["status"] == "kept", entry
    item = entry["question"]
    assert item["source"] == "adaption_invent" and item["generator_model"] == "adaption-invent"
    assert item["message_text"] == SCAM_MSG and item["correct_index"] == 1
    assert sum(o.startswith("Scam: ") for o in item["options"]) == 2
    assert item["flag_tags"] and all(t in imp.generator.RED_FLAGS for t in item["flag_tags"])
    assert counters.ai_calls == 2  # one options call + one checker call


def test_unbalanced_options_fail_the_validators():
    def bad_options(q, counters):
        out = good_options(q, counters)
        out["options"] = [o.replace("Legitimate: ", "Scam: ") for o in out["options"]]
        return out

    importer = imp.Importer({}, {}, imp.Counters(), bad_options, agreeing_checker)
    entry = importer.process(0, row())
    assert (entry["status"], entry["reason"]) == ("dropped", "validators")


def test_checker_disagreement_drops_the_question():
    def disagree(q, lang):
        return {**agreeing_checker(q, lang), "best_index": 0, "agrees": False}

    entry = imp.Importer({}, {}, imp.Counters(), good_options, disagree).process(0, row())
    assert (entry["status"], entry["reason"], entry["checker_agrees"]) == ("dropped", "checker_disagrees", False)


def test_near_duplicates_are_dropped_before_any_ai_call():
    counters = imp.Counters()
    importer = imp.Importer({}, {"en": [SCAM_MSG]}, counters, good_options, agreeing_checker)
    assert importer.process(0, row())["reason"] == "near_duplicate"
    assert counters.ai_calls == 0


def test_ai_error_is_retried_once_then_left_for_a_rerun():
    calls = []

    def failing(q, counters):
        def call():
            calls.append(1)
            raise imp.LLMError("down")
        return imp._with_retry(call, counters)

    counters = imp.Counters()
    assert imp.Importer({}, {}, counters, failing, agreeing_checker).process(0, row()) is None
    assert len(calls) == 2 and counters.ai_calls == 2


def test_unusable_checker_reply_drops_the_question():
    def unusable(q, lang):
        raise imp.checker.CheckerError("checker best_index is invalid: -1")

    entry = imp.Importer({}, {}, imp.Counters(), good_options, unusable).process(0, row())
    assert (entry["status"], entry["reason"], entry["checker_agrees"]) == ("dropped", "checker_unusable", False)


def test_report_counts(tmp_path):
    rows = [row(), row(code="zh-Hans-SG", lang_name="Chinese")]
    done = {0: {"index": 0, "lang": "en", "status": "kept", "checked": True, "checker_agrees": True, "question": {}},
            1: {"index": 1, "lang": "zh", "status": "dropped", "reason": "checker_disagrees", "checked": True,
                "checker_agrees": False}}
    report = imp.build_report(rows, done, ai_calls=4, pending=0)
    assert report["rows_downloaded_per_language"] == {"en": 1, "zh": 1}
    assert report["kept_per_language"]["en"] == 1
    assert report["dropped_per_reason"] == {"checker_disagrees": 1}
    assert report["checker_agreement_per_language"]["zh"]["rate"] == 0.0


# ---------- seeding ----------

def test_seed_backup_loads_adaption_files_idempotently(Session, tmp_path, monkeypatch):
    importer = imp.Importer({}, {}, imp.Counters(), good_options, agreeing_checker)
    en = importer.process(0, row())["question"]
    zh = {**en, "lang": "zh", "message_text": "SwiftParcel：您的包裹被扣留。请在今天到 swiftparcel-redeliver.example 支付 $2。"}
    files = {"en": tmp_path / "a.json", "zh": tmp_path / "a.zh.json"}
    files["en"].write_text(json.dumps([en]), encoding="utf-8")
    files["zh"].write_text(json.dumps([{**zh, "lang": "en"}]), encoding="utf-8")  # lang comes from the file
    monkeypatch.setattr(seed_backup, "ADAPTION_FILES", files)

    items = seed_backup.load_adaption_items()
    assert [i["lang"] for i in items] == ["en", "zh"]
    with Session() as db:
        assert seed_backup.seed(db, items) == (2, 0)
        db.commit()
        rows = db.scalars(select(Question).order_by(Question.lang)).all()
        assert [(q.lang, q.generator_model, q.status, q.checker_agrees) for q in rows] == [
            ("en", "backup", "approved", True), ("zh", "backup", "approved", True)]
    with Session() as db:
        assert seed_backup.seed(db, items) == (0, 2)
        db.commit()
        assert db.scalar(select(func.count()).select_from(Question)) == 2


def test_hand_written_bank_is_loaded_separately():
    # tests/test_backup_i18n.py relies on load_items() being only the hand-written bank
    assert all(i.get("source") != "adaption_invent" for i in seed_backup.load_items())


# ---------- --fix-domains ----------

WRONG = "Your parcel is on hold. Pay $2 at www.swiftparcel.com/pay or https://swiftparcel.com today, SwiftParcel."


def test_wrong_domain_is_dropped_without_the_flag():
    assert imp.prefilter(row(message=WRONG, official_domain="swiftparcel.com"))[1] == "unknown_brand"


def test_fix_domains_rewrites_key_and_message():
    q, reason = imp.prefilter(row(message=WRONG, kind="legit", official_domain="swiftparcel.com"), fix_domains=True)
    assert reason is None and q["official_domain"] == "swiftparcel.example" and q["domain_fixed"]
    assert "swiftparcel.com" not in q["message_text"]
    assert "www.swiftparcel.example/pay" in q["message_text"] and "https://swiftparcel.example" in q["message_text"]


def test_fix_domains_leaves_longer_domains_alone_and_drops_them():
    msg = "SwiftParcel: see swiftparcel.com or shop.swiftparcel.com now."
    q, reason = imp.prefilter(row(message=msg, official_domain="swiftparcel.com"), fix_domains=True)
    assert q is None and reason == "real_url_or_domain"


def test_fix_domains_still_drops_unknown_brand_and_other_real_domains():
    assert imp.prefilter(row(brand_name="SpeedyPost", official_domain="speedypost.com"), fix_domains=True)[1] == "unknown_brand"
    assert imp.prefilter(row(official_domain=""), fix_domains=True)[1] == "unknown_brand"
    msg = "SwiftParcel: pay at swiftparcel.com or evil-pay.com now."
    assert imp.prefilter(row(message=msg, official_domain="swiftparcel.com"), fix_domains=True)[1] == "real_url_or_domain"
    msg = "SwiftParcel: pay at swiftparcel.com, call +65 9123 4567."
    assert imp.prefilter(row(message=msg, official_domain="swiftparcel.com"), fix_domains=True)[1] == "phone_number"


def test_fixed_row_goes_through_the_pipeline():
    msg = "SwiftParcel: Your parcel is on hold. Pay $2 at swiftparcel.com/pay today or it goes back."
    importer = imp.Importer({}, {}, imp.Counters(), options_fn=good_options, check_fn=agreeing_checker, fix_domains=True)
    entry = importer.process(0, row(message=msg, official_domain="swiftparcel.com"))
    assert entry["status"] == "kept" and entry["domain_fixed"] and entry["fix_pass"]
    assert "swiftparcel.example/pay" in entry["question"]["message_text"]
