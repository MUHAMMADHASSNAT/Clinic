"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { motion } from "framer-motion";
import { toast } from "sonner";
import { Bot, Eye, EyeOff, Loader2, ShieldCheck, Stethoscope, UserRound, HeartPulse, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Logo } from "@/components/shared/logo";
import { ThemeToggle } from "@/components/shared/theme-toggle";
import { api } from "@/lib/api";
import { useAuth } from "@/hooks/use-auth";
import type { Role } from "@/lib/types";
import { cn } from "@/lib/utils";

const DEMO = {
  doctor: { email: "doctor@hst.com", password: "Doctor@123" },
  patient: { email: "patient@hst.com", password: "Patient@123" },
};

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const params = useSearchParams();
  const router = useRouter();
  const { setSession } = useAuth();
  const [role, setRole] = useState<Role>(params.get("role") === "doctor" ? "doctor" : "patient");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [invite, setInvite] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (params.get("expired")) toast.info("Your session has expired. Please sign in again.");
  }, [params]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = mode === "login"
        ? await api.login(email.trim(), password)
        : await api.register({ name: name.trim(), email: email.trim(), password, role, invite_code: invite || undefined });
      setSession(res);
      toast.success(mode === "login" ? `Welcome back, ${res.user.name.split(" ")[0]}!` : "Account created. Welcome!");
      const home = res.user.role === "doctor" ? "/doctor" : "/patient";
      const next = params.get("next");
      router.replace(next && next.startsWith(home) ? next : home);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Something went wrong";
      setError(msg);
      toast.error(msg);
    } finally {
      setBusy(false);
    }
  }

  function fillDemo() {
    setEmail(DEMO[role].email);
    setPassword(DEMO[role].password);
  }

  const RoleIcon = role === "doctor" ? Stethoscope : UserRound;

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Illustration side */}
      <div className="relative hidden overflow-hidden bg-gradient-to-br from-teal-600 via-teal-600 to-sky-600 p-12 text-white lg:flex lg:flex-col">
        <div className="grid-pattern absolute inset-0 opacity-30" aria-hidden />
        <div className="absolute -bottom-24 -right-24 h-96 w-96 rounded-full bg-white/10 blur-2xl" aria-hidden />
        <Logo className="relative text-white [&_span.text-primary]:text-teal-100" />
        <div className="relative my-auto">
          <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }}
            className="relative mx-auto mb-10 grid h-44 w-44 place-items-center">
            <span className="absolute inset-0 animate-ping-slow rounded-full bg-white/20" />
            <div className="relative grid h-32 w-32 animate-float place-items-center rounded-full bg-white/15 ring-1 ring-white/30 backdrop-blur">
              {role === "doctor" ? <Stethoscope className="h-14 w-14" /> : <Bot className="h-14 w-14" />}
            </div>
          </motion.div>
          <h2 className="text-3xl font-bold leading-tight">
            {role === "doctor" ? "Review AI reports with confidence." : "Feel heard. Get care faster."}
          </h2>
          <ul className="mt-6 space-y-3 text-teal-50">
            {(role === "doctor"
              ? ["Set the questions Codi asks", "See summaries, red flags and lab results", "Approve, edit or disapprove in one click"]
              : ["Speak or type your answers", "Upload a test report if needed", "A real doctor reviews everything"]
            ).map((t) => (
              <li key={t} className="flex items-center gap-2.5"><CheckCircle2 className="h-5 w-5 text-teal-200" /> {t}</li>
            ))}
          </ul>
        </div>
        <p className="relative flex items-center gap-2 text-sm text-teal-100"><ShieldCheck className="h-4 w-4" /> Encrypted passwords · role-based access</p>
      </div>

      {/* Form side */}
      <div className="bg-app relative flex flex-col">
        <div className="flex items-center justify-between p-5 lg:justify-end">
          <Logo className="lg:hidden" />
          <ThemeToggle />
        </div>
        <div className="flex flex-1 items-center justify-center px-5 pb-12">
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }} className="w-full max-w-md">
            <div className="rounded-3xl border bg-card p-7 shadow-soft sm:p-9">
              <div className="mb-6">
                <div className="mb-4 grid h-12 w-12 place-items-center rounded-2xl bg-primary/10 text-primary"><RoleIcon className="h-6 w-6" /></div>
                <h1 className="text-2xl font-bold tracking-tight">{mode === "login" ? "Sign in" : "Create your account"}</h1>
                <p className="mt-1 text-sm text-muted-foreground">
                  {mode === "login" ? "Welcome back. Choose your role and sign in." : "It only takes a minute."}
                </p>
              </div>

              <div role="radiogroup" aria-label="I am a" className="mb-6 grid grid-cols-2 gap-2 rounded-2xl bg-secondary p-1.5">
                {(["patient", "doctor"] as Role[]).map((r) => (
                  <button key={r} type="button" role="radio" aria-checked={role === r} onClick={() => setRole(r)}
                    className={cn("relative flex items-center justify-center gap-2 rounded-xl py-2.5 text-sm font-semibold transition-colors",
                      role === r ? "text-foreground" : "text-muted-foreground hover:text-foreground")}>
                    {role === r && <motion.span layoutId="role-pill" className="absolute inset-0 rounded-xl bg-card shadow-sm" transition={{ type: "spring", bounce: 0.2, duration: 0.4 }} />}
                    <span className="relative flex items-center gap-2">
                      {r === "doctor" ? <Stethoscope className="h-4 w-4" /> : <UserRound className="h-4 w-4" />}
                      {r === "doctor" ? "Doctor" : "Patient"}
                    </span>
                  </button>
                ))}
              </div>

              <form onSubmit={onSubmit} className="space-y-4" noValidate>
                {mode === "register" && (
                  <div className="space-y-2">
                    <Label htmlFor="name">Full name</Label>
                    <Input id="name" autoComplete="name" required minLength={2} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Ali Raza" />
                  </div>
                )}
                <div className="space-y-2">
                  <Label htmlFor="email">Email</Label>
                  <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" aria-invalid={!!error} />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="password">Password</Label>
                  <div className="relative">
                    <Input id="password" type={show ? "text" : "password"} autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={mode === "register" ? 8 : 1}
                      value={password} onChange={(e) => setPassword(e.target.value)} className="pr-11" aria-invalid={!!error} />
                    <button type="button" onClick={() => setShow(!show)} className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-muted-foreground hover:text-foreground"
                      aria-label={show ? "Hide password" : "Show password"}>
                      {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                  {mode === "register" && <p className="text-xs text-muted-foreground">At least 8 characters, with letters and numbers.</p>}
                </div>
                {mode === "register" && role === "doctor" && (
                  <div className="space-y-2">
                    <Label htmlFor="invite">Clinic invite code <span className="font-normal text-muted-foreground">(if your clinic uses one)</span></Label>
                    <Input id="invite" value={invite} onChange={(e) => setInvite(e.target.value)} />
                  </div>
                )}
                {error && <p role="alert" className="rounded-xl bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>}
                <Button type="submit" size="lg" className="w-full" disabled={busy}>
                  {busy ? <Loader2 className="animate-spin" /> : <HeartPulse />}
                  {mode === "login" ? "Sign in" : "Create account"}
                </Button>
              </form>

              {mode === "login" && (
                <button type="button" onClick={fillDemo} className="mt-4 w-full rounded-xl border border-dashed border-teal-300 bg-teal-50/60 px-3 py-2.5 text-left text-xs text-teal-800 transition-colors hover:bg-teal-50 dark:border-teal-800 dark:bg-teal-950/40 dark:text-teal-200">
                  <span className="font-semibold">Demo {role} account:</span> {DEMO[role].email} / {DEMO[role].password} — <span className="underline">click to fill</span>
                </button>
              )}

              <p className="mt-6 text-center text-sm text-muted-foreground">
                {mode === "login" ? (
                  <>New here? <Link className="font-semibold text-primary hover:underline" href={`/register?role=${role}`}>Create an account</Link></>
                ) : (
                  <>Already have an account? <Link className="font-semibold text-primary hover:underline" href={`/login?role=${role}`}>Sign in</Link></>
                )}
              </p>
            </div>
          </motion.div>
        </div>
      </div>
    </div>
  );
}
