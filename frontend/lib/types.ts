export type Role = "doctor" | "patient";
export type Urgency = "low" | "medium" | "high" | "emergency";
export type ReportStatus = "pending" | "approved" | "rejected" | "edited";
export type SessionStatus = "in_progress" | "processing" | "awaiting_test" | "reprocessing" | "completed";

export interface User { id: string; name: string; email: string; role: Role; created_at?: string }
export interface AuthResponse { access_token: string; token_type: string; user: User }

export interface Question { id: string; text: string; text_ur?: string | null; order: number; active: boolean; doctor_id?: string; created_at?: string }

/** Old reports use a word ("moderate"); multi-agent reports use a number 0-1. */
export interface PossibleCondition {
  name: string; likelihood: "low" | "moderate" | "high" | number; rationale?: string; reasoning?: string;
  specialty?: string; specialty_name?: string;
}
export interface HistoryEntry {
  version: number; kind: string; by: string; at: string;
  diagnosis: string; recommended_action: string; urgency: Urgency; note?: string;
}
export interface Answer { id: string; question_id: string; question_text: string; answer_text: string; order: number; stage?: "triage" | "specialist"; specialty?: string | null; unclear?: boolean; question_shown?: string | null }
export interface Upload { id: string; file_name: string; mime_type: string; size: number; extracted_text?: string; analysis?: unknown; uploaded_at: string }

export interface Report {
  id: string; session_id: string; patient_id: string; patient_name: string;
  symptoms_summary: string; chief_complaint?: string; possible_conditions?: PossibleCondition[]; red_flags?: string[];
  diagnosis: string; recommended_action: string; patient_friendly_summary?: string;
  test_required: boolean; test_name?: string | null; test_reason?: string | null;
  urgency: Urgency; status: ReportStatus; doctor_notes?: string; version: number;
  lab_analysis?: { analysis: string; key_findings: string[]; upload_id: string; mode?: string } | null;
  history?: HistoryEntry[]; ai_mode?: string; disclaimer?: string;
  reviewed_by_name?: string | null; reviewed_at?: string;
  created_at: string; updated_at: string;
  // multi-agent (optional; absent on old reports)
  multi_agent?: boolean; specialty?: string; specialty_name?: string; secondary_specialties?: string[];
  routing?: Routing; suggested_medicines?: Medicine[]; non_drug_advice?: string[]; tests_recommended?: string[];
  red_flags_found?: string[]; reviewer_notes?: ReviewerNote[]; sources_used?: string[]; conflicts?: string[];
  specialist_reports?: SpecialistSection[]; follow_up_timeline?: string; confidence?: number;
  needs_manual_review?: boolean; visible_to_patient?: boolean;
}

export type MedicineStatus = "pending" | "approved" | "rejected" | "modified";
export interface Medicine {
  generic_name: string; brand_examples: string[]; dose_range: string; frequency: string; duration: string; purpose: string;
  contraindications_checked: string[]; warnings: string[]; specialty?: string; status: MedicineStatus;
  doctor_note?: string; reviewed_by?: string;
}
export interface Routing {
  primary_specialty: string; secondary_specialties: string[]; urgency: Urgency; routing_reason: string; confidence: number; mode?: string;
}
export interface Review { approved_for_doctor: boolean; issues: string[]; corrections: string[] }
export interface ReviewerNote { specialty: string; first_pass: Review; revised: boolean; corrections_applied: string[]; final: Review }
export interface SpecialistSection {
  specialty: string; symptoms_summary: string; possible_conditions: PossibleCondition[]; suggested_medicines: Medicine[];
  non_drug_advice: string[]; tests_recommended: string[]; red_flags_found: string[]; follow_up_timeline: string;
  confidence: number; sources_used: string[]; conflicts: string[]; mode?: string;
}
export interface AgentLog { id: string; agent: string; action: string; detail: Record<string, unknown>; mode: string; duration_ms: number | null; at: string }
export interface Specialty {
  key: string; name: string; description?: string; enabled: boolean; trigger_keywords: string[]; system_prompt?: string;
  follow_up_guidelines?: string; follow_up_questions: string[]; knowledge_folder?: string; default_tests?: string[];
  crisis_safety?: boolean; age_rule?: { max_age: number } | null; knowledge_docs?: number;
}
export interface KnowledgeDoc {
  id: string; specialty: string; title: string; filename: string; source: string; chars: number; chunk_count: number;
  embedding_model: string | null; created_at: string; indexed_at: string;
}
export interface KnowledgeHit { doc_id: string; specialty: string; title: string; chunk: number; text: string; score: number; method: string }
export interface ChatTurn {
  stage: "triage" | "handoff" | "specialist" | "ready" | "emergency";
  question?: string | null; question_en?: string | null; number?: number | null; max?: number; message?: string; red_flags?: string[];
  /** true when Codi is asking the same question again because the answer was unclear */
  reask?: boolean; language?: "en" | "ur";
  routing?: { primary_specialty: string; primary_name: string; secondary_specialties: string[]; urgency: Urgency };
  specialty?: { key: string; name: string };
}
export interface ReportDetail extends Report {
  answers: Answer[]; uploads: Upload[]; session_status: SessionStatus | null;
  patient: { id: string; name: string; email: string } | null;
}

export interface Stats {
  total: number; pending: number; approved: number; rejected: number; edited: number;
  emergency: number; awaiting_test: number; per_day: { date: string; count: number }[];
  per_specialty?: { specialty: string; count: number }[];
}

export interface PatientReport {
  id: string; status: ReportStatus; urgency: Urgency; test_required: boolean; test_name?: string | null;
  test_reason?: string | null; patient_friendly_summary: string; recommended_action: string; symptoms_summary: string;
  version: number; disclaimer: string; red_flags?: string[]; lab_findings?: string[];
  doctor_notes?: string; reviewed_by_name?: string | null; created_at: string; updated_at: string;
  multi_agent?: boolean; specialty?: string; specialty_name?: string; visible_to_patient?: boolean;
  plan?: {
    medicines: Pick<Medicine, "generic_name" | "brand_examples" | "dose_range" | "frequency" | "duration" | "purpose" | "warnings" | "doctor_note">[];
    advice: string[]; tests: string[]; follow_up: string; disclaimer: string;
  } | null;
}
export interface Session {
  id: string; patient_id: string; status: SessionStatus; created_at: string; updated_at?: string;
  answered?: number; disclaimer?: string; error?: string; report?: PatientReport | null;
}
