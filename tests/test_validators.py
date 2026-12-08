import copy

from app.ai.validators import validate

RECIPE = {"category": "sms", "kind": "scam", "brand_name": "SwiftParcel", "official_domain": "swiftparcel.example"}

GOOD_SCAM = {
    "brand_name": "SwiftParcel",
    "official_domain": "swiftparcel.example",
    "message_text": "SwiftParcel: Your parcel SP-48213 is on hold. Pay the $1.80 redelivery fee "
                    "within 12 hours: swiftparcel-redeliver.example/pay",
    "options": [
        "Scam: urgent deadline plus a link that does not match swiftparcel.example",
        "Scam: real courier companies never send tracking updates via SMS",
        "Legitimate: couriers routinely collect small redelivery fees via SMS links",
        "Legitimate: the message cites a specific parcel tracking ID and exact fee",
    ],
    "correct_index": 0,
    "red_flags": ["payment request by link", "lookalike domain"],
    "explanation": "Real couriers do not ask for payment via an SMS link, and the URL does not match swiftparcel.example.",
}

LEGIT_RECIPE = {**RECIPE, "kind": "legit"}
GOOD_LEGIT = {
    **GOOD_SCAM,
    "message_text": "SwiftParcel: Parcel SP-48213 will arrive tomorrow 9am-1pm. Track it at swiftparcel.example/track",
    "options": [
        "Legitimate: no payment or login is requested and the link is on swiftparcel.example",
        "Legitimate: every delivery SMS that includes a tracking number is always genuine",
        "Scam: couriers never include tracking links in their delivery notifications",
        "Scam: delivery time windows are a common trick used to create urgency",
    ],
}


def mutate(base, **changes):
    q = copy.deepcopy(base)
    q.update(changes)
    return q


def test_good_questions_pass():
    assert validate(GOOD_SCAM, RECIPE) == []
    assert validate(GOOD_LEGIT, LEGIT_RECIPE) == []


def test_missing_field():
    q = mutate(GOOD_SCAM)
    del q["explanation"]
    assert any("missing field" in e for e in validate(q, RECIPE))


def test_three_scam_one_legit_rejected():
    opts = GOOD_SCAM["options"][:3] + ["Scam: the sender name is spelled with all capital letters"]
    errors = validate(mutate(GOOD_SCAM, options=opts), RECIPE)
    assert any("exactly 2" in e for e in errors)


def test_wrong_option_count():
    errors = validate(mutate(GOOD_SCAM, options=GOOD_SCAM["options"][:3]), RECIPE)
    assert any("expected 4 options" in e for e in errors)


def test_correct_prefix_must_match_kind():
    errors = validate(mutate(GOOD_SCAM, correct_index=2), RECIPE)
    assert any("correct option must start with" in e for e in errors)


def test_correct_index_out_of_range():
    errors = validate(mutate(GOOD_SCAM, correct_index=4), RECIPE)
    assert any("not in 0-3" in e for e in errors)


def test_short_reason_rejected():
    opts = GOOD_SCAM["options"][:3] + ["Legitimate: looks ok"]
    assert any("too short" in e for e in validate(mutate(GOOD_SCAM, options=opts), RECIPE))


def test_duplicate_options_rejected():
    opts = [GOOD_SCAM["options"][0]] * 2 + GOOD_SCAM["options"][2:]
    assert any("not unique" in e for e in validate(mutate(GOOD_SCAM, options=opts), RECIPE))


def test_brand_must_match_recipe():
    assert any("brand_name" in e for e in validate(mutate(GOOD_SCAM, brand_name="QuickBox"), RECIPE))


def test_non_example_link_rejected():
    msg = "SwiftParcel: pay now at swiftparcel-pay.com/fee"
    assert any(".example" in e for e in validate(mutate(GOOD_SCAM, message_text=msg), RECIPE))


def test_legit_link_must_match_official_domain():
    msg = "SwiftParcel: Parcel SP-48213 arrives tomorrow. Track at swiftparcel-track.example"
    errors = validate(mutate(GOOD_LEGIT, message_text=msg), LEGIT_RECIPE)
    assert any("not swiftparcel.example" in e for e in errors)


def test_legit_subdomain_allowed():
    msg = "SwiftParcel: Parcel SP-48213 arrives tomorrow. Track at track.swiftparcel.example/SP-48213"
    assert validate(mutate(GOOD_LEGIT, message_text=msg), LEGIT_RECIPE) == []


