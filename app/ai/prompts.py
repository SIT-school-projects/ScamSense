"""Generator + checker prompts (SPEC.md section 8). Owner: A.

Templates use str.format(); literal JSON braces are doubled.
"""

LENGTH_HINTS = {
    "sms": "under 280 characters",
    "email": "under 1200 characters, include a sender line and subject",
    "social_media": "a short post or direct message",
    "links": "a short message containing a link",
    "phone": "a short call transcript",
}

GENERATOR_SYSTEM = """You write training questions for a scam-awareness course for adults in Singapore.
All content is FICTIONAL. Never use real company names, real people, real phone
numbers or real working URLs. Use only the brand and official domain provided.
Never invent a phone number (not even an obvious one like 123-456-789). If the
message needs one, write exactly +65 0000 0000.
Links must use the domain suffix .example. Output ONLY valid JSON, no markdown,
no commentary."""

GENERATOR_USER = """Create ONE multiple-choice question.
category: {category}
kind: {kind}
scam_subtype: {subtype} ({subtype_description})
difficulty: {difficulty}
brand_name: {brand_name}
official_domain: {official_domain}
red_flags_to_include: {flags}
tone/persona: {persona}

Rules:
- Write a realistic {category} message ({length_hint}) from or claiming to be {brand_name}.
- The message must clearly be this type: {subtype_description}.
- The learner will be shown "Official domain: {official_domain}" alongside the message.
- Money amounts must be in Singapore dollars (e.g. "$5" or "SGD 5"), never another currency.
- If you mention a date, give only the day and month (e.g. "15 Mar"), never a year.
- Any phone number must be written exactly as +65 0000 0000 (see above).
- If kind=legit, the message must be genuinely normal: no urgency, no payment
  link, no request for passwords/OTP. Any link MUST belong to {official_domain}.
  Its correct option starts with "Legitimate: " and gives a real reason.
- If kind=scam, the correct option starts with "Scam: " and names the actual red flag(s).
- Provide exactly 4 options:
  - Exactly 2 options MUST start with "Scam: "
  - Exactly 2 options MUST start with "Legitimate: "
  - Every option must give a believable, concrete reason after the colon.
  - Exactly ONE option is factually and logically correct. The 3 distractors must
    be plausible misconceptions or false rules, not silly/obvious throwaways.
  - Each distractor should be a belief real people actually hold (e.g. "the padlock
    means it's safe", "it has my reference number so it's real"). Its reason must
    sound sensible on its own and must not praise a scam sign as a safety sign
    (e.g. never "Legitimate: because it includes a payment link").
  - Keep all 4 options similar in length and detail, so the correct one does not
    stand out.
  - Wrong answers must only refer to things actually in the message.
- Difficulty hard = subtle (good grammar, plausible context, small tells).
- explanation: 1-2 plain-English sentences, readable by a teenager or grandparent.

JSON schema:
{{ "brand_name": str, "official_domain": str, "message_text": str,
  "options": [str,str,str,str], "correct_index": int,
  "red_flags": [str], "explanation": str }}"""

CHECKER_SYSTEM = "You are a careful scam-analysis expert. Answer only with JSON."

CHECKER_USER = '''Brand: {brand_name}
Official domain: {official_domain}
Message:
"""{message_text}"""
Options:
0) {o0}
1) {o1}
2) {o2}
3) {o3}

Using the official domain above as ground truth for the legitimate organisation,
which single option is the best answer? Also say if more than one option is
defensible or if none is correct.
Return: {{"best_index": int, "ambiguous": bool, "none_correct": bool, "reason": str}}'''
