# HST Clinic Workflow

An AI-assisted clinic system.

- **Patients** talk to **Codi**, a browser voice agent, which asks the questions the doctor set up.
  The answers are saved to the EMR (MongoDB) and sent to a **CrewAI** team of healthcare agents.
  The agents write a *preliminary* diagnosis and recommended action. If a test is needed, the patient
  uploads a lab report (PDF/JPG/PNG), which is analysed, and the report is updated.
- **Doctors** set the questions, review the AI reports, and **approve / disapprove / edit** them.
  Every report keeps a version history.

> ⚠️ All AI output is labelled **"Preliminary / AI-generated, not a final diagnosis"**. Emergency
> symptoms (chest pain, breathing trouble, stroke signs, severe bleeding, fainting, suicidal thoughts)
> always set urgency to `emergency`, with advice to go to the ER now. A rule-based safety net
> enforces this even if the LLM gets it wrong.

```
Patient ─► Codi (voice) ─► EMR (MongoDB) ─► CrewAI agents ─► preliminary diagnosis + action
                                                   │
                                     test required?├─ yes ─► upload test ─► Lab Report Analyst ─► report v2 ─► DB
                                                   └─ no  ───────────────────────────────────────────────► DB
Doctor ─► Set Questions · View Reports ─► Approve / Disapprove / Edit
```

## Demo logins

| Role    | Email             | Password      |
|---------|-------------------|---------------|
| Doctor  | `doctor@hst.com`  | `Doctor@123`  |
| Patient | `patient@hst.com` | `Patient@123` |

`python seed.py` also creates 8 default questions, two more patients and 3 sample reports
(approved, disapproved, and a pending emergency).

## Quick start

### Option A: Docker (everything)

```bash
cp backend/.env.example backend/.env      # add an API key here if you have one
docker compose up --build
```

Frontend: http://localhost:3000 · API docs: http://localhost:8000/docs. The backend container seeds demo data automatically.

### Option B: one command, no Docker

Requirements: Python 3.11+ (3.12 tested), Node 18+, and MongoDB (a local `mongod`, or `docker compose up -d mongo`).

```bash
npm run setup      # creates backend/.venv, installs Python + Node packages, copies .env files
npm run dev        # starts MongoDB if needed, seeds data, runs API (8000) + web (3000)
```

`npm run dev` uses a system `mongod` if one is on PATH, or a portable MongoDB unpacked into `.local/`.
If neither exists, start MongoDB yourself first.

### Option C: run each part by hand

```bash
# 1. MongoDB
docker compose up -d mongo            # or your own mongod on :27017

# 2. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate                # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements-dev.txt
pip install -r requirements-ai.txt    # optional: CrewAI (needed only for real AI mode)
cp .env.example .env
python seed.py                        # add --reset to wipe and reseed
uvicorn app.main:app --reload --port 8000

# 3. Frontend
cd frontend
npm install
cp .env.example .env.local
npm run dev                           # http://localhost:3000
```

### Tests

```bash
npm test          # or: cd backend && .venv\Scripts\python -m pytest -q
```

The tests use an in-memory MongoDB mock (`mongomock-motor`) and run the AI pipeline in mock mode. They cover
auth, question CRUD and reorder, the full submit → test upload → re-processing → edit → approve flow,
emergency detection, session isolation, upload validation, and the "bad LLM JSON → retry once → fallback" logic.

## Install as an app (PWA)

HST Clinic is an installable web app (Progressive Web App):

- **Chrome / Edge (desktop or Android):** click **Install app** in the header (or the install icon in the address bar).
- **iPhone / iPad (Safari):** tap **Install app** → follow the hint: *Share → Add to Home Screen*.

When installed it opens in its own window with the HST Clinic icon, has shortcuts ("Start a check-in", "Doctor dashboard"),
a mobile bottom tab bar for doctors, and safe-area support for notched phones.

The service worker (`frontend/public/sw.js`) runs in **production builds only** (`npm run build && npm start`):
it caches static assets for fast loads and shows an `/offline` page when there is no connection.
**API responses are never cached**, so no patient data is stored on the device.
Installing requires HTTPS on a real domain (localhost is allowed for testing).

## Environment variables

**backend/.env**

| Variable | Default | Purpose |
|---|---|---|
| `MONGODB_URI` | `mongodb://localhost:27017/hst_clinic` | Mongo connection; the DB name comes from the path |
| `JWT_SECRET` | demo value | **Change in production** (long random string) |
| `JWT_EXPIRE_MINUTES` | `720` | Access token lifetime |
| `CORS_ORIGINS` | `http://localhost:3000,...` | Allowed frontend origins |
| `ANTHROPIC_API_KEY` | – | Turns on real CrewAI agents with Claude (`anthropic/claude-opus-5-5`) and Claude vision for image lab reports |
| `OPENAI_API_KEY` | – | Alternative LLM for CrewAI (`openai/gpt-4o`), used only if no Anthropic key is set |
| `LLM_MODEL` | auto | Override the LiteLLM model string used by CrewAI |
| `AI_MOCK_MODE` | `false` | Force mock mode even when a key is set |
| `DOCTOR_INVITE_CODE` | – | If set, registering as a doctor needs this code |
| `MAX_UPLOAD_MB` | `10` | Upload size limit |

