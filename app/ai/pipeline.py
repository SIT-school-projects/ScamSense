"""Single entry point the backend calls for one live generation pass.

STUB (written by B so /api/admin/generate works before A's modules exist).
A: replace the body of `run_pipeline` with the real recipe -> generator ->
validators -> checker flow, keep the signature and the returned shape, and
drop the "mock" flag (or set it to False).
"""


def run_pipeline(category: str | None = None, difficulty: str | None = None) -> dict:
    category = category or "sms"
    difficulty = difficulty or "medium"
    question = {
        "category": category,
        "kind": "scam",
        "scam_subtype": "parcel_fee",
        "difficulty": difficulty,
        "brand_name": "SwiftParcel",
        "official_domain": "swiftparcel.example",
        "message_text": "SwiftParcel: Your parcel SP-48213 is on hold. Pay the $1.80 redelivery fee within 12 hours: swiftparcel-redeliver.example/pay",
        "options": [
            "Scam: urgent deadline plus a link that does not match swiftparcel.example",
            "Scam: real courier companies never send tracking updates via SMS",
            "Legitimate: couriers routinely collect small redelivery fees via SMS links",
            "Legitimate: the message cites a specific parcel tracking ID and exact fee",
        ],
        "correct_index": 0,
        "red_flags": ["artificial urgency", "payment request by link", "lookalike domain"],
        "explanation": "Real couriers do not ask for card payment via an SMS link, and the URL does not match the official domain swiftparcel.example.",
    }
    return {
        "mock": True,
        "recipe": {
            "category": category,
            "kind": "scam",
            "scam_subtype": "parcel_fee",
            "difficulty": difficulty,
            "brand_name": "SwiftParcel",
            "official_domain": "swiftparcel.example",
            "red_flags": ["artificial urgency", "payment request by link", "lookalike domain"],
        },
        "question": question,
        "validation": {"passed": True, "errors": []},
        "checker": {
            "best_index": 0,
            "ambiguous": False,
            "none_correct": False,
            "reason": "MOCK: replace with the real checker output.",
            "agrees": True,
            "model": "mock",
        },
        "generator_model": "mock",
        "approved": True,
    }
