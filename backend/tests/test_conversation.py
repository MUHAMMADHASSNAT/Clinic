"""Re-asking unclear answers, no repeated questions, adaptive specialist questions, Roman Urdu / Urdu."""
import pytest

from app.config import get_settings
from app.services import specialist
from app.services.answer_check import check_answer
from app.services.language import glosses
from app.services.safety import detect_red_flags
from app.services.specialties import get_specialty

BASE = [
    "What is your full name and age?",
    "What is the main problem that brings you here today?",
    "How long have you had this problem?",
    "On a scale of 1 to 10, how severe is it?",
    "Are you taking any medications right now?",
    "Do you have any allergies to medicines or food?",
]


@pytest.fixture
def multi(monkeypatch):
    monkeypatch.setattr(get_settings(), "multi_agent_enabled", True)


async def _start(client, doctor, patient, answers):
    qids = [(await client.post("/api/questions", json={"text": t}, headers=doctor)).json()["id"] for t in BASE]
    sid = (await client.post("/api/sessions", headers=patient)).json()["id"]
    for qid, a in zip(qids, answers):
        assert (await client.post(f"/api/sessions/{sid}/answers", json={"question_id": qid, "answer_text": a}, headers=patient)).status_code == 200
    return sid, qids


async def _talk(client, patient, sid, reply, language=None, limit=25):
    """Answer every question with `reply` (a str or a function of the turn). Returns (turns, final)."""
    body = {"language": language} if language else {}
    r = await client.post(f"/api/sessions/{sid}/triage-message", json=body, headers=patient)
    turns = []
    for _ in range(limit):
        t = r.json()
        assert r.status_code == 200, r.text
        turns.append(t)
        if t["stage"] in ("ready", "emergency"):
            return turns, t
        path = "triage-message" if t["stage"] == "triage" else "specialist-message"
        msg = reply(t) if callable(reply) else reply
        r = await client.post(f"/api/sessions/{sid}/{path}", json={"message": msg, **body}, headers=patient)
    raise AssertionError("conversation did not finish")


# ---------------------------------------------------------------- answer checks (unit)
@pytest.mark.parametrize("question, answer, ok", [
    ("What is your full name and age?", "Ali Khan", False),          # age missing
    ("What is your full name and age?", "Ali, 30 saal", True),
    ("How long have you had this problem?", "headache", False),      # not a duration
    ("How long have you had this problem?", "3 din se", True),
    ("On a scale of 1 to 10, how severe is it?", "bohat zyada", True),
    ("Where exactly is the pain?", "yes", False),                     # open question answered yes/no
    ("What is the main problem?", "pata nahi", False),               # unsure
    ("What is the main problem?", "asdfgh", False),                  # gibberish
    ("Do you have any allergies to medicines or food?", "penicillin", True),
    ("What is the main problem?", "سر میں درد", True),               # Urdu script
    ("Do you smoke?", "skip", True),
])
def test_check_answer(question, answer, ok):
    assert check_answer(question, answer)[0] is ok


def test_roman_urdu_and_urdu_red_flags():
    assert "chest pain" in detect_red_flags("mere seene mein bohat dard ho raha hai")
    assert "breathing trouble" in detect_red_flags("saans nahi aa rahi")
    assert "suicidal thoughts" in detect_red_flags("main khudkushi ke baare mein sochta hoon")
    assert "headache" in glosses("سر میں درد")
    assert detect_red_flags("sar mein dard hai") == []


# ---------------------------------------------------------------- re-ask once, never loop
async def test_unclear_answer_is_reasked_once_then_accepted(client, doctor, patient, multi):
    sid, _ = await _start(client, doctor, patient, ["Sara, 30", "Throbbing headache on one side", "2 days", "6", "None", "None"])
    t1 = (await client.post(f"/api/sessions/{sid}/triage-message", json={}, headers=patient)).json()
    assert t1["stage"] == "triage" and t1["number"] == 1
    t2 = (await client.post(f"/api/sessions/{sid}/triage-message", json={"message": "pata nahi"}, headers=patient)).json()
    assert t2["reask"] is True and t2["number"] == 1 and t2["question"].startswith("Sorry")
    t3 = (await client.post(f"/api/sessions/{sid}/triage-message", json={"message": "pata nahi"}, headers=patient)).json()
    assert t3["reask"] is False and t3["number"] == 2  # second unclear answer accepted, moves on
    from app.db import get_db
    from app.utils import oid
    a = await get_db().answers.find_one({"session_id": oid(sid), "stage": "triage"})
    assert a["unclear"] is True and a["answer_text"] == "pata nahi"


async def test_no_question_is_asked_twice(client, doctor, patient, multi):
    sid, _ = await _start(client, doctor, patient, ["Sara, 30", "Throbbing headache on one side with nausea", "2 days", "6", "None", "None"])
    turns, final = await _talk(client, patient, sid, "It is getting worse, especially with light and noise.")
    assert final["stage"] == "ready"
    asked = [t["question_en"] for t in turns if t.get("question_en") and not t.get("reask")]
    assert len(asked) == len(set(asked))
    # what the patient already said is not asked again
    assert not any("one side" in q.lower() and "where" in q.lower() for q in asked)


