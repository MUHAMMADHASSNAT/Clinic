"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { clearAuth, getStoredUser, getToken, saveAuth } from "@/lib/auth-storage";
import type { AuthResponse, User } from "@/lib/types";

interface AuthCtx {
  user: User | null;
  loading: boolean;
  setSession: (res: AuthResponse) => void;
  logout: () => void;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  useEffect(() => {
    const stored = getStoredUser();
    if (!getToken() || !stored) {
      setLoading(false);
      return;
    }
    setUser(stored);
    api.me().then(setUser).catch(() => { clearAuth(); setUser(null); }).finally(() => setLoading(false));
  }, []);

  const setSession = useCallback((res: AuthResponse) => {
    saveAuth(res.access_token, res.user);
    setUser(res.user);
  }, []);

  const logout = useCallback(() => {
    clearAuth();
    setUser(null);
    router.push("/login");
  }, [router]);

  return <Ctx.Provider value={{ user, loading, setSession, logout }}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
