"""Second-opinion check with a different model (SPEC.md section 8, step 4). Owner: A.

The checker sees the message, brand, official domain and options, never the answer key.
"""
import json

from app import config
from app.ai import llm, prompts
from app.ai.llm import complete
from app.i18n import PROMPT_NAMES


class CheckerError(RuntimeError):
    pass


def check(question: dict, lang: str | None = None) -> dict:
    """Return {model, best_index, ambiguous, none_correct, reason, agrees}. Raises CheckerError."""
    o = question["options"]
    lang = lang or question.get("lang") or "en"
    note = prompts.CHECKER_LANGUAGE.format(language=PROMPT_NAMES[lang]) if lang != "en" and lang in PROMPT_NAMES else ""
    user = prompts.CHECKER_USER.format(
        language_note=note,
        brand_name=question["brand_name"], official_domain=question["official_domain"],
        message_text=question["message_text"], o0=o[0], o1=o[1], o2=o[2], o3=o[3],
    )
    with llm.language(lang):  # Chinese/Malay/Tamil go to Adaption's SEA-LION
        raw = complete(prompts.CHECKER_SYSTEM, user, config.LLM_MODEL_CHECK)
        used_model = llm.model_for(config.LLM_MODEL_CHECK)
    try:
        verdict = json.loads(raw)
        best = verdict["best_index"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise CheckerError(f"checker returned unusable JSON: {raw[:200]}") from exc
    if not isinstance(best, int) or isinstance(best, bool) or not 0 <= best <= 3:
        raise CheckerError(f"checker best_index is invalid: {best!r}")

    ambiguous = bool(verdict.get("ambiguous", False))
    none_correct = bool(verdict.get("none_correct", False))
    return {
        "model": used_model,
        "best_index": best,
        "ambiguous": ambiguous,
        "none_correct": none_correct,
        "reason": str(verdict.get("reason", "")),
        # Spec: reject if best_index != correct_index, or ambiguous, or none_correct.
        "agrees": best == question["correct_index"] and not ambiguous and not none_correct,
    }
