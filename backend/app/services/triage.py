"""Master Triage Agent (Codi).

After the doctor's base questions, Codi asks 2-4 clarifying questions, then routes the patient to a
specialist. Output is a validated TriageOutput. Deterministic rules always run on top of the LLM:
  - confidence < 0.6           -> General Physician
  - child (< 14 years)         -> Pediatrician first
  - emergency red flags (regex) -> urgency "emergency"
"""
from __future__ import annotations

import re

from ..models.agents import NextQuestion, TriageOutput
from . import llm
from .clinical import extract_profile, profile_summary
from .language import with_glosses
from .safety import answers_only, detect_red_flags
from .specialties import FALLBACK, all_specialties

MIN_Q, MAX_Q = 2, 4
CONFIDENCE_FLOOR = 0.6

# Which specialist owns each emergency red flag (if that specialist exists).
EMERGENCY_SPECIALTY = {
    "chest pain": "cardiology", "breathing trouble": "pulmonology", "stroke signs": "neurology",
    "loss of consciousness": "neurology", "suicidal thoughts": "psychiatry", "severe bleeding": FALLBACK,
}

MOCK_ITEMS = [
    {"id": "codi_detail", "en": "Can you tell me a bit more about the main problem — where exactly is it, and what does it feel like?",
     "ur": "Apni asal takleef ke baare mein thora aur batayein — yeh bilkul kahan hai, aur kaisi mehsoos hoti hai?"},
    {"id": "codi_course", "en": "Did it start suddenly or slowly, and is it getting better, worse or staying the same?",
     "ur": "Kya yeh achanak shuru hua ya aahista aahista, aur kya behtar ho raha hai, bigar raha hai ya waisa hi hai?",
     "known_if": ["sudden", "slowly", "gradually", "getting worse", "getting better"]},
    {"id": "codi_other", "en": "Do you have any other symptoms with it, such as fever, vomiting, cough, rash, dizziness or trouble breathing?",
     "ur": "Kya saath mein koi aur takleef bhi hai, jaise bukhar, ulti, khansi, daane, chakkar ya saans ki takleef?"},
]
AGE_ITEM = {"id": "codi_age", "en": "How old is the patient? If it is a child, please also tell me their weight in kilograms.",
            "ur": "Mareez ki umar kya hai? Agar bacha hai to us ka wazan kilo mein bhi batayein."}
MOCK_QUESTIONS = [q["en"] for q in MOCK_ITEMS]
AGE_QUESTION = AGE_ITEM["en"]

TRIAGE_SYSTEM = """You are Codi, the master triage agent of a clinic. You ask short, simple clarifying questions
about the patient's main complaint (one at a time) and then route the patient to the right specialist.
You never diagnose. Emergency red flags (chest pain, breathing difficulty, stroke signs, severe bleeding,
suicidal thoughts, unconsciousness) must be routed with urgency "emergency" immediately."""


def _transcript(qa: list[dict]) -> str:
    return "\n".join(f"Q: {x['question_text']}\nA: {x['answer_text']}" for x in qa)


def complaint_text(qa: list[dict]) -> str:
    for x in qa:
        q = x["question_text"].lower()
        if any(k in q for k in ("main", "complaint", "problem", "bring", "symptom")):
            return x["answer_text"]
    return qa[1]["answer_text"] if len(qa) > 1 else (qa[0]["answer_text"] if qa else "")


def _severity(qa: list[dict]) -> int | None:
    for x in qa:
        q = x["question_text"].lower()
        if any(k in q for k in ("severity", "scale", "1-10", "1 to 10", "how bad", "severe")):
            m = re.search(r"\b(10|[1-9])\b", x["answer_text"])
            if m:
                return int(m.group(1))
    return None


def _kw_hits(text: str, keywords: list[str]) -> int:
    t = text.lower()
    return sum(1 for k in keywords if k and re.search(rf"(?<![a-z]){re.escape(k.lower())}", t))


def _first_position(text: str, keywords: list[str]) -> int:
    t = text.lower()
    found = [m.start() for k in keywords if k for m in [re.search(rf"(?<![a-z]){re.escape(k.lower())}", t)] if m]
    return min(found) if found else 10_000


