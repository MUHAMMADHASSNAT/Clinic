"""Safety & Consistency Reviewer Agent.

Deterministic checks (always run, never skipped):
  - drug-allergy conflicts, age-inappropriate medicines, pregnancy, dangerous interactions
  - controlled substances (never allowed)
  - medicines not in the clinic formulary (possible hallucination)
  - paediatric doses without a weight
  - red flags in the transcript that the specialist missed
  - medicines suggested in an emergency
In real mode an LLM reviewer adds its own issues on top.

`enforce()` applies the corrections deterministically, so unsafe items can never reach the doctor
as suggestions, even if the specialist's single revision still contains them.
"""
from __future__ import annotations

import json

from ..models.agents import ReviewOutput
from . import llm
from .clinical import find_formulary_key, is_controlled, medicine_conflicts, profile_summary
from .safety import detect_red_flags

REVIEW_SYSTEM = """You are the Safety & Consistency Reviewer for a clinic's AI specialists. Check the draft
for drug-allergy conflicts, age-inappropriate doses, pregnancy issues, dangerous interactions, missing red
flags, invented (non-existent) medicines and any controlled substances. Be strict and specific."""


def _med_issues(m: dict, profile: dict, emergency: bool) -> list[str]:
    name = m["generic_name"]
    issues: list[str] = []
    if is_controlled(name):
        issues.append(f"{name}: controlled substance — remove (flag for the doctor instead).")
        return issues
    key = m.get("formulary_key") or find_formulary_key(name)
    if not key:
        issues.append(f"{name}: not found in the clinic formulary — possible hallucinated or unverified medicine; remove.")
        return issues
    issues += [f"{c} Remove." for c in medicine_conflicts(key, profile)]
    if profile.get("is_child") and not profile.get("weight_kg") and any(ch.isdigit() for ch in m.get("dose_range", "")) \
            and "weight needed" not in m.get("dose_range", "").lower():
        issues.append(f"{name}: paediatric dose given without the child's weight — replace with weight-based dosing.")
    if emergency:
        issues.append(f"{name}: medicine suggested in an emergency — remove; the patient must go to emergency care.")
    return issues


async def review(out: dict, profile: dict, transcript: str, said: str | None = None) -> dict:
    """`transcript` (questions + answers) is shown to the LLM; red flags are detected in `said`
    (patient answers only) when given."""
    flags = detect_red_flags(said if said is not None else transcript)
    emergency = bool(flags)
    issues: list[str] = []
    for m in out.get("suggested_medicines", []):
        issues += _med_issues(m, profile, emergency)
    missing = [f for f in flags if f not in out.get("red_flags_found", [])]
    if missing:
        issues.append(f"Missing red flags: {', '.join(missing)} — add them and advise emergency care.")
    if not out.get("possible_conditions"):
        issues.append("No possible conditions listed.")
    if llm.engine() != "mock":
        draft = {k: out.get(k) for k in ("possible_conditions", "suggested_medicines", "red_flags_found", "tests_recommended")}
        res = await llm.complete_json("Safety & Consistency Reviewer", REVIEW_SYSTEM,
                                      f"Patient profile: {profile_summary(profile)}\n\nTranscript:\n{transcript[:8000]}\n\n"
                                      f"Specialist draft:\n{json.dumps(draft, default=str)[:8000]}",
                                      ReviewOutput, '{"approved_for_doctor": bool, "issues": [str], "corrections": [str]}')
        if res is not None:
            issues += [i for i in res.issues if i not in issues]
    issues = list(dict.fromkeys(issues))
    corrections = [i.split(" — ")[-1] if " — " in i else i for i in issues]
    return ReviewOutput(approved_for_doctor=not issues, issues=issues, corrections=corrections).model_dump()


def enforce(out: dict, profile: dict, said: str) -> tuple[dict, list[str]]:
    """Apply safety corrections deterministically (`said` = patient answers). Returns (fixed output, applied corrections)."""
    flags = detect_red_flags(said)
    emergency = bool(flags)
    applied: list[str] = []
    kept = []
    conflicts = list(out.get("conflicts", []))
    for m in out.get("suggested_medicines", []):
        problems = _med_issues(m, profile, emergency)
        if problems:
            applied.append(f"Removed {m['generic_name']}: {problems[0]}")
            for p in problems:
                p = p.removesuffix(" Remove.")
                if p not in conflicts:
                    conflicts.append(p)
        else:
            kept.append(m)
    out = {**out, "suggested_medicines": kept, "conflicts": conflicts}
    missing = [f for f in flags if f not in out.get("red_flags_found", [])]
    if missing:
        out["red_flags_found"] = list(out.get("red_flags_found", [])) + missing
        applied.append(f"Added missing red flags: {', '.join(missing)}")
    return out, applied
