# CHANGES — feature/multi-agent-specialists

## Current State (before this branch)

Live at https://hst-clinic.vercel.app (frontend) + https://hst-clinic-api.vercel.app (backend), MongoDB Atlas.

**Stack:** Next.js 14 App Router (TS, Tailwind, shadcn-style UI, Framer Motion, PWA) · FastAPI + Motor + Pydantic v2 · MongoDB · CrewAI (optional) with a rule-based mock fallback · JWT + bcrypt.

**Backend routes (`/api`)**
- auth: `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
- doctor questions: `GET/POST /questions`, `PUT/DELETE /questions/{id}`, `PUT /questions/reorder`
- doctor reports: `GET /reports` (status/urgency/q), `GET /reports/{id}`, `PATCH /reports/{id}` (new version), `POST /reports/{id}/approve|reject`, `GET /stats`
- patient: `GET /patient/questions`, `POST/GET /sessions`, `POST /sessions/{id}/answers`, `POST /sessions/{id}/submit`, `GET /sessions/{id}`, `POST /sessions/{id}/upload-test`
- files: `GET /files/{upload_id}` (protected; disk or MongoDB blob)
- `GET /api/health`

**Agents (backend/app/services)**
- `crew.py`: Intake Analyst → Diagnosis Assistant (initial), Lab Report Analyst (after upload). CrewAI when a key + crewai exist, else `mock_ai.py`. JSON validated with Pydantic, one retry, then mock fallback.
- `safety.py`: regex emergency net (chest pain, breathing, stroke, bleeding, unconsciousness, suicidal) forces urgency=emergency.
- `pipeline.py`: `run_initial` (report v1, session → awaiting_test|completed), `run_lab` (report v+1, session → completed).
- `report_extract.py`: magic-byte sniffing, pdfplumber text, Claude vision for images.

**Collections:** users, questions, sessions, answers (unique session_id+question_id), reports (unique session_id, `history[]` versions), test_uploads, file_blobs.

**Frontend pages:** `/`, `/login`, `/register`, `/offline`, `/patient` (Codi voice orb state machine: intro → questions → processing → upload → reprocessing → done), `/doctor` (overview + reports-per-day chart), `/doctor/reports`, `/doctor/reports/[id]` (approve / disapprove / edit, transcript, history, file preview), `/doctor/questions`, `/doctor/settings`.

**Tests:** 11 pytest tests (auth, questions, pipeline) using mongomock-motor.

## Plan

Everything new sits behind `MULTI_AGENT_ENABLED` (default `false`). With the flag off, no existing route, response or UI changes.

## Changes

All on branch `feature/multi-agent-specialists`. Nothing was removed; existing files got small, additive edits.

### Step 1: config, schemas, specialties, knowledge (7a8bb6e)
- New: `backend/specialties.yaml` (11 specialties: prompt, follow-up questions, keywords, conditions), `backend/formulary.yaml` (20 medicines with adult and per-kg doses, minimum age, pregnancy notes, interactions), `backend/knowledge/<specialty>/*.md` (sample guideline summaries), `backend/app/models/agents.py` (Pydantic schemas for triage, specialist, reviewer and the new request bodies).
- Edited: `config.py` (flag, RAG settings, all with defaults), `requirements.txt` (`pyyaml`), `.env.example`.

### Step 2: agents, RAG, API (dea556a)
- New services: `triage.py`, `specialist.py`, `reviewer.py`, `multi_agent.py` (runs specialist → review → one revision → final checks; Coordinator merge), `clinical.py` (patient profile, medicine conflicts, doses), `llm.py` (Claude or mock, one JSON retry), `rag.py`, `specialties.py`.
- New routers: `chat.py`, `specialties.py`, `knowledge.py`, `report_agents.py`; `backend/ingest.py`; `tests/test_multi_agent.py`.
- Edited: `main.py` (include routers), `db.py` (new indexes), `pipeline.py` (calls the multi-agent path only when the flag is on), `safety.py` (`answers_only`, wider chest-pain pattern), `routers/reports.py` (`specialty` filter, `per_specialty` stats, approve also approves pending medicines), `routers/patient.py` (approved plan for the patient).

### Step 3: patient UI (c43a28e)
- New: `hooks/use-features.ts`, `components/patient/stage-chip.tsx`.
- Edited: `app/patient/page.tsx` (Codi → specialist chat, handoff animation, emergency screen, 4-step processing), `components/patient/result-card.tsx` (specialty chip, approved plan), `lib/api.ts`, `lib/types.ts`.

### Step 4: doctor dashboard (6e941c6)
- New: `app/doctor/knowledge/page.tsx`, `app/doctor/specialties/page.tsx`, `components/doctor/multi-agent-panel.tsx`, `components/doctor/specialty-chart.tsx`.
- Edited: `shell.tsx` (2 nav items when on), `report-list.tsx` (badges, pinned pulsing emergencies), `reports/page.tsx` (specialty filter), `doctor/page.tsx` (chart), `reports/[id]/page.tsx` (routing, conditions, medicines, reviewer, sources, trace, re-route), `badges.tsx`, `tailwind.config.ts` (`pulse-ring`).

### Step 5: fixes, seed, docs (27ce8c2 and the final commit)
- Triage tie-break by first mention ("headache and nausea" → Neurologist), typing mode no longer opens the microphone, `conftest.py` forces the flag off so the old tests check the old behaviour.
- `seed.py`: `--reset` also clears the new collections; adds specialties, knowledge and 3 sample multi-agent reports (additive, skipped if they exist).
- README section "Multi-agent specialists", this file.

### Database (additive only)
- New optional fields on `sessions` (`conversation_stage`, `pending_question`, `routing`, `primary_specialty`, `secondary_specialties`, `multi_agent`…) and `reports` (`specialty`, `suggested_medicines`, `reviewer_notes`, `sources_used`, `specialist_reports`, `needs_manual_review`, `visible_to_patient`…). Old documents have none of them and keep working.
- New collections: `specialties`, `knowledge_docs`, `knowledge_chunks`, `agent_logs` (ids, agent, mode, timing only; no patient text).

## Decisions and defaults (spec was open here)
- **No ChromaDB.** Chunks are stored in MongoDB (`knowledge_chunks`), so the same code works locally and on Vercel + Atlas. Search order: Atlas `$vectorSearch` → cosine in the app → keyword (BM25).
- **Endpoints sit under the existing paths** (`/api/sessions/{id}/triage-message`, `/api/reports/{id}/medicines/{i}/approve`…) so auth and ownership checks are reused.
- **Approving a multi-agent report** makes it visible to the patient and approves medicines still `pending`. Rejected or modified ones keep their status.
- **Red flags are checked in the patient's answers only**, not in Codi's question text (a question like "any trouble breathing?" was setting off the alarm).
- **Wider chest-pain pattern** ("tightness in my chest", "chest feels heavy"). This also applies with the flag off; it is a safety fix. Negation is not handled ("no chest pain" still flags), the same as before: over-triage is the safer error.
- **An OpenAI key without `crewai` installed** means mock mode for the agents. Claude is called directly with the Anthropic SDK when `ANTHROPIC_API_KEY` is set.
- **Seed samples are always generated in mock mode**, so seeding needs no key and gives the same output each time.
- **Specialties live in MongoDB**, seeded from `specialties.yaml`; if the collection is empty or unreachable, the YAML is used. General Physician cannot be turned off or deleted (it is the fallback).
- **Children:** under 14 goes to Pediatrician; no child dose is given without weight ("Weight needed — doctor to calculate").

## Verification
- `pytest`: 30 passed (11 old + 19 new).
- Old end-to-end flow (`register → answers → report → lab upload → edit → approve → stats`): passed before the changes, and after them with `MULTI_AGENT_ENABLED=false` and with `true`.
- Browser walkthrough with the flag on (patient Codi → specialist → doctor approves → patient sees plan; Knowledge Base; Specialties; mobile): no console errors.
- `npm run build` and `tsc --noEmit` clean.
- Not tested: real Claude calls, real embeddings and Atlas Vector Search (no keys on this machine).

## Deploying
Vercel still runs the `main` branch with the flag off, so production is unchanged. To turn it on: merge, set `MULTI_AGENT_ENABLED=true` on the backend project, redeploy (`pyyaml` is in `requirements.txt`), then run `python seed.py` (without `--reset`) against Atlas to add specialties and knowledge.

---

# CHANGES — feature/smart-questions-urdu

Requested: ask again when an answer is missing or wrong (but never the same question over and over), make the
specialist agents choose their own questions based on the patient's illness, and add Roman Urdu.

## Added
- `backend/app/services/answer_check.py`: answer validation by question kind (age, weight, 1-10 scale, duration, yes/no, open), "don't know", gibberish. One re-ask (`MAX_REASK = 1`), then accept and mark `unclear`.
- `backend/app/services/language.py`: Roman Urdu / Urdu-script lexicon → English glosses (used for routing, condition scoring and red flags), Urdu digits, yes/no in Urdu, built-in Roman Urdu for the 8 default clinic questions, re-ask hints.
- `backend/question_bank.yaml`: per-specialty questions in English + Roman Urdu with `evidence` (how an answer moves each condition), `known_if` (skip if already said), `safety` (always asked) and `yes_flag` (a "yes" is an emergency).
- `backend/tests/test_conversation.py`: 19 tests (answer checks, Urdu red flags, re-ask once, no repeated questions, check-answer endpoint, adaptive specialist, "yes" to self-harm = emergency, full Roman Urdu flow, Roman Urdu emergency).
- `frontend/lib/i18n.ts`: patient-screen strings in English / Roman Urdu and the `useLang()` hook (saved in the browser).
- `POST /api/sessions/{id}/check-answer`.

## Changed (additive)
- `specialist.py`: adaptive planner (`plan_next`, `condition_scores`, `next_question_item`); the mock report uses the same evidence-based scores. Old `next_question()` kept.
- `triage.py`: Codi's questions have ids and Roman Urdu, skip what is already known; LLM prompts ask for the patient's language.
- `routers/chat.py`: language per session, re-ask flow, `bank_id` / `unclear` / `confirms` / `question_shown` on answers, a "why" for each specialist question in the agent trace. Old sessions (plain-string `*_asked` lists) still work.
- `safety.py`: red flags also read Urdu glosses and confirmed "yes" answers. `clinical.py`: Urdu negatives, ages, weights and child words.
- `models`: `ChatMessageIn.language`, `NextQuestion.question_en/target`, `AnswerCheckIn`, `QuestionIn/QuestionUpdate.text_ur`.
- Questions API returns `text_ur`; doctors can edit it. `specialties.yaml`: BPPV also matches "spins".
- Frontend: language picker, Roman Urdu patient screens and voice (`setLanguage` on the voice engine), re-ask chip, "unclear" badge in the doctor transcript, Roman Urdu field on Set Questions.

## Decisions
- Answer checks are deterministic (no LLM call per answer): instant, free, offline, predictable.
- Roman Urdu is the Urdu option (not Urdu script) because browser voices read it well and most patients type it that way. Urdu-script answers are understood.
- AI-written report text (diagnosis, medicine names, doses) stays in English; the screens around it are in Roman Urdu. With an API key, Claude writes questions in Roman Urdu.
- A "yes" to a red-flag question needs a clear yes ("haan", "yes", "sometimes"); other answers to those questions do not trigger the emergency.

## Verification
- `pytest`: 49 passed. Old-flow e2e passed. Browser walkthrough in Roman Urdu (re-ask on a base question and a specialist question, handoff, result) with no console errors.

## Performance pass (feature/smart-questions-urdu)

- Patient answers: check + save now happen in ONE request (`POST /sessions/{id}/answers` with `check: true`); was two round trips per answer. Old clients without `check` behave exactly as before.
- Frontend pings `/api/health` on first page load so the serverless cold start (~7 s) happens while the user is still reading the page, not at login.
- GZip responses over 1 KB.
- Parallel DB lookups (`asyncio.gather`) in save answer, doctor report view and dashboard stats.
- Index creation runs in parallel, and on Vercel in the background so it no longer delays the first request. Added a `reports.created_at` index for the newest-first list.
