"""Seed demo data.

    python seed.py            # create demo users/questions/reports if missing
    python seed.py --reset    # wipe the database first
"""
import asyncio
import sys
from datetime import timedelta

from app.db import ensure_indexes, get_db
from app.models.schemas import DISCLAIMER
from app.security import hash_password
from app.utils import now

DOCTOR = {"name": "Dr. Sara Khan", "email": "doctor@hst.com", "password": "Doctor@123", "role": "doctor"}
PATIENTS = [
    {"name": "Ali Raza", "email": "patient@hst.com", "password": "Patient@123", "role": "patient"},
    {"name": "Ayesha Malik", "email": "ayesha@example.com", "password": "Patient@123", "role": "patient"},
    {"name": "Bilal Ahmed", "email": "bilal@example.com", "password": "Patient@123", "role": "patient"},
]
QUESTIONS = [
    "What is your full name and age?",
    "What is the main problem that brings you here today?",
    "How long have you had this problem?",
    "On a scale of 1 to 10, how severe is it?",
    "Do you have a fever? If yes, how high and for how long?",
    "Do you have any existing medical conditions, like diabetes or high blood pressure?",
    "Are you taking any medications right now?",
    "Do you have any allergies to medicines or food?",
]

SAMPLES = [
    {
        "patient": 1, "days_ago": 5, "status": "approved", "urgency": "medium", "test_required": True,
        "answers": ["Ayesha Malik, 42", "I feel very thirsty and pass urine a lot", "About 3 weeks", "5", "No fever",
                    "My mother has diabetes", "None", "No allergies"],
        "summary": "Chief complaint: excessive thirst and frequent urination for ~3 weeks. Severity 5/10. No fever. Family history of diabetes.",
        "diagnosis": "Blood sugar is in the diabetes range (fasting glucose 142 mg/dL, HbA1c 7.1%). Consistent with type 2 diabetes mellitus.",
        "action": "Start lifestyle changes and book a follow-up visit to begin treatment. Recheck HbA1c in 3 months.",
        "test_name": "Blood sugar test (Fasting Blood Sugar + HbA1c)",
        "friendly": "Your test shows high blood sugar. Your doctor will guide you on diet, exercise and medicine.",
        "notes": "Agree. Start metformin 500mg after visit; diet counselling.", "version": 2,
        "lab": {"analysis": "Fasting glucose 142 mg/dL - HIGH. HbA1c 7.1% - HIGH (diabetes range).",
                "key_findings": ["Fasting glucose 142 mg/dL - HIGH", "HbA1c 7.1% - HIGH (diabetes range)"]},
    },
    {
        "patient": 2, "days_ago": 2, "status": "rejected", "urgency": "low", "test_required": False,
        "answers": ["Bilal Ahmed, 29", "Mild headache", "Since yesterday", "3", "No",
                    "None", "Paracetamol once", "Penicillin"],
        "summary": "Chief complaint: mild headache since yesterday. Severity 3/10. No fever. Allergic to penicillin.",
        "diagnosis": "Likely tension-type headache. No warning signs reported.",
        "action": "Rest, hydration and paracetamol if needed. Return if headache worsens.",
        "test_name": None,
        "friendly": "Your headache looks mild. Rest and drink water.",
        "notes": "Need in-person exam - patient reports recent head injury by phone.", "version": 1, "lab": None,
    },
    {
        "patient": 0, "days_ago": 0, "status": "pending", "urgency": "emergency", "test_required": False,
        "answers": ["Ali Raza, 58", "Chest pain spreading to my left arm", "Started 1 hour ago", "8", "No",
                    "High blood pressure", "Amlodipine", "None"],
        "summary": "Chief complaint: chest pain radiating to left arm for 1 hour. Severity 8/10. History of hypertension.",
        "diagnosis": "Symptoms include emergency warning signs (chest pain). Urgent assessment needed to rule out a heart attack.",
        "action": "EMERGENCY: Go to the nearest Emergency Room or call your local emergency number now. Do not wait for this report to be reviewed.",
        "test_name": None,
        "friendly": "Your symptoms may be serious. Please go to the emergency room now.",
        "notes": "", "version": 1, "lab": None, "red_flags": ["chest pain"],
    },
]


