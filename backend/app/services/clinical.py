"""Deterministic clinical helpers shared by the specialist agents and the Safety Reviewer:
patient-profile extraction, formulary lookup, dosing and medicine safety checks.

Nothing here logs patient data.
"""
from __future__ import annotations

import re

from .language import to_ascii_digits
from .specialties import formulary

CHILD_WORDS = re.compile(r"\b(my (child|son|daughter|baby|kid)|infant|toddler|newborn|mera (beta|bacha|baccha)|meri (beti|bachi|bacchi)|mere (bache|bachay|bacche))\b", re.I)

# Controlled / narcotic / sedative-hypnotic medicines: never suggested, always flagged.
CONTROLLED = {
    "tramadol", "codeine", "morphine", "oxycodone", "hydrocodone", "fentanyl", "pethidine", "meperidine",
    "methadone", "buprenorphine", "tapentadol", "nalbuphine", "pentazocine", "dextropropoxyphene",
    "alprazolam", "diazepam", "lorazepam", "clonazepam", "bromazepam", "midazolam", "chlordiazepoxide",
    "temazepam", "nitrazepam", "zolpidem", "zopiclone", "eszopiclone", "phenobarbital", "butalbital",
    "methylphenidate", "amphetamine", "dexamphetamine", "lisdexamfetamine", "modafinil", "ketamine",
    "pregabalin", "gabapentin", "cannabis", "dronabinol",
}

# Words in "current medications" -> drug classes (for interaction checks).
MED_CLASSES = {
    "anticoagulant": ["warfarin", "apixaban", "rivaroxaban", "dabigatran", "edoxaban", "heparin", "enoxaparin", "blood thinner"],
    "antiplatelet": ["aspirin", "clopidogrel", "ticagrelor", "prasugrel", "loprin", "disprin"],
    "clopidogrel": ["clopidogrel", "plavix"],
    "ssri": ["sertraline", "fluoxetine", "escitalopram", "citalopram", "paroxetine", "fluvoxamine"],
    "snri": ["venlafaxine", "duloxetine", "desvenlafaxine"],
    "maoi": ["phenelzine", "tranylcypromine", "selegiline", "moclobemide", "isocarboxazid"],
    "ace_inhibitor": ["lisinopril", "enalapril", "ramipril", "captopril", "perindopril"],
    "arb": ["losartan", "valsartan", "telmisartan", "irbesartan", "olmesartan", "candesartan"],
    "beta_blocker": ["propranolol", "atenolol", "bisoprolol", "metoprolol", "carvedilol", "nebivolol"],
    "nsaid": ["ibuprofen", "diclofenac", "naproxen", "mefenamic", "ketorolac", "celecoxib", "brufen", "ponstan"],
    "triptan": ["sumatriptan", "rizatriptan", "zolmitriptan"],
    "tramadol": ["tramadol"],
}

# Words in "allergies" -> drug classes they rule out.
ALLERGY_CLASSES = {
    "penicillin": ["penicillin", "amoxicillin", "amoxil", "ampicillin", "augmentin", "co-amoxiclav", "cloxacillin", "beta-lactam", "beta lactam"],
    "nsaid": ["nsaid", "ibuprofen", "aspirin", "diclofenac", "naproxen", "brufen", "painkiller allergy", "mefenamic"],
    "sulfonamide": ["sulfa", "sulpha", "sulfonamide", "cotrimoxazole", "septran"],
    "antihistamine": ["cetirizine", "antihistamine", "loratadine"],
    "ssri": ["sertraline", "ssri", "fluoxetine"],
    "ppi": ["omeprazole", "ppi", "esomeprazole", "pantoprazole"],
}

NEGATIVE = re.compile(r"^\s*(no|none|nil|nothing|not really|n/?a|no known|nope|na|nahi|nahin|nai|koi nahi|kuch nahi|ji nahi|نہیں|کوئی نہیں)(?![a-z])", re.I)

CHECKS_PERFORMED = ["allergies", "age", "pregnancy", "current medications", "medical conditions"]


# ---------------------------------------------------------------- patient profile
def _answer_for(qa: list[dict], *keys: str) -> str:
    for x in qa:
        q = x["question_text"].lower()
        if any(k in q for k in keys):
            return x["answer_text"].strip()
    return ""


