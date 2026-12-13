"use client";
import type { User } from "./types";

const TOKEN = "hst_token";
const USER = "hst_user";

export function saveAuth(token: string, user: User) {
  localStorage.setItem(TOKEN, token);
  localStorage.setItem(USER, JSON.stringify(user));
  // Cookie lets Next middleware redirect by role. The backend still verifies every request.
  const secure = location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${TOKEN}=${token}; Path=/; Max-Age=${60 * 60 * 12}; SameSite=Lax${secure}`;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN);
}

export function getStoredUser(): User | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(USER);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export function clearAuth() {
  localStorage.removeItem(TOKEN);
  localStorage.removeItem(USER);
  document.cookie = `${TOKEN}=; Path=/; Max-Age=0; SameSite=Lax`;
}
