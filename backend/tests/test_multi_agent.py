"""Multi-agent specialist flow (MULTI_AGENT_ENABLED=true, mock AI)."""
import pytest
from pydantic import ValidationError

from app.config import get_settings
from app.models.agents import SpecialistOutput, TriageOutput
from app.services import llm, rag, reviewer, triage
from app.services.clinical import build_medicine, extract_profile

BASE_QUESTIONS = [
    "What is your full name and age?",
    "What is the main problem that brings you here today?",
    "How long have you had this problem?",
    "On a scale of 1 to 10, how severe is it?",
    "Are you taking any medications right now?",
    "Do you have any allergies to medicines or food?",
]


def qa(*answers: str) -> list[dict]:
    return [{"question_text": q, "answer_text": a} for q, a in zip(BASE_QUESTIONS, answers)]


@pytest.fixture
def multi(monkeypatch):
    monkeypatch.setattr(get_settings(), "multi_agent_enabled", True)


@pytest.fixture
async def kb(client):
    await rag.ingest_folder()


# ---------------------------------------------------------------- routing
@pytest.mark.parametrize("answers, expected, urgency", [
    (("Sara, 30", "I have a bad headache on one side with nausea", "2 days", "6", "None", "None"), "neurology", None),
    (("Omar, 25", "Itchy red rash on my arms after a new soap", "3 days", "4", "None", "None"), "dermatology", None),
    (("Ali, 58", "Chest pain spreading to my left arm", "1 hour", "9", "Amlodipine", "None"), "cardiology", "emergency"),
    (("Hamza, 6 years old", "My child has fever since yesterday", "1 day", "5", "None", "None"), "pediatrics", None),
    (("Zara, 40", "I just feel unwell", "a while", "3", "None", "None"), "general", None),
    (("Ali, 34", "Throbbing headache on the right side with nausea", "2 days", "7", "None", "None"), "neurology", None),
])
async def test_routing(client, answers, expected, urgency):
    out, mode = await triage.route(qa(*answers))
    assert mode == "mock"
    assert out["primary_specialty"] == expected, out
    if urgency:
        assert out["urgency"] == urgency
    TriageOutput.model_validate(out)


async def test_low_confidence_goes_to_general(client):
    out = triage.apply_rules({"primary_specialty": "neurology", "secondary_specialties": [], "urgency": "low",
                              "routing_reason": "unsure", "confidence": 0.4}, {"is_child": False}, [], {"general", "neurology"})
    assert out["primary_specialty"] == "general"
    assert "neurology" in out["secondary_specialties"]


# ---------------------------------------------------------------- JSON validation
def test_json_validation():
    with pytest.raises(ValidationError):
        TriageOutput.model_validate({"primary_specialty": "neurology", "urgency": "urgent", "routing_reason": "x" * 5, "confidence": 0.7})
    with pytest.raises(ValidationError):
        SpecialistOutput.model_validate({"specialty": "neurology", "symptoms_summary": "Headache for two days",
                                         "possible_conditions": [{"name": "Migraine", "likelihood": 1.7}], "confidence": 0.5})
    assert llm.extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError):
        llm.extract_json("no json here")


async def test_llm_returns_none_in_mock_mode():
    assert llm.engine() == "mock"
    assert await llm.complete_json("x", "y", "z", TriageOutput, "{}") is None


# ---------------------------------------------------------------- safety reviewer
async def test_reviewer_catches_allergy_conflict(client):
    profile = extract_profile(qa("Bilal, 29", "Sore throat with fever", "3 days", "5", "None", "Penicillin"))
    amox = {"generic_name": "Amoxicillin", "brand_examples": [], "dose_range": "500 mg", "frequency": "every 8 hours",
            "duration": "5 days", "purpose": "infection", "contraindications_checked": [], "warnings": [], "formulary_key": "amoxicillin"}
    para, _ = build_medicine("paracetamol", profile)
    out = {"specialty": "ent", "symptoms_summary": "Sore throat", "possible_conditions": [{"name": "Tonsillitis", "likelihood": 0.6, "reasoning": ""}],
           "suggested_medicines": [amox, para], "red_flags_found": []}
    text = "\n".join(f"{x['question_text']} {x['answer_text']}" for x in qa("Bilal, 29", "Sore throat", "3 days", "5", "None", "Penicillin"))
    review = await reviewer.review(out, profile, text)
    assert review["approved_for_doctor"] is False
    assert any("Amoxicillin" in i and "allergy" in i for i in review["issues"])
    fixed, applied = reviewer.enforce(out, profile, text)
    assert [m["generic_name"] for m in fixed["suggested_medicines"]] == [para["generic_name"]]
    assert applied and (await reviewer.review(fixed, profile, text))["approved_for_doctor"]


