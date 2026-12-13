"""Specialist agents (config-driven from specialties.yaml / the `specialties` collection).

Each specialist:
  (a) asks 4-6 adaptive follow-up questions (one at a time) with a stop condition,
  (b) retrieves context from ITS OWN knowledge base (RAG) before answering,
  (c) returns a validated SpecialistOutput,
  (d) checks allergies / age / pregnancy / current medicines for each medicine and lists conflicts,
  (e) never gives a definitive diagnosis ("Preliminary / AI-generated, for doctor review only").
"""
from __future__ import annotations

import json
import re

from ..models.agents import SPECIALIST_DISCLAIMER, NextQuestion, SpecialistOutput
from . import llm, mock_ai, rag
from .clinical import build_medicine, find_formulary_key, is_controlled, medicine_conflicts, profile_summary
from .safety import answers_only, detect_red_flags
from .specialties import formulary

MIN_Q, MAX_Q = 4, 6
WEIGHT_QUESTION = "What is the child's weight in kilograms? I need it so the doctor can work out safe doses."

SAFETY_RULES = f"""
Hard rules:
- Everything you write is "{SPECIALIST_DISCLAIMER}" Never give a definitive diagnosis.
- Never suggest controlled / narcotic / sedative medicines (opioids, tramadol, codeine, benzodiazepines, z-drugs, stimulants, pregabalin).
- Children (under 14): doses must be weight-based (mg/kg). If weight is unknown, write "Weight needed — doctor to calculate" instead of a dose.
- Check every medicine against the patient's allergies, age, pregnancy and current medicines; list any conflicts.
- Emergency red flags (chest pain, breathing difficulty, stroke signs, severe bleeding, suicidal thoughts, unconsciousness): advise emergency care, no medicines.
- Use only medicines with generic names; prefer the clinic formulary: {{formulary}}.
- Use simple English. Return ONLY JSON.
"""

SPEC_SCHEMA = (
    '{"specialty": str, "symptoms_summary": str, "possible_conditions": [{"name": str, "likelihood": float 0-1, "reasoning": str}], '
    '"suggested_medicines": [{"generic_name": str, "brand_examples": [str], "dose_range": str, "frequency": str, "duration": str, '
    '"purpose": str, "contraindications_checked": [str], "warnings": [str]}], "non_drug_advice": [str], "tests_recommended": [str], '
    '"test_required": bool, "red_flags_found": [str], "follow_up_timeline": str, "confidence": float 0-1, "sources_used": [str], "conflicts": [str]}'
)

CRISIS_ADVICE = [
    "If you are thinking about harming yourself, call your local emergency number now or go to the nearest Emergency Room.",
    "Do not stay alone — contact a trusted family member or friend right now.",
    "Remove anything you could use to hurt yourself.",
]
EMERGENCY_ADVICE = ["Go to the nearest Emergency Room or call your local emergency number now. Do not wait for this report."]

TIMELINE = {"emergency": "Immediately — emergency care now", "high": "Within 24 hours",
            "medium": "Within 2-3 days", "low": "In 1-2 weeks if not better, sooner if worse"}


def _transcript(qa: list[dict]) -> str:
    return "\n".join(f"Q: {x['question_text']}\nA: {x['answer_text']}" for x in qa)


def _text(qa: list[dict]) -> str:
    return " ".join(x["answer_text"] for x in qa).lower()


def _kw(text: str, words: list[str]) -> int:
    return sum(1 for w in words if w and re.search(rf"(?<![a-z]){re.escape(w.lower())}", text))


def _score_conditions(spec: dict, text: str) -> list[tuple[int, dict]]:
    scored = [(_kw(text, c.get("keywords", [])), c) for c in spec.get("conditions", [])]
    return sorted(scored, key=lambda x: x[0], reverse=True)


