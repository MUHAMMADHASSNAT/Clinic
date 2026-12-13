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
