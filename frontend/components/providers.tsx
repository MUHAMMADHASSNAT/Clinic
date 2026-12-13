"use client";
import { ThemeProvider } from "next-themes";
import { Toaster } from "sonner";
import { AuthProvider } from "@/hooks/use-auth";
import { PwaRuntime } from "@/components/shared/pwa";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider attribute="class" defaultTheme="light" enableSystem disableTransitionOnChange>
      <AuthProvider>
        {children}
        <PwaRuntime />
        <Toaster richColors closeButton position="top-right" toastOptions={{ className: "rounded-xl" }} />
      </AuthProvider>
    </ThemeProvider>
  );
}