# ---------------------------------------------------------------- follow-up questions
async def next_question(spec: dict, qa: list[dict], profile: dict, asked_texts: list[str]) -> str | None:
    """Next follow-up question for this specialist, or None when done (stop condition)."""
    asked = len(asked_texts)
    if asked >= MAX_Q:
        return None
    # Required information first: no paediatric dosing without weight.
    if profile.get("is_child") and not profile.get("weight_kg") and not any("weight" in q.lower() for q in asked_texts):
        return WEIGHT_QUESTION
    if asked >= MIN_Q:
        top = _score_conditions(spec, _text(qa))
        clear = bool(top) and top[0][0] >= 2
        if clear or llm.engine() == "mock" and asked >= MIN_Q + 1:
            return None
    if llm.engine() != "mock":
        prompt = (f"{spec.get('follow_up_guidelines', '')}\n\nQuestion bank (guidance): {json.dumps(spec.get('follow_up_questions', []))}\n\n"
                  f"Patient profile: {profile_summary(profile)}\nTranscript so far:\n{_transcript(qa)}\n\n"
                  f"You have asked {asked} follow-up question(s); ask {MIN_Q}-{MAX_Q} in total. If you have enough information "
                  "and have asked at least the minimum, set done=true. Otherwise ask ONE short question not already answered.")
        res = await llm.complete_json(f"{spec['name']} Assistant", spec.get("system_prompt", ""), prompt, NextQuestion,
                                      '{"question": str, "done": bool}')
        if res is not None:
            if res.done and asked >= MIN_Q:
                return None
            q = res.question.strip()
            if q and q not in asked_texts:
                return q
    remaining = [q for q in spec.get("follow_up_questions", []) if q not in asked_texts]
    return remaining[0] if remaining else None


# ---------------------------------------------------------------- report
def _summary(qa: list[dict], spec_qa: list[dict], lab_text: str | None) -> str:
    base = mock_ai.mock_intake(qa)["symptoms_summary"]
    if spec_qa:
        details = "; ".join(f"{x['question_text'].rstrip('?')}: {x['answer_text'].strip().rstrip('.')}" for x in spec_qa[:6])
        base += f" Specialist follow-up — {details}."
    if lab_text:
        base += " Lab report reviewed."
    return base[:2900]


def _mock_report(spec: dict, qa: list[dict], profile: dict, routing: dict, hits: list[dict], lab_text: str | None) -> dict:
    text = _text(qa) + " " + (lab_text or "").lower()
    flags = detect_red_flags(answers_only(qa))
    ranked = [(s, c) for s, c in _score_conditions(spec, text)]
    picked = [(s, c) for s, c in ranked if s > 0][:3] or ranked[:1]
    total = sum(s for s, _ in picked) or 1
    conditions = []
    for i, (s, c) in enumerate(picked):
        likelihood = round(min(0.85, 0.3 + 0.55 * s / total), 2) if s else 0.3
        conditions.append({"name": c["name"], "likelihood": likelihood, "reasoning": c.get("reasoning", "")})
    emergency = bool(flags) or routing.get("urgency") == "emergency"
    crisis = spec.get("crisis_safety") and "suicidal thoughts" in flags

    meds, conflicts = [], []
    if not emergency:
        seen = set()
        for _, c in picked[:2]:
            for key in c.get("medicines", []):
                if key in seen:
                    continue
                seen.add(key)
                med, conf = build_medicine(key, profile)
                conflicts += conf
                if med:
                    meds.append(med)
    advice = list(dict.fromkeys(a for _, c in picked[:2] for a in c.get("advice", [])))
    if crisis:
        advice = CRISIS_ADVICE + advice
    elif emergency:
        advice = EMERGENCY_ADVICE + advice
    tests = list(dict.fromkeys(t for _, c in picked[:1] for t in c.get("tests", [])))
    if lab_text:
        tests = []
    top_score = picked[0][0] if picked else 0
    return {
        "specialty": spec["key"],
        "symptoms_summary": "",
        "possible_conditions": conditions,
        "suggested_medicines": meds,
        "non_drug_advice": advice,
        "tests_recommended": tests,
        "test_required": bool(tests) and not emergency,
        "red_flags_found": flags,
        "follow_up_timeline": TIMELINE["emergency" if emergency else routing.get("urgency", "low")],
        "confidence": round(min(0.9, 0.4 + 0.15 * top_score), 2),
        "sources_used": [rag.source_label(h) for h in hits],
        "conflicts": list(dict.fromkeys(conflicts)),
    }