async def test_reviewer_flags_controlled_and_unknown_medicines(client):
    profile = extract_profile(qa("Ali, 40", "Back pain", "2 days", "7", "None", "None"))
    meds = [{"generic_name": "Tramadol", "dose_range": "50 mg"}, {"generic_name": "Zorbalixin", "dose_range": "10 mg"}]
    review = await reviewer.review({"suggested_medicines": meds, "possible_conditions": [{"name": "x"}], "red_flags_found": []}, profile, "back pain")
    assert any("controlled" in i for i in review["issues"])
    assert any("formulary" in i for i in review["issues"])


def test_child_dose_needs_weight():
    no_weight = extract_profile(qa("Hamza, 6", "My child has fever", "1 day", "5", "None", "None"))
    med, conflicts = build_medicine("paracetamol", no_weight)
    assert "weight needed" in med["dose_range"].lower() and conflicts
    with_weight = {**no_weight, "weight_kg": 20.0}
    med, _ = build_medicine("paracetamol", with_weight)
    assert med["dose_range"].startswith("300 mg")
    assert build_medicine("sumatriptan", with_weight)[0] is None  # adults only


# ---------------------------------------------------------------- RAG
async def test_rag_limited_to_own_specialty(client, kb):
    hits = await rag.retrieve("neurology", "itchy rash cream eczema hydrocortisone")
    assert all(h["specialty"] == "neurology" for h in hits)
    derm = await rag.retrieve("dermatology", "itchy rash cream eczema hydrocortisone")
    assert derm and all(h["specialty"] == "dermatology" for h in derm)
    assert len(derm) <= 5
    neuro = await rag.retrieve("neurology", "migraine sumatriptan thunderclap")
    assert neuro and "Headache" in neuro[0]["title"]


# ---------------------------------------------------------------- API flow
async def _questions(client, doctor):
    ids = []
    for t in BASE_QUESTIONS:
        r = await client.post("/api/questions", json={"text": t}, headers=doctor)
        ids.append(r.json()["id"])
    return ids


async def _base(client, patient, qids, answers):
    sid = (await client.post("/api/sessions", headers=patient)).json()["id"]
    for qid, a in zip(qids, answers):
        r = await client.post(f"/api/sessions/{sid}/answers", json={"question_id": qid, "answer_text": a}, headers=patient)
        assert r.status_code == 200
    return sid


async def _converse(client, patient, sid, reply="It started slowly and gets worse with light. No fever."):
    r = await client.post(f"/api/sessions/{sid}/triage-message", json={}, headers=patient)
    stages = []
    for _ in range(20):
        body = r.json()
        assert r.status_code == 200, r.text
        stages.append(body["stage"])
        if body["stage"] in ("ready", "emergency"):
            return body, stages
        path = "triage-message" if body["stage"] == "triage" else "specialist-message"
        r = await client.post(f"/api/sessions/{sid}/{path}", json={"message": reply}, headers=patient)
    raise AssertionError("conversation did not finish")


async def test_flag_off_keeps_old_behaviour(client, doctor, patient):
    assert (await client.get("/api/features")).json() == {"multi_agent_enabled": False}
    qids = await _questions(client, doctor)
    sid = await _base(client, patient, qids, ["Sara, 30", "Headache", "2 days", "6", "None", "None"])
    r = await client.post(f"/api/sessions/{sid}/triage-message", json={}, headers=patient)
    assert r.status_code == 404
    assert (await client.get("/api/specialties", headers=doctor)).status_code == 404