async def main(reset: bool) -> None:
    db = get_db()
    if reset:
        for c in ("users", "questions", "sessions", "answers", "reports", "test_uploads", "file_blobs"):
            await db[c].drop()
        print("Database wiped.")
    await ensure_indexes(db)

    ids = {}
    for u in [DOCTOR, *PATIENTS]:
        existing = await db.users.find_one({"email": u["email"]})
        if existing:
            ids[u["email"]] = existing["_id"]
            continue
        res = await db.users.insert_one({
            "name": u["name"], "email": u["email"], "password_hash": hash_password(u["password"]),
            "role": u["role"], "created_at": now(),
        })
        ids[u["email"]] = res.inserted_id
    doctor_id = ids[DOCTOR["email"]]
    print("Users ready.")

    if await db.questions.count_documents({}) == 0:
        await db.questions.insert_many([
            {"doctor_id": doctor_id, "text": t, "order": i, "active": True, "created_at": now()}
            for i, t in enumerate(QUESTIONS)
        ])
        print(f"Inserted {len(QUESTIONS)} questions.")
    questions = await db.questions.find().sort("order", 1).to_list(100)

    if await db.reports.count_documents({}) == 0:
        for s in SAMPLES:
            p = PATIENTS[s["patient"]]
            pid = ids[p["email"]]
            created = now() - timedelta(days=s["days_ago"], hours=2)
            sess = await db.sessions.insert_one({"patient_id": pid, "status": "completed", "created_at": created, "updated_at": created})
            await db.answers.insert_many([
                {"session_id": sess.inserted_id, "question_id": q["_id"], "question_text": q["text"],
                 "answer_text": a, "order": q["order"], "answered_at": created}
                for q, a in zip(questions, s["answers"])
            ])
            history = [{"version": 1, "kind": "ai_initial", "by": "AI", "at": created, "diagnosis": s["diagnosis"],
                        "recommended_action": s["action"], "urgency": s["urgency"], "note": "Generated by mock (seed)"}]
            if s["version"] == 2:
                history.append({**history[0], "version": 2, "kind": "ai_lab_update", "at": created + timedelta(hours=20),
                                "note": "Updated after test report (seed)"})
            if s["status"] != "pending":
                history.append({**history[-1], "kind": s["status"], "by": DOCTOR["name"], "at": created + timedelta(days=1), "note": s["notes"]})
            await db.reports.insert_one({
                "session_id": sess.inserted_id, "patient_id": pid, "patient_name": p["name"],
                "symptoms_summary": s["summary"], "chief_complaint": s["answers"][1],
                "possible_conditions": [{"name": s["diagnosis"].split(".")[0], "likelihood": "moderate", "rationale": "Based on reported symptoms."}],
                "red_flags": s.get("red_flags", []),
                "diagnosis": s["diagnosis"], "recommended_action": s["action"], "patient_friendly_summary": s["friendly"],
                "test_required": s["test_required"], "test_name": s["test_name"],
                "test_reason": "To confirm the diagnosis." if s["test_required"] else None,
                "urgency": s["urgency"], "status": s["status"], "doctor_notes": s["notes"],
                "lab_analysis": s["lab"], "version": s["version"], "history": history,
                "reviewed_by_name": DOCTOR["name"] if s["status"] != "pending" else None,
                "ai_mode": "mock (seed)", "disclaimer": DISCLAIMER,
                "created_at": created, "updated_at": created + timedelta(days=1),
            })
        print(f"Inserted {len(SAMPLES)} sample reports.")
    print("Seed complete.\n  Doctor : doctor@hst.com / Doctor@123\n  Patient: patient@hst.com / Patient@123")


if __name__ == "__main__":
    asyncio.run(main("--reset" in sys.argv))
