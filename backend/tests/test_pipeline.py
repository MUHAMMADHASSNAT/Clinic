from app.services import crew


async def _setup_questions(client, doctor, texts):
    ids = []
    for t in texts:
        r = await client.post("/api/questions", json={"text": t}, headers=doctor)
        ids.append(r.json()["id"])
    return ids


async def _answer_and_submit(client, patient, qids, answers):
    r = await client.post("/api/sessions", headers=patient)
    assert r.status_code == 201
    sid = r.json()["id"]
    for qid, a in zip(qids, answers):
        r = await client.post(f"/api/sessions/{sid}/answers", json={"question_id": qid, "answer_text": a}, headers=patient)
        assert r.status_code == 200, r.text
    r = await client.post(f"/api/sessions/{sid}/submit", headers=patient)
    assert r.status_code == 202
    return sid


QUESTIONS = ["What is your name and age?", "What is your main complaint?", "How long have you had it?", "Severity 1-10?"]


async def test_full_flow_with_test_upload(client, doctor, patient, lab_pdf):
    qids = await _setup_questions(client, doctor, QUESTIONS)
    sid = await _answer_and_submit(client, patient, qids, ["Sam, 45", "Very thirsty and urinating a lot", "2 weeks", "5"])

    r = await client.get(f"/api/sessions/{sid}", headers=patient)
    s = r.json()
    assert s["status"] == "awaiting_test"
    assert s["report"]["test_required"] is True
    assert "sugar" in s["report"]["test_name"].lower()
    assert "not a final diagnosis" in s["disclaimer"]

    # invalid upload is rejected
    r = await client.post(f"/api/sessions/{sid}/upload-test", files={"file": ("x.txt", b"hello", "text/plain")}, headers=patient)
    assert r.status_code == 415

    r = await client.post(f"/api/sessions/{sid}/upload-test", files={"file": ("lab.pdf", lab_pdf, "application/pdf")}, headers=patient)
    assert r.status_code == 202, r.text

    s = (await client.get(f"/api/sessions/{sid}", headers=patient)).json()
    assert s["status"] == "completed"
    assert s["report"]["version"] == 2
    assert any("HIGH" in f for f in s["report"]["lab_findings"])

    # doctor sees, edits, approves
    reports = (await client.get("/api/reports?status=pending", headers=doctor)).json()
    assert len(reports) == 1
    rid = reports[0]["id"]
    detail = (await client.get(f"/api/reports/{rid}", headers=doctor)).json()
    assert len(detail["answers"]) == 4 and len(detail["uploads"]) == 1
    assert "file_path" not in detail["uploads"][0]

    r = await client.patch(f"/api/reports/{rid}", json={"diagnosis": "Type 2 diabetes (confirmed)", "doctor_notes": "Start diet plan"}, headers=doctor)
    assert r.status_code == 200 and r.json()["status"] == "edited" and r.json()["version"] == 3
    r = await client.post(f"/api/reports/{rid}/approve", json={"doctor_notes": "Approved"}, headers=doctor)
    assert r.json()["status"] == "approved"

    file_id = detail["uploads"][0]["id"]
    assert (await client.get(f"/api/files/{file_id}", headers=doctor)).status_code == 200
    assert (await client.get(f"/api/files/{file_id}", headers=patient)).status_code == 200

    stats = (await client.get("/api/stats", headers=doctor)).json()
    assert stats["total"] == 1 and stats["approved"] == 1
    assert sum(d["count"] for d in stats["per_day"]) == 1


async def test_emergency_forces_urgency(client, doctor, patient):
    qids = await _setup_questions(client, doctor, QUESTIONS)
    sid = await _answer_and_submit(client, patient, qids, ["Max, 60", "Severe chest pain and shortness of breath", "1 hour", "9"])
    s = (await client.get(f"/api/sessions/{sid}", headers=patient)).json()
    assert s["status"] == "completed"
    assert s["report"]["urgency"] == "emergency"
    assert s["report"]["recommended_action"].startswith("EMERGENCY")
    assert s["report"]["test_required"] is False


async def test_session_isolation(client, doctor, patient):
    qids = await _setup_questions(client, doctor, QUESTIONS)
    sid = await _answer_and_submit(client, patient, qids, ["A", "Mild headache", "1 day", "2"])
    r = await client.post("/api/auth/register", json={"name": "Other P", "email": "other@test.com", "password": "Passw0rd!"})
    other = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get(f"/api/sessions/{sid}", headers=other)).status_code == 404


async def test_bad_llm_json_retries_then_falls_back(monkeypatch):
    calls = {"n": 0}

    def fake_crew(qa, note=""):
        calls["n"] += 1
        return "not json", "still not json"

    monkeypatch.setattr(crew, "_crew_available", lambda: True)
    monkeypatch.setattr(crew, "_crew_initial", fake_crew)
    res = await crew.run_initial_assessment([{"question_text": "Main complaint?", "answer_text": "fever for 5 days"}])
    assert calls["n"] == 2  # one retry
    assert res.mode == "mock-fallback"
    assert res["test_required"] is True


async def test_valid_llm_json_is_used(monkeypatch):
    import json

    intake = {"symptoms_summary": "Patient reports mild cough for two days.", "chief_complaint": "cough", "duration": "2 days", "severity": "3/10", "red_flags": []}
    diag = {"possible_conditions": [{"name": "Common cold", "likelihood": "high", "rationale": "Mild cough"}],
            "diagnosis": "Likely common cold", "recommended_action": "Rest and fluids", "urgency": "low",
            "test_required": False, "test_name": None, "test_reason": None, "patient_friendly_summary": "Likely a cold."}
    monkeypatch.setattr(crew, "_crew_available", lambda: True)
    monkeypatch.setattr(crew, "_crew_initial", lambda qa, note="": (f"```json\n{json.dumps(intake)}\n```", json.dumps(diag)))
    res = await crew.run_initial_assessment([{"question_text": "Main complaint?", "answer_text": "cough"}])
    assert res.mode.startswith("crewai:")
    assert res["diagnosis"] == "Likely common cold"
