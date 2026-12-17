"""Deterministic safety net: emergency symptoms always force urgency=emergency,
regardless of what the LLM (or the mock) produced."""
import re

from .language import with_glosses

EMERGENCY_PATTERNS = {
    "chest pain": r"chest (pain|tightness|pressure|discomfort)|(pain|tightness|pressure|heaviness) in (my |the )?chest|chest (is |feels )?(tight|heavy|hurts)|heart attack",
    "breathing trouble": r"(can'?t|cannot|unable to|hard to|difficulty|trouble) breath|shortness of breath|short of breath|breathless|not able to breathe|choking",
    "stroke signs": r"stroke|face (is )?droop|drooping face|slurred speech|sudden (numbness|weakness)|one side of (my )?body|can'?t speak",
    "severe bleeding": r"severe bleeding|heavy bleeding|bleeding (a lot|heavily|won'?t stop)|vomiting blood|coughing (up )?blood",
    "loss of consciousness": r"unconscious|passed out|fainted|seizure|fits",
    "suicidal thoughts": r"suicid|kill myself|end my life",
}

EMERGENCY_ADVICE = (
    "EMERGENCY: Go to the nearest Emergency Room or call your local emergency number now. "
    "Do not wait for this report to be reviewed."
)


def answers_only(qa: list[dict]) -> str:
    """Patient answers only. Red flags must be detected in what the patient said, not in question
    text (a question like "any trouble breathing?" must not trigger an emergency by itself)."""
    # `confirms` holds the red flag a "yes" confirmed (e.g. "yes" to "any thoughts of harming yourself?")
    return "\n".join(x["answer_text"] + (f" ({x['confirms']})" if x.get("confirms") else "") for x in qa)


def detect_red_flags(text: str) -> list[str]:
    t = with_glosses(text).lower()  # Roman Urdu / Urdu answers too ("seene mein dard")
    return [label for label, pat in EMERGENCY_PATTERNS.items() if re.search(pat, t)]


def enforce_emergency(result: dict, source_text: str) -> dict:
    flags = detect_red_flags(source_text)
    if flags or result.get("urgency") == "emergency":
        result["urgency"] = "emergency"
        action = result.get("recommended_action", "")
        if not action.startswith("EMERGENCY"):
            result["recommended_action"] = f"{EMERGENCY_ADVICE} {action}".strip()
        result["red_flags"] = sorted(set(result.get("red_flags", []) + flags))
    return result
