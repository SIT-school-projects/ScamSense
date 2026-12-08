"""One full pass: recipe -> generator -> validators -> checker (SPEC.md section 8). Owner: A.

Used by POST /api/admin/generate (and scripts/generate_pool.py). Returns the
"Generate live" trace from SPEC.md section 7. If a stage fails, the later
sections stay null and the admin page shows them as "Not run". The caller saves
the question and fills in `saved_question_id`.
"""
import random

from app import config
from app.ai import checker, generator, validators
from app.ai.llm import LLMError


def flag_tags(trace: dict) -> list[str]:
    """The recipe's red flags (from generator.RED_FLAGS) for a scam, [] for legit: stored as
    questions.flag_tags so the admin dashboard can count misses per red flag (9 Dec)."""
    recipe = trace.get("recipe") or {}
    return list(recipe.get("red_flags", [])) if recipe.get("kind") == "scam" else []


def shuffle_options(question: dict) -> None:
    """The generator almost always puts the right answer first, so shuffle the 4 options in place
    and move correct_index with them (8 Dec). Leaves a malformed question alone for the validators."""
    options, idx = question.get("options"), question.get("correct_index")
    if not isinstance(options, list) or len(options) != 4 or not isinstance(idx, int) or not 0 <= idx <= 3:
        return
    order = random.sample(range(4), 4)
    question["options"] = [options[i] for i in order]
    question["correct_index"] = order.index(idx)


def run_pipeline(category: str | None = None, difficulty: str | None = None,
                 existing_texts: list[str] | None = None, kind: str | None = None,
                 lang: str = "en") -> dict:
    """`existing_texts` should hold only questions in the same language (the duplicate rule)."""
    recipe = generator.build_recipe(category, difficulty, kind, lang)
    trace = {
        "mock": False,
        "recipe": recipe,
        "question": None,
        "validation": None,
        "checker": None,
        "generator_model": config.LLM_MODEL_GENERATE,
        "approved": False,
    }

    # Step 2: generate
    try:
        trace["question"] = question = generator.generate(recipe)
    except (LLMError, generator.GenerationError):
        return trace
    # The model that actually wrote it (Adaption's SEA-LION for Chinese, Malay and Tamil).
    trace["generator_model"] = question.get("generator_model") or trace["generator_model"]
    shuffle_options(question)

    # Step 3: code validators
    errors = validators.validate(question, recipe, existing_texts)
    trace["validation"] = {"passed": not errors, "errors": errors}
    if errors:
        return trace

    # Step 4: independent checker (never sees the answer key)
    try:
        trace["checker"] = verdict = checker.check(question, lang)
    except (LLMError, checker.CheckerError):
        return trace

    trace["approved"] = verdict["agrees"]
    return trace
