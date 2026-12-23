"use client";
import { clearAuth, getToken } from "./auth-storage";
import type {
  AgentLog, AuthResponse, ChatTurn, KnowledgeDoc, KnowledgeHit, Question, Report, ReportDetail, Role, Session, Specialty,
  Stats, Urgency, User,
} from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers, cache: "no-store" });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Please check your connection and try again.");
  }
  if (res.status === 401 && token) {
    clearAuth();
    if (typeof window !== "undefined" && !location.pathname.startsWith("/login")) {
      location.href = `/login?expired=1&next=${encodeURIComponent(location.pathname)}`;
    }
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") msg = body.detail;
    } catch { /* ignore */ }
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const json = (body: unknown) => JSON.stringify(body);

export const api = {
  // auth
  login: (email: string, password: string) => request<AuthResponse>("/auth/login", { method: "POST", body: json({ email, password }) }),
  register: (data: { name: string; email: string; password: string; role: Role; invite_code?: string }) =>
    request<AuthResponse>("/auth/register", { method: "POST", body: json(data) }),
  me: () => request<User>("/auth/me"),

  // doctor: questions
  questions: () => request<Question[]>("/questions"),
  createQuestion: (text: string, active = true) => request<Question>("/questions", { method: "POST", body: json({ text, active }) }),
  updateQuestion: (id: string, data: { text?: string; text_ur?: string; active?: boolean }) => request<Question>(`/questions/${id}`, { method: "PUT", body: json(data) }),
  deleteQuestion: (id: string) => request<void>(`/questions/${id}`, { method: "DELETE" }),
  reorderQuestions: (ids: string[]) => request<Question[]>("/questions/reorder", { method: "PUT", body: json({ ids }) }),

  // doctor: reports
  reports: (params: { status?: string; urgency?: string; q?: string; specialty?: string } = {}) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => v && sp.set(k, v));
    const qs = sp.toString();
    return request<Report[]>(`/reports${qs ? `?${qs}` : ""}`);
  },
  report: (id: string) => request<ReportDetail>(`/reports/${id}`),
  editReport: (id: string, data: { diagnosis?: string; recommended_action?: string; doctor_notes?: string; urgency?: Urgency }) =>
    request<Report>(`/reports/${id}`, { method: "PATCH", body: json(data) }),
  approve: (id: string, doctor_notes?: string) => request<Report>(`/reports/${id}/approve`, { method: "POST", body: json({ doctor_notes }) }),
  reject: (id: string, doctor_notes?: string) => request<Report>(`/reports/${id}/reject`, { method: "POST", body: json({ doctor_notes }) }),
  stats: () => request<Stats>("/stats"),

  // patient
  patientQuestions: () => request<Question[]>("/patient/questions"),
  mySessions: () => request<Session[]>("/sessions"),
  startSession: () => request<Session>("/sessions", { method: "POST" }),
  // With opts.check the server checks and saves in one round trip; accept=false means "ask again".
  saveAnswer: (sid: string, question_id: string, answer_text: string,
    opts?: { check?: boolean; attempt?: number; language?: "en" | "ur" }) =>
    request<{ ok: boolean; saved?: boolean; accept?: boolean; question?: string | null; answered?: number }>(
      `/sessions/${sid}/answers`, { method: "POST", body: json({ question_id, answer_text, ...(opts || {}) }) }),
  warmUp: () => fetch(`${API_URL}/health`, { cache: "no-store" }).catch(() => undefined),
  submit: (sid: string) => request<{ status: string }>(`/sessions/${sid}/submit`, { method: "POST" }),
  session: (sid: string) => request<Session>(`/sessions/${sid}`),
  uploadTest: (sid: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ status: string; upload_id: string }>(`/sessions/${sid}/upload-test`, { method: "POST", body: fd });
  },

  // multi-agent (only when the backend has MULTI_AGENT_ENABLED=true)
  features: () => request<{ multi_agent_enabled: boolean }>("/features"),
  triageMessage: (sid: string, message?: string, language?: "en" | "ur") =>
    request<ChatTurn>(`/sessions/${sid}/triage-message`, { method: "POST", body: json({ message: message ?? null, language: language ?? null }) }),
  specialistMessage: (sid: string, message?: string, language?: "en" | "ur") =>
    request<ChatTurn>(`/sessions/${sid}/specialist-message`, { method: "POST", body: json({ message: message ?? null, language: language ?? null }) }),
  checkAnswer: (sid: string, question_id: string, answer_text: string, attempt: number, language: "en" | "ur") =>
    request<{ ok: boolean; accept: boolean; question: string | null }>(`/sessions/${sid}/check-answer`,
      { method: "POST", body: json({ question_id, answer_text, attempt, language }) }),
  agentTrace: (sid: string) => request<AgentLog[]>(`/sessions/${sid}/agent-trace`),
  medicineAction: (rid: string, index: number, action: "approve" | "reject", doctor_note?: string) =>
    request<Report>(`/reports/${rid}/medicines/${index}/${action}`, { method: "POST", body: json({ doctor_note }) }),
  modifyMedicine: (rid: string, index: number, data: { dose_range?: string; frequency?: string; duration?: string; doctor_note?: string }) =>
    request<Report>(`/reports/${rid}/medicines/${index}/modify`, { method: "POST", body: json(data) }),
  reroute: (rid: string, specialty: string, reason?: string) =>
    request<{ status: string }>(`/reports/${rid}/reroute`, { method: "POST", body: json({ specialty, reason }) }),
  specialties: () => request<Specialty[]>("/specialties"),
  createSpecialty: (data: Partial<Specialty> & { key: string; name: string }) => request<Specialty>("/specialties", { method: "POST", body: json(data) }),
  updateSpecialty: (key: string, data: Partial<Specialty>) => request<Specialty>(`/specialties/${key}`, { method: "PUT", body: json(data) }),
  deleteSpecialty: (key: string) => request<void>(`/specialties/${key}`, { method: "DELETE" }),
  knowledge: (specialty?: string) =>
    request<{ documents: KnowledgeDoc[]; search_backend: string; embedding_model: string | null }>(`/knowledge${specialty ? `?specialty=${specialty}` : ""}`),
  uploadKnowledge: (specialty: string, file: File, title?: string) => {
    const fd = new FormData();
    fd.append("specialty", specialty);
    if (title) fd.append("title", title);
    fd.append("file", file);
    return request<KnowledgeDoc>("/knowledge/upload", { method: "POST", body: fd });
  },
  deleteKnowledge: (id: string) => request<void>(`/knowledge/${id}`, { method: "DELETE" }),
  reindexKnowledge: (specialty?: string) =>
    request<{ documents: number; chunks: number; backend: string }>(`/knowledge/reindex${specialty ? `?specialty=${specialty}` : ""}`, { method: "POST" }),
  searchKnowledge: (specialty: string, q: string) =>
    request<KnowledgeHit[]>(`/knowledge/search?specialty=${encodeURIComponent(specialty)}&q=${encodeURIComponent(q)}`),

  // protected file -> object URL
  fileUrl: async (uploadId: string) => {
    const res = await fetch(`${API_URL}/files/${uploadId}`, { headers: { Authorization: `Bearer ${getToken()}` } });
    if (!res.ok) throw new ApiError(res.status, "Could not load file");
    return URL.createObjectURL(await res.blob());
  },
};