async def test_full_multi_agent_flow_and_medicine_review(client, doctor, patient, multi, kb):
    qids = await _questions(client, doctor)
    sid = await _base(client, patient, qids, ["Sara, 30", "Throbbing headache on one side with nausea", "2 days", "6", "None", "None"])
    final, stages = await _converse(client, patient, sid)
    assert final["stage"] == "ready"
    assert "triage" in stages and "handoff" in stages and "specialist" in stages
    assert 2 <= stages.count("triage") + 1 <= 5  # 2-4 Codi questions (+ the handoff turn)
    assert 4 <= stages.count("specialist") + 1 <= 6
    assert (await client.post(f"/api/sessions/{sid}/submit", headers=patient)).status_code == 202

    s = (await client.get(f"/api/sessions/{sid}", headers=patient)).json()
    assert s["status"] == "completed"
    rep = s["report"]
    assert rep["multi_agent"] and rep["specialty"] == "neurology"
    assert rep["visible_to_patient"] is False and rep["plan"] is None
    assert "reviewing" in rep["recommended_action"].lower()

    reports = (await client.get("/api/reports?specialty=neurology", headers=doctor)).json()
    assert len(reports) == 1
    report = (await client.get(f"/api/reports/{reports[0]['id']}", headers=doctor)).json()
    assert report["possible_conditions"][0]["name"] == "Migraine"
    assert report["sources_used"]
    for section in report["specialist_reports"]:  # each specialist only cites its own knowledge base
        assert section["sources_used"] and all(f"{section['specialty']})" in x for x in section["sources_used"])
    assert report["reviewer_notes"][0]["final"]["approved_for_doctor"] is True
    meds = report["suggested_medicines"]
    assert len(meds) >= 2 and all(m["status"] == "pending" for m in meds)
    assert {a.get("stage") for a in report["answers"]} >= {"triage", "specialist"}

    rid = report["id"]
    r = await client.post(f"/api/reports/{rid}/medicines/0/approve", headers=doctor)
    assert r.json()["suggested_medicines"][0]["status"] == "approved"
    r = await client.post(f"/api/reports/{rid}/medicines/1/reject", json={"doctor_note": "Not needed"}, headers=doctor)
    assert r.json()["suggested_medicines"][1]["status"] == "rejected"
    r = await client.post(f"/api/reports/{rid}/medicines/0/modify", json={"dose_range": "500 mg"}, headers=doctor)
    assert r.json()["suggested_medicines"][0]["status"] == "modified"
    assert (await client.post(f"/api/reports/{rid}/medicines/99/approve", headers=doctor)).status_code == 404
    assert (await client.post(f"/api/reports/{rid}/medicines/0/approve", headers=patient)).status_code == 403

    trace = (await client.get(f"/api/sessions/{sid}/agent-trace", headers=doctor)).json()
    agents = {t["agent"] for t in trace}
    assert {"Master Triage Agent (Codi)", "Safety Reviewer", "Coordinator"} <= agents
    assert "Sara" not in str(trace)  # no patient identifiers in logs

    assert (await client.post(f"/api/reports/{rid}/approve", headers=doctor)).status_code == 200
    rep = (await client.get(f"/api/sessions/{sid}", headers=patient)).json()["report"]
    assert rep["visible_to_patient"] is True
    names = [m["generic_name"] for m in rep["plan"]["medicines"]]
    assert meds[0]["generic_name"] in names and meds[1]["generic_name"] not in names
    assert rep["plan"]["disclaimer"].startswith("Preliminary")


async def test_emergency_in_triage_is_immediate(client, doctor, patient, multi, kb):
    qids = await _questions(client, doctor)
    sid = await _base(client, patient, qids, ["Ali, 58", "Tightness in my chest", "1 hour", "9", "Amlodipine", "None"])
    r = await client.post(f"/api/sessions/{sid}/triage-message", json={}, headers=patient)
    body = r.json()
    assert body["stage"] == "emergency" and "EMERGENCY" in body["message"]
    s = (await client.get(f"/api/sessions/{sid}", headers=patient)).json()
    assert s["report"]["urgency"] == "emergency"
    report = (await client.get("/api/reports", headers=doctor)).json()[0]
    assert report["urgency"] == "emergency"