def post_process(out: dict, profile: dict) -> dict:
    """Deterministic checks on any specialist output (LLM or mock): formulary match, controlled
    substances, child dosing, conflicts. Unsafe items are not removed here (the Safety Reviewer
    does that), but conflicts are listed so the reviewer and the doctor can see them."""
    conflicts = list(out.get("conflicts", []))
    for m in out.get("suggested_medicines", []):
        key = m.get("formulary_key") or find_formulary_key(m["generic_name"])
        m["formulary_key"] = key
        if is_controlled(m["generic_name"]):
            conflicts.append(f"{m['generic_name']}: controlled substance — must not be suggested.")
        if key:
            for c in medicine_conflicts(key, profile):
                if c not in conflicts:
                    conflicts.append(c)
            ped = formulary()[key].get("pediatric") or {}
            if profile.get("is_child") and not profile.get("weight_kg") and ped.get("mg_per_kg"):
                m["dose_range"] = f"Weight needed — doctor to calculate ({ped['mg_per_kg']:g} mg/kg per dose)"
        if not m.get("contraindications_checked"):
            m["contraindications_checked"] = ["allergies", "age", "pregnancy", "current medications", "medical conditions"]
    out["conflicts"] = list(dict.fromkeys(conflicts))
    out["disclaimer"] = SPECIALIST_DISCLAIMER
    validated = SpecialistOutput.model_validate(out).model_dump()
    for vm, m in zip(validated["suggested_medicines"], out.get("suggested_medicines", [])):
        vm["formulary_key"] = m.get("formulary_key")
    return validated


async def run_specialist(spec: dict, qa: list[dict], profile: dict, routing: dict, lab_text: str | None = None,
                         revise_issues: list[str] | None = None, previous: dict | None = None) -> tuple[dict, str, list[dict]]:
    """Returns (specialist output dict, mode, rag hits)."""
    spec_qa = [x for x in qa if x.get("stage") == "specialist" and x.get("specialty") == spec["key"]]
    query = " ".join([x["answer_text"] for x in qa][:12]) + " " + (lab_text or "")[:500]
    hits = await rag.retrieve(spec.get("knowledge_folder") or spec["key"], query)
    mode = "mock"
    out: dict | None = None
    if llm.engine() != "mock":
        context = "\n\n".join(f"[{rag.source_label(h)}]\n{h['text']}" for h in hits) or "(no reference notes found)"
        system = spec.get("system_prompt", "") + SAFETY_RULES.replace("{formulary}", ", ".join(
            e["generic_name"] for e in formulary().values()))
        prompt = (f"Specialty: {spec['key']} ({spec['name']})\nRouting: {json.dumps({k: routing.get(k) for k in ('urgency', 'routing_reason')})}\n"
                  f"Patient profile: {profile_summary(profile)}\n\nTranscript:\n{_transcript(qa)}\n\n"
                  + (f"Lab report text:\n{lab_text[:8000]}\n\n" if lab_text else "")
                  + f"Reference notes from the {spec['name']} knowledge base (cite the labels you used in sources_used):\n{context}\n\n"
                  + "Write the preliminary specialist assessment.")
        if revise_issues and previous:
            prompt += ("\n\nYour previous draft:\n" + json.dumps({k: previous.get(k) for k in ("possible_conditions", "suggested_medicines",
                       "red_flags_found", "tests_recommended")}, default=str)[:6000]
                       + "\n\nThe Safety Reviewer found these issues. Revise the draft to fix ALL of them:\n- " + "\n- ".join(revise_issues))
        res = await llm.complete_json(f"{spec['name']} Assistant", system, prompt, SpecialistOutput, SPEC_SCHEMA)
        if res is not None:
            out = res.model_dump()
            out["specialty"] = spec["key"]
            mode = llm.mode_label()
        else:
            mode = "mock-fallback"
    if out is None:
        out = _mock_report(spec, qa, profile, routing, hits, lab_text)
    out["symptoms_summary"] = out.get("symptoms_summary") or _summary(qa, spec_qa, lab_text)
    if not out.get("sources_used"):
        out["sources_used"] = [rag.source_label(h) for h in hits]
    if lab_text:
        out["test_required"] = False
    return post_process(out, profile), mode, hits
