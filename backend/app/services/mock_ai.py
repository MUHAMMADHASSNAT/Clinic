"""Rule-based mock of the CrewAI agents. Used when no LLM key is set, or as a
fallback when the real LLM fails. Produces realistic, schema-valid output."""
import re

from .safety import detect_red_flags


def _qa_text(qa: list[dict]) -> str:
    return "\n".join(f"Q: {x['question_text']}\nA: {x['answer_text']}" for x in qa)


def _find(qa: list[dict], *keys: str) -> str:
    for x in qa:
        q = x["question_text"].lower()
        if any(k in q for k in keys):
            return x["answer_text"].strip()
    return ""


def _severity(qa: list[dict]) -> int | None:
    ans = _find(qa, "severity", "scale", "1-10", "1 to 10", "how bad")
    m = re.search(r"\b(10|[1-9])\b", ans)
    return int(m.group(1)) if m else None


def mock_intake(qa: list[dict]) -> dict:
    complaint = _find(qa, "main", "complaint", "problem", "bring") or "Not clearly stated"
    duration = _find(qa, "how long", "duration", "since", "when did")
    sev = _severity(qa)
    fever = _find(qa, "fever", "temperature")
    conditions = _find(qa, "existing", "condition", "history")
    meds = _find(qa, "medication", "medicine", "taking")
    allergies = _find(qa, "allerg")
    parts = [f"Chief complaint: {complaint}."]
    if duration:
        parts.append(f"Duration: {duration}.")
    if sev is not None:
        parts.append(f"Self-rated severity: {sev}/10.")
    if fever:
        parts.append(f"Fever: {fever}.")
    if conditions:
        parts.append(f"Existing conditions: {conditions}.")
    if meds:
        parts.append(f"Current medications: {meds}.")
    if allergies:
        parts.append(f"Allergies: {allergies}.")
    return {
        "symptoms_summary": " ".join(parts),
        "chief_complaint": complaint,
        "duration": duration,
        "severity": f"{sev}/10" if sev is not None else "",
        "red_flags": detect_red_flags(_qa_text(qa)),
    }


def _days(duration: str) -> int:
    d = duration.lower()
    m = re.search(r"(\d+)\s*(day|week|month)", d)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        return n * {"day": 1, "week": 7, "month": 30}[unit]
    if "week" in d:
        return 7
    if "month" in d:
        return 30
    return 1 if d else 0


