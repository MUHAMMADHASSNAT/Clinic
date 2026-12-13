export type Role = "doctor" | "patient";
export type Urgency = "low" | "medium" | "high" | "emergency";
export type ReportStatus = "pending" | "approved" | "rejected" | "edited";
export type SessionStatus = "in_progress" | "processing" | "awaiting_test" | "reprocessing" | "completed";

export interface User { id: string; name: string; email: string; role: Role; created_at?: string }
export interface AuthResponse { access_token: string; token_type: string; user: User }

export interface Question { id: string; text: string; order: number; active: boolean; doctor_id?: string; created_at?: string }

export interface PossibleCondition { name: string; likelihood: "low" | "moderate" | "high"; rationale: string }
export interface HistoryEntry {
  version: number; kind: string; by: string; at: string;
  diagnosis: string; recommended_action: string; urgency: Urgency; note?: string;
}
export interface Answer { id: string; question_id: string; question_text: string; answer_text: string; order: number }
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
}
export interface ReportDetail extends Report {
  answers: Answer[]; uploads: Upload[]; session_status: SessionStatus | null;
  patient: { id: string; name: string; email: string } | null;
}

export interface Stats {
  total: number; pending: number; approved: number; rejected: number; edited: number;
  emergency: number; awaiting_test: number; per_day: { date: string; count: number }[];
}

export interface PatientReport {
  id: string; status: ReportStatus; urgency: Urgency; test_required: boolean; test_name?: string | null;
  test_reason?: string | null; patient_friendly_summary: string; recommended_action: string; symptoms_summary: string;
  version: number; disclaimer: string; red_flags?: string[]; lab_findings?: string[];
  doctor_notes?: string; reviewed_by_name?: string | null; created_at: string; updated_at: string;
}
export interface Session {
  id: string; patient_id: string; status: SessionStatus; created_at: string; updated_at?: string;
  answered?: number; disclaimer?: string; error?: string; report?: PatientReport | null;
}