async def test_lab_upload_reruns_same_specialist(client, doctor, patient, multi, kb, lab_pdf):
    qids = await _questions(client, doctor)
    sid = await _base(client, patient, qids, ["Sam, 45", "Very thirsty and urinating a lot", "2 weeks", "5", "None", "None"])
    await _converse(client, patient, sid, reply="Yes, I feel thirsty and my mother has diabetes.")
    await client.post(f"/api/sessions/{sid}/submit", headers=patient)
    s = (await client.get(f"/api/sessions/{sid}", headers=patient)).json()
    assert s["status"] == "awaiting_test" and s["report"]["specialty"] == "endocrinology"
    r = await client.post(f"/api/sessions/{sid}/upload-test", files={"file": ("lab.pdf", lab_pdf, "application/pdf")}, headers=patient)
    assert r.status_code == 202
    rid = (await client.get("/api/reports", headers=doctor)).json()[0]["id"]
    report = (await client.get(f"/api/reports/{rid}", headers=doctor)).json()
    assert report["version"] == 2 and report["specialty"] == "endocrinology"
    assert report["lab_analysis"]["key_findings"]
    assert "Lab report reviewed" in report["specialist_reports"][0]["symptoms_summary"]


async def test_reroute_and_specialties_crud(client, doctor, patient, multi, kb):
    qids = await _questions(client, doctor)
    sid = await _base(client, patient, qids, ["Omar, 25", "Itchy red rash", "3 days", "4", "None", "None"])
    await _converse(client, patient, sid, reply="Red itchy patches, no fever.")
    await client.post(f"/api/sessions/{sid}/submit", headers=patient)
    rid = (await client.get("/api/reports", headers=doctor)).json()[0]["id"]
    r = await client.post(f"/api/reports/{rid}/reroute", json={"specialty": "general", "reason": "Needs a GP first"}, headers=doctor)
    assert r.status_code == 202
    report = (await client.get(f"/api/reports/{rid}", headers=doctor)).json()
    assert report["specialty"] == "general" and report["version"] == 2
    assert report["history"][-1]["kind"] == "rerouted"

    specs = (await client.get("/api/specialties", headers=doctor)).json()
    assert len(specs) == 11 and any(s["key"] == "pediatrics" for s in specs)
    new = {"key": "nephrology", "name": "Nephrologist", "trigger_keywords": ["kidney", "creatinine"],
           "follow_up_questions": ["Any swelling?", "Urine colour?", "Any pain in the back?", "Blood pressure readings?"]}
    assert (await client.post("/api/specialties", json=new, headers=doctor)).status_code == 201
    r = await client.put("/api/specialties/nephrology", json={"enabled": False}, headers=doctor)
    assert r.json()["enabled"] is False
    assert (await client.put("/api/specialties/general", json={"enabled": False}, headers=doctor)).status_code == 400
    assert (await client.delete("/api/specialties/nephrology", headers=doctor)).status_code == 204
    assert len((await client.get("/api/specialties", headers=doctor)).json()) == 11


async def test_knowledge_upload_list_delete(client, doctor, multi, kb):
    body = b"# Kidney stones\n\nDrink 2-3 litres of water a day. Red flags: fever with flank pain."
    r = await client.post("/api/knowledge/upload", data={"specialty": "general"}, files={"file": ("stones.md", body, "text/markdown")}, headers=doctor)
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]
    assert (await client.post("/api/knowledge/upload", data={"specialty": "general"},
                              files={"file": ("x.exe", b"MZ....", "application/octet-stream")}, headers=doctor)).status_code == 415
    assert (await client.post("/api/knowledge/upload", data={"specialty": "general"},
                              files={"file": ("fake.pdf", b"not a pdf at all", "application/pdf")}, headers=doctor)).status_code == 415
    listing = (await client.get("/api/knowledge?specialty=general", headers=doctor)).json()
    assert any(d["id"] == doc_id for d in listing["documents"]) and listing["search_backend"] == "keyword"
    hits = (await client.get("/api/knowledge/search?specialty=general&q=kidney stones water", headers=doctor)).json()
    assert hits and hits[0]["title"] == "Kidney stones"
    assert (await client.post("/api/knowledge/reindex", headers=doctor)).json()["documents"] >= 12
    assert (await client.delete(f"/api/knowledge/{doc_id}", headers=doctor)).status_code == 204