def _urgency(qa: list[dict], flags: list[str]) -> str:
    if flags:
        return "emergency"
    sev = _severity(qa)
    if sev is not None and sev >= 8:
        return "high"
    if sev is not None and sev >= 5:
        return "medium"
    return "low"


async def mock_route(qa: list[dict]) -> dict:
    specs = [s for s in await all_specialties(include_disabled=False)]
    keys = {s["key"] for s in specs}
    profile = extract_profile(qa)
    all_text = with_glosses(" ".join(x["answer_text"] for x in qa))
    complaint = with_glosses(complaint_text(qa))
    flags = detect_red_flags(answers_only(qa))

    scores: dict[str, int] = {}
    distinct: dict[str, int] = {}
    for s in specs:
        if s.get("age_rule") or s["key"] == FALLBACK:
            continue
        hits = _kw_hits(all_text, s["trigger_keywords"]) + _kw_hits(complaint, s["trigger_keywords"])  # complaint x2
        if hits:
            scores[s["key"]] = hits
            distinct[s["key"]] = _kw_hits(all_text, s["trigger_keywords"])
    # ties go to the specialty whose keyword the patient mentioned first ("headache with nausea" -> neurology)
    first_pos = {k: _first_position(complaint, next(s for s in specs if s["key"] == k)["trigger_keywords"]) for k in scores}
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], first_pos[kv[0]]))

    if ranked:
        top_key, top = ranked[0]
        total = sum(v for _, v in ranked)
        confidence = round(min(0.95, 0.45 + 0.5 * (top / total) * min(1.0, top / 2)), 2)
        # a second specialist only when its own pattern is clear (2+ different keywords)
        secondary = [k for k, v in ranked[1:3] if v >= max(2, top * 0.5) and distinct.get(k, 0) >= 2]
        reason = f"Complaint matches {top_key} keywords ({top} hit{'s' if top != 1 else ''})."
    else:
        top_key, confidence, secondary = FALLBACK, 0.4, []
        reason = "No clear specialty pattern in the complaint."

    if flags:
        owner = next((EMERGENCY_SPECIALTY[f] for f in flags if EMERGENCY_SPECIALTY.get(f) in keys), None)
        if owner and owner != top_key:
            secondary = [top_key] + secondary if top_key != FALLBACK else secondary
            top_key = owner
        confidence = max(confidence, 0.9)
        reason = f"Emergency red flags: {', '.join(flags)}. " + reason

    out = {
        "primary_specialty": top_key, "secondary_specialties": [k for k in secondary if k != top_key][:2],
        "urgency": _urgency(qa, flags), "routing_reason": reason, "confidence": confidence,
    }
    return apply_rules(out, profile, flags, keys)


def apply_rules(out: dict, profile: dict, flags: list[str], keys: set[str]) -> dict:
    """Deterministic safety rules on top of any router (mock or LLM)."""
    out = dict(out)
    if out["primary_specialty"] not in keys:
        out["routing_reason"] += f" Unknown specialty '{out['primary_specialty']}', using General Physician."
        out["primary_specialty"] = FALLBACK
    out["secondary_specialties"] = [s for s in dict.fromkeys(out.get("secondary_specialties", []))
                                    if s in keys and s != out["primary_specialty"] and s != FALLBACK][:2]
    if flags:
        out["urgency"] = "emergency"
    if out["confidence"] < CONFIDENCE_FLOOR and out["urgency"] != "emergency" and out["primary_specialty"] != FALLBACK:
        out["secondary_specialties"] = [out["primary_specialty"], *out["secondary_specialties"]][:2]
        out["primary_specialty"] = FALLBACK
        out["routing_reason"] += f" Confidence {out['confidence']:.2f} is below {CONFIDENCE_FLOOR}, so the General Physician reviews first."
    if profile.get("is_child") and "pediatrics" in keys and out["primary_specialty"] != "pediatrics":
        prev = out["primary_specialty"]
        out["secondary_specialties"] = [s for s in [prev, *out["secondary_specialties"]] if s != FALLBACK][:2]
        out["primary_specialty"] = "pediatrics"
        out["routing_reason"] += " Patient is a child (under 14), so the Pediatrician leads."
    return TriageOutput.model_validate(out).model_dump()