**frontend/.env.local**

| Variable | Default | Purpose |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000/api` | Backend URL |
| `NEXT_PUBLIC_EMERGENCY_NUMBER` | `1122` | Number on the patient's emergency call button |

## What is mocked / defaults chosen

- **AI (mock mode).** With no API key, or without `crewai` installed, a rule-based engine
  (`backend/app/services/mock_ai.py`) produces realistic, schema-valid output: thirst/urination → blood sugar test,
  fever ≥ 3 days → CBC, fatigue → CBC, and so on. Lab "analysis" reads glucose, HbA1c, haemoglobin, WBC and platelets from
  PDF text. If the real LLM fails, it retries once on bad JSON and then falls back to mock (`ai_mode: mock-fallback`
  is shown on the report).
- **Image lab reports** are read with Claude vision only when `ANTHROPIC_API_KEY` is set. Otherwise the image is stored
  and shown to the doctor, and the analysis says the values could not be read automatically.
- **Voice** uses the free browser Web Speech API. Speech *recognition* works in Chrome and Edge (Safari partly); Firefox
  gets the typing fallback. Chrome's recognition sends audio to Google's speech service. Swap in Vapi or OpenAI
  Realtime by implementing `VoiceEngine` in `frontend/lib/voice/` and returning it from `createVoiceEngine()`.
- **Questions are clinic-wide.** All doctors share one ordered list; `doctor_id` records who wrote each question.
- **Doctor sign-up is open** for the demo. Set `DOCTOR_INVITE_CODE` to restrict it.
- **Reports keep a `history` array** (AI v1, AI lab update v2, doctor edits v3+, approve/disapprove events).
  A doctor edit creates a new version with status `edited`. When the AI updates a report after a test upload,
  its status goes back to `pending` for review.
- **Front-end route protection** reads the role from the JWT stored in a cookie (for redirects only). The backend
  verifies the JWT signature and role on every request.
- **Python 3.12** was used for development (the brief says 3.11; both work, and the Docker image uses 3.11).

## Security notes

- Passwords are hashed with bcrypt (cost 12). JWT is HS256, and login timing is equalised for unknown emails.
- Role checks on every endpoint (`doctor` / `patient`); patients can only see their own sessions and files (404 otherwise).
- Uploads: type is checked by **magic bytes** (PDF/JPEG/PNG only), max 10 MB, stored with random names outside the web
  root, served only through the authenticated `/api/files/{id}` endpoint (doctors or the owning patient).
- Patient data is never logged. Logs contain only ids, modes and error types, and validation errors don't echo input values.

## API (prefix `/api`)

| Method | Path | Who |
|---|---|---|
| POST | `/auth/register`, `/auth/login` · GET `/auth/me` | anyone / signed in |
| GET, POST | `/questions` · PUT, DELETE `/questions/{id}` · PUT `/questions/reorder` | doctor |
| GET | `/reports?status=&urgency=&q=` · GET `/reports/{id}` | doctor |
| PATCH | `/reports/{id}` · POST `/reports/{id}/approve` · POST `/reports/{id}/reject` | doctor |
| GET | `/stats` | doctor |
| GET | `/patient/questions` | patient |
| GET, POST | `/sessions` · POST `/sessions/{id}/answers` · POST `/sessions/{id}/submit` | patient |
| GET | `/sessions/{id}` (status + report, for polling) | owner patient / doctor |
| POST | `/sessions/{id}/upload-test` | patient |
| GET | `/files/{upload_id}` | doctor / owner patient |
| GET | `/health` | anyone |

Interactive docs: http://localhost:8000/docs

## Multi-agent specialists (optional, `MULTI_AGENT_ENABLED`)

Turned off by default. With `MULTI_AGENT_ENABLED=false` the app works exactly as described above.
With `MULTI_AGENT_ENABLED=true` in `backend/.env`:

1. **Codi (triage)** asks the patient 2–4 extra questions after the doctor's questions, then routes the case:
   `{primary_specialty, secondary_specialties[], urgency, routing_reason, confidence}`.
   Confidence below 0.6 goes to General Physician. Children under 14 go to Pediatrician.
   Emergency red flags (found in the patient's answers only) show the emergency screen at once and pin the case on the dashboard.
2. **Specialist assistant** (one of 11, set in `backend/specialties.yaml`) asks 4–6 follow-up questions, searches
   only its own knowledge base and writes a strict JSON report: conditions with likelihood, medicines, tests, advice,
   red flags, `sources_used`. It checks allergies, age, pregnancy and current medicines, and it asks for weight before
   any child dose. If several specialties are involved, a **Coordinator** merges their reports.
3. **Safety reviewer** checks the report (allergy and drug conflicts, controlled substances, doses, unknown medicines).
   The specialist gets one revision; anything still unsafe is removed and the report is flagged for manual review.
4. **Doctor** approves, rejects or edits each medicine, can **re-route** to another specialty, and sees the agent trace.
   The patient sees medicines only after the doctor approves the report.
5. A **lab upload** re-runs the same specialist and makes a new report version.

Everything is labelled *"Preliminary / AI-generated, for doctor review only."* The doctor has final authority.

**Knowledge base (RAG)**: files live in `backend/knowledge/<specialty>/` (`.md`, `.txt`, `.pdf`). Doctors can upload
more on the **Knowledge Base** page. Load the bundled files with:

```bash
cd backend
python ingest.py            # add the files from backend/knowledge
python ingest.py --reset    # delete all chunks and load them again
python ingest.py --reindex  # re-embed existing documents (after changing the embedding model)
```

`seed.py` also loads them, plus 3 sample multi-agent reports. Search runs in this order and never crashes:
1. **Atlas Vector Search**: used when the database is on Atlas, an embedding key is set, and this index exists on
   `knowledge_chunks` (name from `ATLAS_VECTOR_INDEX`, default `knowledge_vector_index`):
   ```json
   { "fields": [
       { "type": "vector", "path": "embedding", "numDimensions": 1536, "similarity": "cosine" },
       { "type": "filter", "path": "specialty" } ] }
   ```
   `numDimensions` 1536 is for OpenAI `text-embedding-3-small`; use 1024 for Voyage, or 384 for the local `sentence-transformers` model.
2. **Cosine similarity in the app** over stored embeddings (local MongoDB, or Atlas without the index).
3. **Keyword search (BM25)** when no embeddings exist. This is what runs with no keys.

Top 5 results (`RAG_TOP_K`) from the report's own specialty only.

**Extra environment variables** (backend)

| Variable | Default | Purpose |
|---|---|---|
| `MULTI_AGENT_ENABLED` | `false` | Turns the whole feature on |
| `VECTOR_BACKEND` | `auto` | `auto`, `atlas`, `cosine` or `keyword` |
| `ATLAS_VECTOR_INDEX` | `knowledge_vector_index` | Atlas Vector Search index name |
| `RAG_TOP_K` | `5` | Knowledge chunks per question |
| `VOYAGE_API_KEY` | – | Voyage embeddings (`OPENAI_API_KEY` is used first if set; else local sentence-transformers if installed, else keyword) |
| `EMBEDDING_MODEL` | auto | Override the embedding model name |

**Extra API** (all return 404 while the flag is off, except `/features`)

| Method | Path | Who |
|---|---|---|
| GET | `/features` | anyone |
| POST | `/sessions/{id}/triage-message` · `/sessions/{id}/specialist-message` | owner patient |
| GET | `/sessions/{id}/agent-trace` | doctor |
| GET, POST | `/specialties` · PUT, DELETE `/specialties/{key}` | doctor (GET: signed in) |
| POST | `/knowledge/upload` · `/knowledge/reindex` · GET `/knowledge`, `/knowledge/search` · DELETE `/knowledge/{doc_id}` | doctor |
| POST | `/reports/{id}/medicines/{index}/approve` · `/reject` · `/modify` | doctor |
| POST | `/reports/{id}/reroute` | doctor |

**New pages**: `/doctor/knowledge` (Knowledge Base) and `/doctor/specialties` (turn specialties on or off, edit prompts
and questions). The dashboard adds specialty badges, a specialty filter, a per-specialty chart and pinned emergencies.

**What is mocked here**: with no `ANTHROPIC_API_KEY`, triage, specialists and the reviewer use rule-based logic from
`specialties.yaml` and `formulary.yaml` (keywords → specialty, conditions, formulary medicines with real dose rules).
With a key, they call Claude (`claude-opus-5-5`); bad JSON is retried once, then the case falls back to General
Physician and is flagged for manual review. The safety checks in `clinical.py` and `reviewer.py` always run, with or
without a key.

**Test it**: `cd backend && pytest` (30 tests; the multi-agent tests are in `tests/test_multi_agent.py`). By hand: set the
flag, run `python seed.py --reset`, sign in as the patient, say "I have a bad headache and nausea", and answer Codi.

## Smart questions and Roman Urdu

**Unclear answers are asked again, once.** Every answer (the clinic's questions, Codi's and the specialist's)
is checked by `backend/app/services/answer_check.py`. Answers like "pata nahi", "?", "asdfgh", a name with
no age, or "yes" to "where is the pain?" get one rephrased re-ask with a hint ("please tell me the age as a
number"). A second unclear answer is saved as it is and marked **unclear** in the doctor's transcript, so the
patient is never stuck. No question is asked twice, and a question is skipped when the patient already
answered it in their own words.

**Specialists choose their own questions.** `backend/question_bank.yaml` gives each specialty a set of
questions, and says how each answer changes the likelihood of that specialty's conditions. After every
answer the specialist re-scores the conditions and asks the question that best separates the most likely
ones (for a headache: one side vs both sides, throbbing vs band-like, light sensitivity, room spinning).
Red-flag screening questions are always asked; a "yes" to one of them (for example, thoughts of self-harm)
is treated as an emergency. The reason for each question is shown in the doctor's agent trace. With an
`ANTHROPIC_API_KEY`, Claude writes the questions itself from the same differential.

**Roman Urdu.** Patients choose *English* or *Roman Urdu* on the start screen (or with the header button).
All questions, Codi's voice and the patient screens switch to Roman Urdu. Patients can answer in English,
Roman Urdu or Urdu script; `backend/app/services/language.py` maps common Urdu terms ("seene mein dard",
"saans nahi aa rahi", "bukhar") to English so routing and emergency detection work the same. Answers are
stored as the patient wrote them; questions are stored in English for the doctor. Doctors can add a Roman
Urdu version to any clinic question on the **Set Questions** page (the 8 default questions have one built in).
Voice input in Roman Urdu mode listens for Urdu (`ur-PK`) in Chrome / Edge.

New endpoint: `POST /api/sessions/{id}/check-answer` (patient; checks an answer to a clinic question).

## Folder structure

```
hst-clinic-workflow/
├── docker-compose.yml
├── package.json              # npm run setup | dev | seed | test
├── scripts/                  # dev runner (mongo + api + web), helpers
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI app, CORS, error handlers, /api/health
│   │   ├── config.py         # settings from env
│   │   ├── db.py             # Motor client + indexes
│   │   ├── security.py       # bcrypt, JWT, role dependencies
│   │   ├── models/schemas.py # Pydantic v2 request + AI-output schemas
│   │   ├── routers/          # auth, questions, reports(+stats), patient(sessions), files
│   │   └── services/
│   │       ├── crew.py           # CrewAI agents (Intake, Diagnosis, Lab) + JSON validation/retry
│   │       ├── mock_ai.py        # rule-based mock engine
│   │       ├── safety.py         # emergency red-flag safety net
│   │       ├── pipeline.py       # submit → report v1 → awaiting_test/completed; upload → v2
│   │       └── report_extract.py # pdfplumber / Claude vision, magic-byte sniffing
│   ├── seed.py
│   ├── tests/
│   └── uploads/
└── frontend/
    ├── app/                  # /, /login, /register, /doctor/*, /patient
    ├── components/           # ui (shadcn), doctor, patient, shared
    ├── hooks/                # use-auth, use-voice-agent
    ├── lib/                  # api.ts, types.ts, voice/ (swappable engine)
    ├── middleware.ts         # role-based route protection
    └── styles/globals.css
