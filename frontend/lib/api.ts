"use client";
import { clearAuth, getToken } from "./auth-storage";
import type {
  AuthResponse, Question, Report, ReportDetail, Role, Session, Stats, Urgency, User,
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
  updateQuestion: (id: string, data: { text?: string; active?: boolean }) => request<Question>(`/questions/${id}`, { method: "PUT", body: json(data) }),
  deleteQuestion: (id: string) => request<void>(`/questions/${id}`, { method: "DELETE" }),
  reorderQuestions: (ids: string[]) => request<Question[]>("/questions/reorder", { method: "PUT", body: json({ ids }) }),

  // doctor: reports
  reports: (params: { status?: string; urgency?: string; q?: string } = {}) => {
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
  saveAnswer: (sid: string, question_id: string, answer_text: string) =>
    request<{ ok: boolean; answered: number }>(`/sessions/${sid}/answers`, { method: "POST", body: json({ question_id, answer_text }) }),
  submit: (sid: string) => request<{ status: string }>(`/sessions/${sid}/submit`, { method: "POST" }),
  session: (sid: string) => request<Session>(`/sessions/${sid}`),
  uploadTest: (sid: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ status: string; upload_id: string }>(`/sessions/${sid}/upload-test`, { method: "POST", body: fd });
  },

  // protected file -> object URL
  fileUrl: async (uploadId: string) => {
    const res = await fetch(`${API_URL}/files/${uploadId}`, { headers: { Authorization: `Bearer ${getToken()}` } });
    if (!res.ok) throw new ApiError(res.status, "Could not load file");
    return URL.createObjectURL(await res.blob());
  },
};