def mock_diagnosis(qa: list[dict], intake: dict) -> dict:
    text = _qa_text(qa).lower()
    sev = _severity(qa) or 0
    days = _days(intake.get("duration", "")) or _days(" ".join(x["answer_text"] for x in qa))
    flags = intake.get("red_flags") or detect_red_flags(text)
    fever = bool(re.search(r"fever|temperature|chills", text)) and not re.search(r"fever:?\s*(no|none)|no fever", text)

    if flags:
        return {
            "possible_conditions": [
                {"name": "Possible acute emergency (" + ", ".join(flags) + ")", "likelihood": "high",
                 "rationale": "Reported symptoms match emergency warning signs."},
            ],
            "diagnosis": "Symptoms include emergency warning signs (" + ", ".join(flags) + "). An urgent in-person assessment is needed to rule out a serious cause.",
            "recommended_action": "Seek emergency care immediately. Do not drive yourself if you feel faint or short of breath.",
            "urgency": "emergency",
            "test_required": False,
            "test_name": None,
            "test_reason": None,
            "patient_friendly_summary": "Some of your symptoms can be signs of a serious problem. Please go to the nearest emergency room now.",
        }

    if re.search(r"thirst|urinat|pee a lot|sugar|diabet|blurr|weight loss", text):
        return {
            "possible_conditions": [
                {"name": "High blood sugar (possible diabetes mellitus)", "likelihood": "moderate",
                 "rationale": "Thirst, frequent urination or sugar-related history reported."},
                {"name": "Dehydration", "likelihood": "low", "rationale": "Can also cause thirst and tiredness."},
            ],
            "diagnosis": "Symptoms suggest possible high blood sugar. A blood sugar test is needed to confirm or rule out diabetes.",
            "recommended_action": "Get a Fasting Blood Sugar (FBS) and HbA1c test, drink enough water, and avoid sugary drinks until reviewed.",
            "urgency": "medium",
            "test_required": True,
            "test_name": "Blood sugar test (Fasting Blood Sugar + HbA1c)",
            "test_reason": "To check your blood sugar level and confirm or rule out diabetes.",
            "patient_friendly_summary": "Your symptoms may be linked to high blood sugar. A simple blood sugar test will help your doctor know for sure.",
        }

    if fever:
        long_fever = days >= 3
        urgency = "high" if sev >= 8 else "medium"
        return {
            "possible_conditions": [
                {"name": "Viral fever", "likelihood": "high" if not long_fever else "moderate",
                 "rationale": "Fever with general symptoms is most often viral."},
                {"name": "Bacterial infection (e.g. typhoid) or dengue", "likelihood": "moderate" if long_fever else "low",
                 "rationale": "Fever lasting 3+ days needs blood tests to rule these out."},
            ],
            "diagnosis": "Fever-related illness, most likely viral. " + ("Because the fever has lasted several days, a blood test is advised." if long_fever else "Monitor at home for now."),
            "recommended_action": "Rest, drink plenty of fluids, take paracetamol for fever if not allergic. "
            + ("Get a Complete Blood Count (CBC) test." if long_fever else "Contact the clinic if fever lasts more than 3 days."),
            "urgency": urgency,
            "test_required": long_fever,
            "test_name": "Complete Blood Count (CBC)" if long_fever else None,
            "test_reason": "To check for infection and platelet levels." if long_fever else None,
            "patient_friendly_summary": "You most likely have a common fever infection. "
            + ("A blood test (CBC) will help your doctor check for infection." if long_fever else "Rest and fluids should help."),
        }

    if re.search(r"tired|fatigue|weak|pale|dizz", text):
        return {
            "possible_conditions": [
                {"name": "Anaemia (low haemoglobin)", "likelihood": "moderate", "rationale": "Tiredness, weakness or dizziness reported."},
                {"name": "Vitamin D / B12 deficiency", "likelihood": "low", "rationale": "Common cause of ongoing fatigue."},
            ],
            "diagnosis": "Ongoing tiredness or weakness. Possible anaemia or nutritional deficiency.",
            "recommended_action": "Get a Complete Blood Count (CBC) test. Eat iron-rich food and rest well.",
            "urgency": "medium" if sev >= 6 else "low",
            "test_required": True,
            "test_name": "Complete Blood Count (CBC)",
            "test_reason": "To check your haemoglobin level for anaemia.",
            "patient_friendly_summary": "Your tiredness may be caused by low blood levels. A CBC blood test will help find the cause.",
        }

    urgency = "high" if sev >= 8 else ("medium" if sev >= 5 else "low")
    return {
        "possible_conditions": [
            {"name": "Minor self-limiting illness", "likelihood": "moderate", "rationale": "No warning signs reported."},
        ],
        "diagnosis": "No warning signs found in the answers. Symptoms are likely mild, but a doctor should confirm.",
        "recommended_action": "Rest, stay hydrated and monitor your symptoms. Book a routine visit if they get worse or do not improve within a week.",
        "urgency": urgency,
        "test_required": False,
        "test_name": None,
        "test_reason": None,
        "patient_friendly_summary": "Your symptoms do not look serious right now. Rest and keep an eye on them. Your doctor will review your answers.",
    }