async def test_base_question_check_endpoint(client, doctor, patient):
    sid, qids = await _start(client, doctor, patient, [])
    r = (await client.post(f"/api/sessions/{sid}/check-answer", json={"question_id": qids[0], "answer_text": "Ali"}, headers=patient)).json()
    assert r["accept"] is False and "number" in r["question"]
    r = (await client.post(f"/api/sessions/{sid}/check-answer", json={"question_id": qids[0], "answer_text": "Ali", "attempt": 1}, headers=patient)).json()
    assert r["accept"] is True
    r = (await client.post(f"/api/sessions/{sid}/check-answer",
                           json={"question_id": qids[0], "answer_text": "Ali", "language": "ur"}, headers=patient)).json()
    assert r["question"].startswith("Maaf kijiye") and "umar" in r["question"]


# ---------------------------------------------------------------- adaptive specialist
async def test_specialist_questions_follow_the_patient(client):
    spec = await get_specialty("neurology")
    base = [{"question_text": BASE[0], "answer_text": "Sara, 30"},
            {"question_text": BASE[1], "answer_text": "headache"}]
    first, why = specialist.plan_next(spec, base, {"age": 30}, [])
    assert first["id"] in ("neu_side", "neu_character") and "Migraine" in why and "Tension" in why

    # a patient who says the room spins is steered to vertigo; one with one-sided throbbing pain to migraine
    spin = base + [{"question_text": "q", "answer_text": "yes, the room spins when I turn in bed", "bank_id": "neu_spin", "specialty": "neurology"}]
    throb = base + [{"question_text": "q", "answer_text": "one side, throbbing", "bank_id": "neu_side", "specialty": "neurology"},
                    {"question_text": "q", "answer_text": "haan, roshni se barhta hai", "bank_id": "neu_light", "specialty": "neurology"}]
    assert specialist.ranked_conditions(spec, spin)[0][1]["name"].startswith("Benign positional")
    assert specialist.ranked_conditions(spec, throb)[0][1]["name"] == "Migraine"
    # it does not ask about light again once answered
    nxt, _ = specialist.plan_next(spec, throb, {"age": 30}, [{"id": "neu_side", "en": ""}, {"id": "neu_light", "en": ""}])
    assert nxt["id"] not in ("neu_side", "neu_light")


async def test_safety_question_yes_is_emergency(client, doctor, patient, multi):
    sid, _ = await _start(client, doctor, patient, ["Hina, 28", "Main bohat udaas rehti hoon, kisi cheez mein dil nahi lagta", "3 hafte", "7", "Nahi", "Nahi"])
    turns, final = await _talk(client, patient, sid, "haan", language="ur")
    assert final["stage"] == "emergency"
    assert "suicidal thoughts" in final.get("red_flags", [])


# ---------------------------------------------------------------- Roman Urdu conversation
async def test_roman_urdu_conversation_routes_and_asks_in_urdu(client, doctor, patient, multi):
    sid, _ = await _start(client, doctor, patient,
                          ["Ali, 34 saal", "Sar mein ek taraf bohat dard hai aur ji matlata hai", "2 din se", "7", "Nahi", "Nahi"])
    turns, final = await _talk(client, patient, sid, "Aahista shuru hua, roshni se barhta hai", language="ur")
    assert final["stage"] == "ready"
    handoff = next(t for t in turns if t["stage"] == "handoff")
    assert handoff["specialty"]["key"] == "neurology"
    asked = [t for t in turns if t.get("question")]
    assert asked and all(t["question"] != t["question_en"] for t in asked)  # shown in Roman Urdu, stored in English
    assert (await client.post(f"/api/sessions/{sid}/submit", headers=patient)).status_code == 202
    rep = (await client.get(f"/api/sessions/{sid}", headers=patient)).json()["report"]
    assert rep["specialty"] == "neurology"


async def test_roman_urdu_emergency(client, doctor, patient, multi):
    sid, _ = await _start(client, doctor, patient, ["Akram, 60", "Seene mein dard ho raha hai aur paseena aa raha hai", "1 ghanta", "9", "Nahi", "Nahi"])
    r = (await client.post(f"/api/sessions/{sid}/triage-message", json={"language": "ur"}, headers=patient)).json()
    assert r["stage"] == "emergency" and "chest pain" in r["red_flags"]


async def test_save_answer_with_check_is_one_request(client, doctor, patient):
    sid, qids = await _start(client, doctor, patient, [])
    url = f"/api/sessions/{sid}/answers"
    r = (await client.post(url, json={"question_id": qids[0], "answer_text": "Ali", "check": True}, headers=patient)).json()
    assert r["saved"] is False and r["accept"] is False and "number" in r["question"]
    r = (await client.post(url, json={"question_id": qids[0], "answer_text": "Ali", "check": True, "attempt": 1}, headers=patient)).json()
    assert r["saved"] is True and r["answered"] == 1           # accepted after one re-ask
    r = (await client.post(url, json={"question_id": qids[1], "answer_text": "Headache", "check": True}, headers=patient)).json()
    assert r["saved"] is True and r["answered"] == 2
    r = (await client.post(url, json={"question_id": qids[2], "answer_text": "headache"}, headers=patient)).json()
    assert r["saved"] is True                                   # old clients (no check) save as before
