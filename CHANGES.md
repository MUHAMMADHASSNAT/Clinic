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

_(filled in per step below)_