def _num(pattern: str, text: str) -> float | None:
    m = re.search(pattern, text, re.I)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def mock_lab_analysis(extracted_text: str, previous: dict) -> dict:
    t = extracted_text or ""
    findings: list[str] = []
    abnormal = False
    glucose = _num(r"(?:fasting\s+)?(?:blood\s+)?(?:glucose|sugar|fbs)[^\d]{0,25}(\d{2,3}(?:\.\d)?)", t)
    hba1c = _num(r"hba1c[^\d]{0,20}(\d{1,2}(?:\.\d)?)", t)
    hb = _num(r"(?:haemoglobin|hemoglobin|\bhb\b|hgb)[^\d]{0,20}(\d{1,2}(?:\.\d)?)", t)
    wbc = _num(r"(?:wbc|white blood cells?|tlc)[^\d]{0,20}(\d{1,3}(?:,\d{3})?(?:\.\d+)?)", t)
    plt = _num(r"(?:platelets?|plt)[^\d]{0,20}(\d{1,3}(?:,\d{3})?(?:\.\d+)?)", t)

    diag = previous.get("diagnosis", "")
    action = previous.get("recommended_action", "")
    urgency = previous.get("urgency", "low")

    if glucose is not None:
        if glucose >= 126:
            findings.append(f"Fasting glucose {glucose:g} mg/dL - HIGH (diabetes range is 126 or more).")
            abnormal = True
            diag = "Blood sugar is in the diabetes range. Findings are consistent with diabetes mellitus (to be confirmed by the doctor)."
            action = "Book a doctor visit within a few days to start a treatment plan. Reduce sugar and refined carbs, walk daily, and recheck HbA1c in 3 months."
            urgency = "medium" if glucose < 250 else "high"
        elif glucose >= 100:
            findings.append(f"Fasting glucose {glucose:g} mg/dL - borderline (pre-diabetes range 100-125).")
            abnormal = True
            diag = "Blood sugar is slightly high (pre-diabetes range)."
            action = "Lifestyle changes: healthy diet, regular exercise and weight control. Recheck in 3 months."
            urgency = "low"
        else:
            findings.append(f"Fasting glucose {glucose:g} mg/dL - normal.")
    if hba1c is not None:
        status = "HIGH (diabetes range)" if hba1c >= 6.5 else ("borderline" if hba1c >= 5.7 else "normal")
        findings.append(f"HbA1c {hba1c:g}% - {status}.")
        abnormal = abnormal or hba1c >= 5.7
    if hb is not None:
        if hb < 12:
            findings.append(f"Haemoglobin {hb:g} g/dL - LOW (anaemia).")
            abnormal = True
            diag = "Blood test shows low haemoglobin, consistent with anaemia."
            action = "Doctor to assess cause of anaemia; iron supplements may be advised. Eat iron-rich foods."
            urgency = "high" if hb < 8 else "medium"
        else:
            findings.append(f"Haemoglobin {hb:g} g/dL - normal.")
    if wbc is not None:
        w = wbc * 1000 if wbc < 100 else wbc
        if w > 11000:
            findings.append(f"WBC {w:,.0f} /uL - HIGH (suggests infection).")
            abnormal = True
            diag = "Blood test shows a raised white cell count, suggesting a bacterial infection."
            action = "Doctor review needed to decide on antibiotics. Continue fluids and rest."
            urgency = "medium" if urgency in ("low", "medium") else urgency
        else:
            findings.append(f"WBC {w:,.0f} /uL - normal.")
    if plt is not None:
        p = plt * 1000 if plt < 1000 else plt
        if p < 150000:
            findings.append(f"Platelets {p:,.0f} /uL - LOW.")
            abnormal = True
            urgency = "high"
            action = "Low platelets: please contact the clinic today. Avoid aspirin and ibuprofen. " + action
        else:
            findings.append(f"Platelets {p:,.0f} /uL - normal.")

    if not findings:
        return {
            "analysis": "The report was received but no lab values could be read automatically. The doctor will review the original file.",
            "key_findings": ["No readable lab values found in the uploaded file."],
            "diagnosis": previous.get("diagnosis", "Awaiting doctor review."),
            "recommended_action": previous.get("recommended_action", "Wait for doctor review."),
            "urgency": urgency,
            "patient_friendly_summary": "We received your test report. Your doctor will read it and confirm the next steps.",
        }
    if not abnormal:
        diag = "Lab results are within normal limits. " + "Earlier concern is less likely; symptoms are probably mild and self-limiting."
        action = "No urgent action needed. Continue rest and fluids; contact the clinic if symptoms get worse."
        urgency = "low"
    return {
        "analysis": "Automated review of the uploaded lab report. " + " ".join(findings),
        "key_findings": findings,
        "diagnosis": diag,
        "recommended_action": action,
        "urgency": urgency,
        "patient_friendly_summary": ("Some of your test values are outside the normal range. " if abnormal else "Your test values look normal. ")
        + "Your doctor will review the results and confirm the next steps.",
    }
