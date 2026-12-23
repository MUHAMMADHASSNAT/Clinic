"use client";
import { ThemeProvider } from "next-themes";
import { Toaster } from "sonner";
import { AuthProvider } from "@/hooks/use-auth";
import { PwaRuntime } from "@/components/shared/pwa";
import { useEffect } from "react";
import { api } from "@/lib/api";

// Wake the serverless API on first page load so login/answers do not pay the cold start.
function WarmUp() {
  useEffect(() => { void api.warmUp(); }, []);
  return null;
}

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider attribute="class" defaultTheme="light" enableSystem disableTransitionOnChange>
      <AuthProvider>
        {children}
        <PwaRuntime />
        <WarmUp />
        <Toaster richColors closeButton position="top-right" toastOptions={{ className: "rounded-xl" }} />
      </AuthProvider>
    </ThemeProvider>
  );
}