async def route(qa: list[dict]) -> tuple[dict, str]:
    """Returns (TriageOutput dict, mode)."""
    specs = await all_specialties(include_disabled=False)
    keys = {s["key"] for s in specs}
    if llm.engine() != "mock":
        catalogue = "\n".join(f"- {s['key']}: {s['name']} — {s.get('description', '')} (keywords: {', '.join(s['trigger_keywords'][:12])})"
                              for s in specs)
        prompt = (f"Specialists available:\n{catalogue}\n\nPatient profile: {profile_summary(extract_profile(qa))}\n\n"
                  f"Intake transcript:\n{_transcript(qa)}\n\nChoose the best primary specialist (use the key), up to 2 secondary "
                  "specialists if other systems are clearly involved, urgency, a one-sentence routing reason and your confidence 0-1.")
        res = await llm.complete_json("Master Triage Agent (Codi)", TRIAGE_SYSTEM, prompt, TriageOutput,
                                      '{"primary_specialty": str, "secondary_specialties": [str], "urgency": "low"|"medium"|"high"|"emergency", "routing_reason": str, "confidence": float}')
        if res is not None:
            flags = detect_red_flags(answers_only(qa))
            return apply_rules(res.model_dump(), extract_profile(qa), flags, keys), llm.mode_label()
        out = await mock_route(qa)
        return out, "mock-fallback"
    return await mock_route(qa), "mock"


def _similar(a: str, b: str) -> bool:
    ta, tb = set(re.findall(r"[a-z]{3,}", a.lower())), set(re.findall(r"[a-z]{3,}", b.lower()))
    return bool(ta and tb) and len(ta & tb) / len(ta | tb) >= 0.6


async def next_question_item(qa: list[dict], asked: list[dict], lang: str | None = None) -> dict | None:
    """Next clarifying question as {id, en, ur}, or None when triage has enough information.
    Never repeats a question, and skips one the patient has already answered in their own words."""
    n = len(asked)
    if n >= MAX_Q:
        return None
    profile = extract_profile(qa)
    if n >= MIN_Q:
        # stop early when the routing is already clear and the age is known
        probe = await mock_route(qa)
        if probe["confidence"] >= 0.8 and profile.get("age") is not None:
            return None
    asked_ids = {a.get("id") for a in asked}
    asked_en = [a.get("en", "") for a in asked]
    if llm.engine() != "mock":
        language = "Roman Urdu (Urdu written in English letters, simple words)" if lang == "ur" else "simple English"
        prompt = (f"Intake transcript so far:\n{_transcript(qa)}\n\nAlready asked: {asked_en}\n"
                  f"You have asked {n} clarifying question(s); ask between {MIN_Q} and {MAX_Q} in total. If you already know "
                  "enough to route the patient, set done=true. Otherwise ask ONE short, simple question about the main complaint "
                  f"that is not already answered or asked. Write `question` in {language} and `question_en` in English.")
        res = await llm.complete_json("Master Triage Agent (Codi)", TRIAGE_SYSTEM, prompt, NextQuestion,
                                      '{"question": str, "question_en": str, "done": bool}')
        if res is not None:
            if res.done and n >= MIN_Q:
                return None
            en = (res.question_en or res.question).strip()
            if en and not any(_similar(en, a) for a in asked_en):
                return {"id": f"codi_llm_{n + 1}", "en": en, "ur": res.question.strip() if lang == "ur" else None}
    said = with_glosses(" ".join(x["answer_text"] for x in qa)).lower()
    bank = [q for q in MOCK_ITEMS if not (q.get("known_if") and any(k in said for k in q["known_if"]))]
    if profile.get("age") is None:
        bank.append(AGE_ITEM)
    remaining = [q for q in bank if q["id"] not in asked_ids and q["en"] not in asked_en]
    return remaining[0] if remaining else None


async def next_question(qa: list[dict], asked: int) -> str | None:
    """Backward-compatible helper (question text only)."""
    item = await next_question_item(qa, [{"id": q["id"], "en": q["en"]} for q in (MOCK_ITEMS + [AGE_ITEM])[:asked]])
    return item["en"] if item else None