def _number(text: str) -> float | None:
    m = re.search(r"\b(\d{1,3}(?:\.\d)?)\b", text)
    return float(m.group(1)) if m else None


def extract_profile(qa: list[dict]) -> dict:
    """Pull age / weight / pregnancy / allergies / medications / conditions out of the transcript."""
    qa = [{**x, "answer_text": to_ascii_digits(x["answer_text"])} for x in qa]
    all_text = "\n".join(f"{x['question_text']} {x['answer_text']}" for x in qa)
    answers_text = " ".join(x["answer_text"] for x in qa)

    age: float | None = None
    age_ans = _answer_for(qa, " age", "how old", "age?", "your age")
    if age_ans:
        m = re.search(r"(\d{1,2})\s*(month|mon)", age_ans, re.I)
        age = round(int(m.group(1)) / 12, 2) if m else _number(age_ans)
    if age is None:
        m = re.search(r"(\d{1,3})\s*(?:years?|yrs?|year[- ]old|saal|sal|baras|برس|سال)", answers_text, re.I)
        if m:
            age = float(m.group(1))
        else:
            m = re.search(r"(\d{1,2})\s*months?\s*old", answers_text, re.I)
            if m:
                age = round(int(m.group(1)) / 12, 2)
    if age is not None and not (0 <= age <= 120):
        age = None

    weight: float | None = None
    w_ans = _answer_for(qa, "weight", "weigh")
    if w_ans:
        weight = _number(w_ans)
    if weight is None:
        m = re.search(r"(\d{1,3}(?:\.\d)?)\s*(?:kg|kgs|kilo|کلو)", answers_text, re.I)
        if m:
            weight = float(m.group(1))
    if weight is not None and not (1 <= weight <= 300):
        weight = None

    preg_ans = _answer_for(qa, "pregnan")
    pregnant: bool | None = None
    if preg_ans:
        pregnant = not bool(NEGATIVE.match(preg_ans)) and "not" not in preg_ans.lower()
    elif re.search(r"\b(i am|i'm|currently)\s+pregnant\b|\bpregnant\b(?!.*\bnot\b)", answers_text, re.I) and not re.search(r"not pregnant", answers_text, re.I):
        pregnant = True

    def clean(v: str) -> str:
        return "" if (not v or NEGATIVE.match(v)) else v

    allergies = clean(_answer_for(qa, "allerg"))
    meds = clean(_answer_for(qa, "medication", "medicine", "taking any", "tablets"))
    conditions = clean(_answer_for(qa, "existing", "condition", "history", "illness"))

    child = (age is not None and age < 14) or bool(CHILD_WORDS.search(all_text))
    return {
        "age": age, "weight_kg": weight, "pregnant": pregnant,
        "allergies": allergies, "current_medications": meds, "conditions": conditions,
        "is_child": child,
    }


def profile_summary(p: dict) -> str:
    """Non-identifying profile line for prompts (no names)."""
    parts = [f"age: {p['age']:g}" if p.get("age") is not None else "age: unknown"]
    parts.append(f"weight: {p['weight_kg']:g} kg" if p.get("weight_kg") else "weight: unknown")
    parts.append("pregnant: yes" if p.get("pregnant") else "pregnant: no/unknown")
    parts.append(f"allergies: {p.get('allergies') or 'none reported'}")
    parts.append(f"current medications: {p.get('current_medications') or 'none reported'}")
    parts.append(f"conditions: {p.get('conditions') or 'none reported'}")
    return "; ".join(parts)


# ---------------------------------------------------------------- formulary
def _classes_in(text: str, table: dict[str, list[str]]) -> set[str]:
    t = text.lower()
    return {cls for cls, words in table.items() if any(w in t for w in words)}


def find_formulary_key(name: str) -> str | None:
    n = name.lower().strip()
    if not n:
        return None
    items = formulary().items()
    for key, e in items:
        names = [key.replace("_", " "), e["generic_name"].lower(), *[b.lower() for b in e.get("brand_examples", [])]]
        if any(x and (x in n or (len(n) > 3 and n in x)) for x in names):
            return key
    for key, e in items:  # looser: first word of the generic name ("ibuprofen 400 mg tablets")
        first_word = e["generic_name"].lower().split()[0].strip("(),")
        if len(first_word) > 4 and first_word not in {"oral", "saline"} and re.search(rf"\b{re.escape(first_word)}\b", n):
            return key
    return None