```

## Deploying to Vercel

The app is deployed as **two Vercel projects** from this repo plus a free **MongoDB Atlas** cluster:

| Part | Vercel project | Root directory | Notes |
|---|---|---|---|
| Frontend | `hst-clinic` | `frontend` | env `NEXT_PUBLIC_API_URL=https://<backend>.vercel.app/api` |
| Backend | `hst-clinic-api` | `backend` | FastAPI is auto-detected (`api/index.py`); Python pinned in `.python-version` |

Backend environment variables on Vercel:

| Variable | Value |
|---|---|
| `MONGODB_URI` | Atlas `mongodb+srv://…/hst_clinic` connection string |
| `JWT_SECRET` | long random string |
| `CORS_ORIGINS` | the frontend URL, e.g. `https://hst-clinic.vercel.app` |
| `DOCTOR_INVITE_CODE` | required to register new doctor accounts in production |
| `FILE_STORAGE` | `mongo` — uploads are also stored in MongoDB (Vercel's disk is temporary) |
| `UPLOAD_DIR` | `/tmp/uploads` |
| `ANTHROPIC_API_KEY` | optional; without it the mock AI is used (CrewAI is not installed on Vercel) |

Atlas must allow connections from Vercel (Network Access → `0.0.0.0/0`, since Vercel IPs are dynamic).
Seed the cloud database once from your machine:

```bash
cd backend
MONGODB_URI="<atlas uri>" .venv/Scripts/python seed.py      # Windows venv path; use .venv/bin/python on macOS/Linux
```

Deploy commands (after `vercel login`): `cd backend && vercel deploy --prod`, then `cd frontend && vercel deploy --prod`.
