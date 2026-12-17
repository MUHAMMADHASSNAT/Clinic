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
from functools import lru_cache

import yaml

from ..models.agents import SPECIALIST_DISCLAIMER, NextQuestion, SpecialistOutput
from . import llm, mock_ai, rag
from .clinical import build_medicine, find_formulary_key, is_controlled, medicine_conflicts, profile_summary
from .safety import answers_only, detect_red_flags
from ..config import get_settings
from .language import is_no, is_yes, with_glosses
from .specialties import formulary, yaml_specialties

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
    return with_glosses(" ".join(x["answer_text"] for x in qa)).lower()


def _kw(text: str, words: list[str]) -> int:
    return sum(1 for w in words if w and re.search(rf"(?<![a-z]){re.escape(w.lower())}", text))


def _score_conditions(spec: dict, text: str) -> list[tuple[int, dict]]:
    scored = [(_kw(text, c.get("keywords", [])), c) for c in spec.get("conditions", [])]
    return sorted(scored, key=lambda x: x[0], reverse=True)


# ---------------------------------------------------------------- adaptive follow-up questions
WEIGHT_ITEM = {"id": "weight", "en": WEIGHT_QUESTION,
               "ur": "Bache ka wazan kitne kilo hai? Is se doctor mehfooz dose tay kar sakenge.", "safety": True}
CONFIRM_TEXT = {  # what a "yes" to a yes_flag question confirms; worded so safety.py's patterns catch it
    "chest pain": "chest pain", "stroke signs": "sudden weakness", "breathing trouble": "difficulty breathing",
    "loss of consciousness": "fits", "suicidal thoughts": "thoughts to end my life", "severe bleeding": "heavy bleeding",
}
NEGATION = re.compile(r"(?<![a-z])(no|not|never|none|nahi|nahin|nai|kabhi nahi|don'?t|doesn'?t|didn'?t|isn'?t|haven'?t)(?![a-z])", re.I)