def is_controlled(name: str) -> bool:
    n = name.lower()
    return any(c in n for c in CONTROLLED)


def medicine_conflicts(key: str, p: dict) -> list[str]:
    """Allergy, age, pregnancy, condition and interaction conflicts for a formulary medicine."""
    e = formulary()[key]
    gname = e["generic_name"]
    out: list[str] = []
    classes = set(e.get("classes", []))
    allergy_text = (p.get("allergies") or "").lower()
    if allergy_text:
        hit = classes & _classes_in(allergy_text, ALLERGY_CLASSES)
        first = gname.lower().split()[0]
        if hit or first in allergy_text:
            out.append(f"{gname}: patient reports allergy ({p['allergies']}) — conflicts with {', '.join(sorted(hit)) or first}.")
    age = p.get("age")
    if age is not None and age < float(e.get("min_age_years", 0) or 0):
        out.append(f"{gname}: not recommended under {e['min_age_years']} years (patient age {age:g}).")
    if p.get("is_child") and e.get("pediatric") is None and (age is None or age < 14):
        out.append(f"{gname}: no paediatric dosing in the formulary — not for children without specialist input.")
    if p.get("pregnant") and e.get("pregnancy") == "avoid":
        out.append(f"{gname}: should be avoided in pregnancy.")
    cond_text = (p.get("conditions") or "").lower() + " " + (p.get("history_text") or "").lower()
    for c in e.get("avoid_if", []):
        if c.lower() in cond_text:
            out.append(f"{gname}: caution/avoid with {c}.")
    med_classes = _classes_in(p.get("current_medications") or "", MED_CLASSES)
    for cls in e.get("interacts_with", []):
        if cls in med_classes:
            out.append(f"{gname}: interaction with current medication ({cls.replace('_', ' ')}).")
    return out


def dose_for(key: str, p: dict) -> tuple[str, str, list[str]]:
    """Return (dose_range, frequency, extra_conflicts) adjusted for children."""
    e = formulary()[key]
    adult = e["adult"]
    if not p.get("is_child"):
        return adult["dose_range"], adult["frequency"], []
    ped = e.get("pediatric")
    if not ped:
        return "Not for children", "—", []
    mgkg = ped.get("mg_per_kg")
    if mgkg:
        w = p.get("weight_kg")
        if not w:
            return (f"Weight needed — doctor to calculate ({mgkg:g} mg/kg per dose)", ped["frequency"],
                    [f"{e['generic_name']}: child's weight is unknown, so no dose was calculated."])
        dose = round(mgkg * w)
        max_day = ped.get("max_mg_per_kg_day")
        cap = f", max {round(max_day * w)} mg/day" if max_day else ""
        return f"{dose} mg per dose ({mgkg:g} mg/kg × {w:g} kg{cap})", ped["frequency"], []
    return "As per frequency", ped["frequency"], []


def build_medicine(key: str, p: dict, purpose: str | None = None) -> tuple[dict | None, list[str]]:
    """Formulary entry -> suggested medicine dict, plus the conflicts found. Returns (None, conflicts)
    when the medicine must not be suggested for this patient."""
    if key not in formulary():
        return None, []
    e = formulary()[key]
    conflicts = medicine_conflicts(key, p)
    dose, freq, extra = dose_for(key, p)
    if dose == "Not for children":
        return None, conflicts or [f"{e['generic_name']}: not suitable for children."]
    blocking = [c for c in conflicts if "allergy" in c or "not recommended under" in c or "avoided in pregnancy" in c
                or "not for children" in c]
    if blocking:
        return None, conflicts
    med = {
        "generic_name": e["generic_name"],
        "brand_examples": list(e.get("brand_examples", [])),
        "dose_range": dose,
        "frequency": freq,
        "duration": e["adult"].get("duration", ""),
        "purpose": purpose or e.get("purpose", ""),
        "contraindications_checked": list(CHECKS_PERFORMED),
        "warnings": list(e.get("warnings", [])) + [c for c in conflicts if c not in blocking] + extra,
        "formulary_key": key,
    }
    return med, conflicts + extra