def test_real_looking_phone_rejected():
    msg = "SwiftParcel: call us at +65 9123 4567 to release your parcel."
    assert any("phone" in e for e in validate(mutate(GOOD_SCAM, message_text=msg), RECIPE))


def test_fake_zero_phone_allowed():
    msg = "SwiftParcel: call us at +65 0000 0000 to release your parcel today."
    assert validate(mutate(GOOD_SCAM, message_text=msg), RECIPE) == []


def test_tracking_id_not_a_phone_number():
    msg = "SwiftParcel: parcel SP123456789 is on hold. Pay the fee today at swiftparcel-pay.example"
    assert not any("phone" in e for e in validate(mutate(GOOD_SCAM, message_text=msg), RECIPE))


def test_made_up_phone_pattern_rejected():
    msg = "SwiftParcel: call 123-456-789 to release your parcel today."
    assert any("phone" in e for e in validate(mutate(GOOD_SCAM, message_text=msg), RECIPE))


def test_email_address_name_not_a_domain():
    msg = "From: m.tan@swiftparcel-hr.example. Please pay the attached invoice today."
    assert not any("m.tan" in e for e in validate(mutate(GOOD_SCAM, message_text=msg), RECIPE))


def test_dotted_email_name_not_a_domain():
    msg = "From: David Lim <david.lim.ceo@swiftparcel-hr.example> Please pay today."
    assert not any("david" in e for e in validate(mutate(GOOD_SCAM, message_text=msg), RECIPE))


def test_domain_at_end_of_sentence_still_checked():
    msg = "SwiftParcel: pay the fee at swiftparcel.co."
    assert any("swiftparcel.co" in e for e in validate(mutate(GOOD_SCAM, message_text=msg), RECIPE))


def test_written_name_not_a_domain():
    msg = "Hi, this is Mr.Tan from finance. Regards, M.Tan. Pay at swiftparcel-pay.example"
    assert validate(mutate(GOOD_SCAM, message_text=msg), RECIPE) == []


def test_real_short_domain_still_rejected():
    msg = "SwiftParcel: chat with us at t.me/swiftparcel to release your parcel."
    assert any("t.me" in e for e in validate(mutate(GOOD_SCAM, message_text=msg), RECIPE))


def test_labelled_reference_number_not_a_phone_number():
    for label in ("Ref: ", "Case No. ", "Invoice #", "Order number "):
        msg = f"SwiftParcel: {label}2023-0456 is on hold. Pay at swiftparcel-pay.example"
        assert validate(mutate(GOOD_SCAM, message_text=msg), RECIPE) == [], label


def test_phone_no_label_still_a_phone_number():
    msg = "SwiftParcel: call our phone no. 9123 4567 to release your parcel."
    assert any("phone" in e for e in validate(mutate(GOOD_SCAM, message_text=msg), RECIPE))


def test_sms_too_long():
    assert any("limit" in e for e in validate(mutate(GOOD_SCAM, message_text="x" * 250), RECIPE))


def test_email_too_long():
    recipe = {**RECIPE, "category": "email"}
    assert any("limit" in e for e in validate(mutate(GOOD_SCAM, message_text="x" * 600), recipe))
    assert validate(mutate(GOOD_SCAM, message_text="x" * 599), recipe) == []


def test_more_than_two_red_flags_rejected():
    flags = ["artificial urgency", "payment request by link", "lookalike domain"]
    assert any("red flags" in e for e in validate(mutate(GOOD_SCAM, red_flags=flags), RECIPE))
    assert validate(mutate(GOOD_SCAM, red_flags=flags[:2]), RECIPE) == []


def test_near_duplicate_rejected():
    errors = validate(GOOD_SCAM, RECIPE, existing_texts=[GOOD_SCAM["message_text"].replace("12", "24")])
    assert any("near-duplicate" in e for e in errors)


def test_shuffle_options_keeps_the_answer():
    from collections import Counter

    from app.ai.pipeline import shuffle_options

    positions = Counter()
    for _ in range(200):
        q = copy.deepcopy(GOOD_SCAM)
        right = q["options"][q["correct_index"]]
        shuffle_options(q)
        assert q["options"][q["correct_index"]] == right
        assert sorted(q["options"]) == sorted(GOOD_SCAM["options"])
        positions[q["correct_index"]] += 1
    assert set(positions) == {0, 1, 2, 3}  # the answer moves around