@lru_cache
def question_bank() -> dict[str, list[dict]]:
    try:
        data = yaml.safe_load(get_settings().question_bank_file.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        data = {}
    out: dict[str, list[dict]] = {}
    for k, v in data.items():
        out[k] = []
        for q in v or []:
            q = dict(q)
            ev = dict(q.get("evidence") or {})
            for b, name in ((True, "yes"), (False, "no")):  # YAML 1.1 reads `yes:` / `no:` keys as booleans
                if b in ev:
                    ev[name] = ev.pop(b)
            q["evidence"] = ev
            out[k].append(q)
    return out


def bank_for(spec: dict) -> list[dict]:
    """Bank questions for this specialty + any question a doctor added on the Specialties page."""
    bank = [dict(q) for q in question_bank().get(spec["key"], [])]
    defaults = next((y.get("follow_up_questions", []) for y in yaml_specialties() if y["key"] == spec["key"]), [])
    custom = [q for q in spec.get("follow_up_questions", []) if q not in defaults or not bank]
    bank += [{"id": f"custom_{i}", "en": q, "ur": None} for i, q in enumerate(custom)]
    bank += [dict(q) for q in question_bank().get("_common", [])]
    return bank


def affirmative(answer: str) -> bool | None:
    """True / False for a clear yes / no, None when the answer does not say."""
    if is_yes(answer):
        return True
    if is_no(answer) or NEGATION.search(answer):
        return False
    return True if len(answer.split()) >= 2 else None


def confirms_yes(answer: str) -> bool:
    """Stricter than affirmative(): for red-flag questions only a real "yes" (or "sometimes") counts."""
    a = answer.lower()
    if is_no(answer) or NEGATION.search(a):
        return False
    return is_yes(answer) or bool(re.search(r"(?<![a-z])(yes|haan|han|ji haan|sometimes|kabhi kabhi|often|aksar)(?![a-z])", a))


def _cond_for(key: str, conditions: list[dict]) -> dict | None:
    k = key.lower()
    return next((c for c in conditions if c["name"].lower().startswith(k)), None)


def _words_in(text: str, words: list) -> bool:
    return any(re.search(rf"(?<![a-z0-9]){re.escape(str(w).lower())}(?![a-z0-9])", text) for w in words)


def evidence_delta(q: dict, answer: str, conditions: list[dict]) -> dict[str, float]:
    ev = q.get("evidence") or {}
    a = with_glosses(answer).lower()
    delta: dict[str, float] = {}

    def add(mapping: dict) -> None:
        for key, pts in (mapping or {}).items():
            c = _cond_for(key, conditions)
            if c:
                delta[c["name"]] = delta.get(c["name"], 0) + float(pts)
    yn = affirmative(answer)
    if yn is True:
        add(ev.get("yes"))
    elif yn is False:
        add(ev.get("no"))
    for m in ev.get("match") or []:
        if _words_in(a, m.get("any", [])):
            add(m.get("add"))
    return delta


def _targets(q: dict, conditions: list[dict]) -> set[str]:
    ev = q.get("evidence") or {}
    keys = list((ev.get("yes") or {}).keys()) + list((ev.get("no") or {}).keys())
    for m in ev.get("match") or []:
        keys += list((m.get("add") or {}).keys())
    return {c["name"] for k in keys for c in [_cond_for(k, conditions)] if c}


def condition_scores(spec: dict, qa: list[dict]) -> dict[str, float]:
    """Keyword evidence from everything the patient said + evidence from answers to bank questions."""
    conditions = spec.get("conditions", [])
    text = _text(qa)
    scores = {c["name"]: float(_kw(text, c.get("keywords", []))) for c in conditions}
    by_id = {q["id"]: q for q in bank_for(spec)}
    for x in qa:
        q = by_id.get(x.get("bank_id") or "")
        if q and x.get("specialty") in (None, spec["key"]):
            for name, pts in evidence_delta(q, x["answer_text"], conditions).items():
                scores[name] = scores.get(name, 0) + pts
    return scores


def ranked_conditions(spec: dict, qa: list[dict]) -> list[tuple[float, dict]]:
    scores = condition_scores(spec, qa)
    return sorted(((scores.get(c["name"], 0.0), c) for c in spec.get("conditions", [])), key=lambda x: x[0], reverse=True)


def _known(q: dict, text: str) -> bool:
    return bool(q.get("known_if")) and _words_in(text, q["known_if"])


def _similar(a: str, b: str) -> bool:
    ta, tb = set(re.findall(r"[a-z]{3,}", a.lower())), set(re.findall(r"[a-z]{3,}", b.lower()))
    return bool(ta and tb) and len(ta & tb) / len(ta | tb) >= 0.6


def plan_next(spec: dict, qa: list[dict], profile: dict, asked: list[dict]) -> tuple[dict | None, str]:
    """Pick the next bank question (or None) and a short reason for the agent trace."""
    n = len(asked)
    if n >= MAX_Q:
        return None, "question limit reached"
    asked_ids = {a.get("id") for a in asked}
    asked_texts = [a.get("en", "") for a in asked]
    if profile.get("is_child") and not profile.get("weight_kg") and "weight" not in asked_ids \
            and not any("weight" in t.lower() for t in asked_texts):
        return WEIGHT_ITEM, "weight is needed before any child dose"

    text = _text(qa)
    conditions = spec.get("conditions", [])
    ranked = ranked_conditions(spec, qa)
    top = ranked[0][0] if ranked else 0
    second = ranked[1][0] if len(ranked) > 1 else 0
    candidates = [q for q in bank_for(spec) if q["id"] not in asked_ids
                  and not any(_similar(q["en"], t) for t in asked_texts) and not _known(q, text)]
    safety_left = [q for q in candidates if q.get("safety")]
    clear = top >= 4 and top - second >= 3
    if n >= MIN_Q and not safety_left and (clear or n >= MIN_Q + 1):
        return None, f"enough information (leading: {ranked[0][1]['name']})" if ranked else "enough information"
    if not candidates:
        return None, "no unanswered questions left"
    if safety_left and MAX_Q - n <= len(safety_left):
        q = safety_left[0]
        return q, "safety screening"

    pos = [max(sc, 0) + 0.2 for sc, _ in ranked]  # conditions with no evidence yet count for little
    total = sum(pos) or 1
    p = {c["name"]: v / total for v, (_, c) in zip(pos, ranked)}
    lead = {c["name"] for _, c in ranked[:2]}

    def utility(i_q: tuple[int, dict]) -> float:
        i, q = i_q
        t = _targets(q, conditions)
        u = sum(p.get(c, 0) for c in t)
        if lead & t:
            u += 0.15 if len(lead & t) == 1 else 0.3  # separates the two most likely conditions
        if q.get("safety"):
            u += 0.25
        if q["id"].startswith("custom_"):
            u += 0.05
        if q["id"].startswith("common_"):
            u -= 1.0  # fillers: only when the specialty's own questions are used up
        return u - 0.01 * i
    q = max(enumerate(candidates), key=utility)[1]
    if n >= MIN_Q and not q.get("safety"):
        # past the minimum, only ask about conditions the patient's story actually points to
        hinted = {c["name"] for sc, c in ranked if sc > 0}
        if not (_targets(q, conditions) & hinted):
            return None, f"enough information (leading: {ranked[0][1]['name']})" if ranked else "enough information"
    targets = sorted(_targets(q, conditions) & lead) or sorted(_targets(q, conditions))
    reason = ("safety screening" if q.get("safety") and not targets else
              f"to tell apart {' vs '.join(targets[:2])}" if len(targets) >= 2 else
              f"to check {targets[0]}" if targets else "general history")
    return q, reason


async def next_question_item(spec: dict, qa: list[dict], profile: dict, asked: list[dict],
                             lang: str | None = None) -> tuple[dict | None, str]:
    """Next follow-up question as {id, en, ur, ...} (None when done) and the reason.

    Mock mode: plan_next() picks from the bank. LLM mode: the model sees the current differential and
    the unanswered bank questions and writes its own question (in the patient's language); the
    deterministic planner still decides when to stop and forces safety questions."""
    planned, reason = plan_next(spec, qa, profile, asked)
    if planned is None or planned["id"] == "weight" or (planned.get("safety") and "safety" in reason) or llm.engine() == "mock":
        return planned, reason
    ranked = ranked_conditions(spec, qa)[:3]
    differential = ", ".join(f"{c['name']} ({sc:.0f})" for sc, c in ranked) or "unclear"
    options = [q["en"] for q in bank_for(spec) if q["id"] not in {a.get("id") for a in asked}][:8]
    language = "Roman Urdu (Urdu written in English letters, simple words)" if lang == "ur" else "simple English"
    prompt = (f"{spec.get('follow_up_guidelines', '')}\n\nCurrent differential (evidence score): {differential}\n"
              f"Suggested questions not yet asked: {json.dumps(options)}\n"
              f"Patient profile: {profile_summary(profile)}\nTranscript so far:\n{_transcript(qa)}\n\n"
              f"Already asked: {json.dumps([a.get('en') for a in asked])}\n"
              "Think like a specialist: ask the ONE question whose answer best separates the most likely conditions for "
              "THIS patient's story. Never repeat or rephrase a question already asked or already answered in the transcript. "
              f"Write `question` in {language} and `question_en` in English.")
    res = await llm.complete_json(f"{spec['name']} Assistant", spec.get("system_prompt", ""), prompt, NextQuestion,
                                  '{"question": str, "question_en": str, "target": str, "done": bool}')
    if res is not None and res.question.strip():
        en = (res.question_en or res.question).strip()
        if not any(_similar(en, a.get("en", "")) for a in asked):
            return {"id": f"llm_{len(asked) + 1}", "en": en, "ur": res.question.strip() if lang == "ur" else None,
                    "target": res.target}, f"LLM: {res.target or 'follow-up'}"
    return planned, reason


async def next_question(spec: dict, qa: list[dict], profile: dict, asked_texts: list[str]) -> str | None:
    """Backward-compatible helper: next question text (English) or None."""
    asked = [{"id": None, "en": t} for t in asked_texts]
    item, _ = await next_question_item(spec, qa, profile, asked)
    return item["en"] if item else None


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
    ranked = ranked_conditions(spec, qa)
    if lab_text:  # lab words can add keyword evidence too
        lab = with_glosses(lab_text).lower()
        ranked = sorted(((sc + _kw(lab, c.get("keywords", [])), c) for sc, c in ranked), key=lambda x: x[0], reverse=True)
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
