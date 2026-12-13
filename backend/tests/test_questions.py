async def test_questions_crud_and_reorder(client, doctor, patient):
    ids = []
    for text in ["What is your name?", "What brings you here?", "Any allergies?"]:
        r = await client.post("/api/questions", json={"text": text}, headers=doctor)
        assert r.status_code == 201
        ids.append(r.json()["id"])

    r = await client.get("/api/questions", headers=doctor)
    assert [q["text"] for q in r.json()] == ["What is your name?", "What brings you here?", "Any allergies?"]

    r = await client.put(f"/api/questions/{ids[1]}", json={"text": "What is your main complaint?", "active": False}, headers=doctor)
    assert r.status_code == 200 and r.json()["active"] is False

    r = await client.put("/api/questions/reorder", json={"ids": [ids[2], ids[0], ids[1]]}, headers=doctor)
    assert r.status_code == 200
    assert [q["id"] for q in r.json()] == [ids[2], ids[0], ids[1]]

    # patients only see active questions, in order
    r = await client.get("/api/patient/questions", headers=patient)
    assert [q["id"] for q in r.json()] == [ids[2], ids[0]]

    r = await client.delete(f"/api/questions/{ids[0]}", headers=doctor)
    assert r.status_code == 204
    r = await client.delete(f"/api/questions/{ids[0]}", headers=doctor)
    assert r.status_code == 404


async def test_question_validation(client, doctor):
    assert (await client.post("/api/questions", json={"text": "x"}, headers=doctor)).status_code == 422
    assert (await client.put("/api/questions/not-an-id", json={"active": True}, headers=doctor)).status_code == 404
