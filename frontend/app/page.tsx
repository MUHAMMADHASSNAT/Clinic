"use client";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowRight, Bot, ClipboardCheck, Database, FlaskConical, Mic, ShieldCheck, Stethoscope, UserRound, Sparkles, Lock,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/shared/logo";
import { ThemeToggle } from "@/components/shared/theme-toggle";
import { InstallButton } from "@/components/shared/install-button";
import { stagger } from "@/components/shared/page-transition";

const steps = [
  { icon: Mic, title: "Talk to Codi", text: "Answer a few simple questions by voice or by typing. Codi asks the questions your doctor chose." },
  { icon: Database, title: "Saved to your record", text: "Your answers are stored safely in your electronic medical record (EMR)." },
  { icon: Bot, title: "AI care team", text: "Specialised AI agents summarise your symptoms and suggest a preliminary assessment." },
  { icon: FlaskConical, title: "Test if needed", text: "If a blood or sugar test is needed, upload the report and the assessment is updated." },
  { icon: Stethoscope, title: "Doctor review", text: "A real doctor reviews, edits and approves every report before it is final." },
  { icon: ShieldCheck, title: "Safety first", text: "Emergency signs like chest pain are flagged instantly with clear advice to get help." },
];

export default function Landing() {
  return (
    <div className="bg-app relative min-h-screen overflow-hidden">
      <div className="grid-pattern pointer-events-none absolute inset-0 [mask-image:radial-gradient(ellipse_at_top,black,transparent_70%)]" aria-hidden />
      <div className="pointer-events-none absolute -left-32 -top-32 h-96 w-96 rounded-full bg-teal-300/30 blur-3xl dark:bg-teal-700/20" aria-hidden />
      <div className="pointer-events-none absolute -right-32 top-40 h-96 w-96 rounded-full bg-sky-300/30 blur-3xl dark:bg-sky-800/20" aria-hidden />

      <header className="container relative z-10 flex h-20 items-center justify-between">
        <Logo />
        <nav className="flex items-center gap-1 sm:gap-2" aria-label="Main">
          <a href="#how" className="hidden rounded-lg px-3 py-2 text-sm font-medium text-muted-foreground hover:text-foreground sm:block">How it works</a>
          <InstallButton compact className="sm:hidden" />
          <InstallButton className="hidden sm:inline-flex" />
          <ThemeToggle />
          <Button asChild variant="outline" size="sm"><Link href="/login">Sign in</Link></Button>
        </nav>
      </header>

      <main className="relative z-10">
        <section className="container grid items-center gap-12 pb-20 pt-8 lg:grid-cols-2 lg:pt-16">
          <motion.div initial="hidden" animate="show" variants={stagger.container}>
            <motion.div variants={stagger.item} className="inline-flex items-center gap-2 rounded-full border border-teal-200 bg-white/70 px-3 py-1 text-xs font-semibold text-teal-700 backdrop-blur dark:border-teal-900 dark:bg-teal-950/50 dark:text-teal-300">
              <Sparkles className="h-3.5 w-3.5" /> AI-assisted, doctor-approved care
            </motion.div>
            <motion.h1 variants={stagger.item} className="mt-5 text-4xl font-extrabold leading-[1.1] tracking-tight sm:text-5xl lg:text-6xl">
              Welcome to <span className="text-gradient">HST Clinic</span>
            </motion.h1>
            <motion.p variants={stagger.item} className="mt-5 max-w-xl text-lg text-muted-foreground">
              Tell Codi, our friendly voice assistant, how you feel. Get a clear preliminary report in minutes — then a real doctor reviews it.
            </motion.p>
            <motion.div variants={stagger.item} className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Button asChild size="xl" className="group">
                <Link href="/login?role=patient"><UserRound /> I&apos;m a Patient <ArrowRight className="transition-transform group-hover:translate-x-1" /></Link>
              </Button>
              <Button asChild size="xl" variant="outline" className="group">
                <Link href="/login?role=doctor"><Stethoscope /> I&apos;m a Doctor <ArrowRight className="transition-transform group-hover:translate-x-1" /></Link>
              </Button>
            </motion.div>
            <motion.p variants={stagger.item} className="mt-6 flex items-center gap-2 text-xs text-muted-foreground">
              <Lock className="h-3.5 w-3.5" /> Your data is private and only shared with your clinic.
            </motion.p>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1], delay: 0.15 }}
            className="relative mx-auto w-full max-w-md"
          >
            <div className="glass relative rounded-[2rem] border p-8 shadow-2xl">
              <div className="flex items-center gap-3">
                <div className="grid h-10 w-10 place-items-center rounded-full bg-gradient-to-br from-teal-500 to-sky-500 text-white"><Bot className="h-5 w-5" /></div>
                <div>
                  <p className="font-semibold">Codi</p>
                  <p className="text-xs text-muted-foreground">Your clinic voice assistant</p>
                </div>
                <span className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" /> Listening
                </span>
              </div>
              <div className="relative mx-auto my-10 grid h-40 w-40 place-items-center">
                <span className="absolute inset-0 animate-ping-slow rounded-full bg-teal-400/30" />
                <span className="absolute inset-3 animate-ping-slow rounded-full bg-sky-400/30 [animation-delay:600ms]" />
                <div className="relative grid h-28 w-28 animate-float place-items-center rounded-full bg-gradient-to-br from-teal-400 via-emerald-400 to-sky-500 shadow-[0_20px_60px_-10px_rgba(13,148,136,.6)]">
                  <Mic className="h-10 w-10 text-white" />
                </div>
              </div>
              <p className="text-center text-sm text-muted-foreground">Question 2 of 8</p>
              <p className="mt-1 text-center text-lg font-semibold">What is the main problem that brings you here today?</p>
              <div className="mt-5 rounded-xl bg-secondary/70 p-3 text-sm italic text-muted-foreground">&ldquo;I&apos;ve had a fever and a headache since Monday…&rdquo;</div>
            </div>
          </motion.div>
        </section>

        <section id="how" className="container pb-24">
          <div className="mx-auto max-w-2xl text-center">
            <h2 className="text-3xl font-bold tracking-tight sm:text-4xl">How it works</h2>
            <p className="mt-3 text-muted-foreground">From your first word to a doctor-approved report.</p>
          </div>
          <motion.div
            initial="hidden" whileInView="show" viewport={{ once: true, margin: "-80px" }} variants={stagger.container}
            className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3"
          >
            {steps.map((s, i) => (
              <motion.div key={s.title} variants={stagger.item} whileHover={{ y: -6 }}
                className="group relative rounded-2xl border bg-card p-6 shadow-soft transition-shadow hover:shadow-lift">
                <span className="absolute right-5 top-5 text-4xl font-black text-slate-100 dark:text-slate-800" aria-hidden>{String(i + 1).padStart(2, "0")}</span>
                <div className="grid h-12 w-12 place-items-center rounded-xl bg-gradient-to-br from-teal-50 to-sky-50 text-primary ring-1 ring-teal-100 transition-colors group-hover:from-teal-500 group-hover:to-sky-500 group-hover:text-white dark:from-teal-950 dark:to-slate-900 dark:ring-teal-900">
                  <s.icon className="h-6 w-6" />
                </div>
                <h3 className="mt-5 text-lg font-semibold">{s.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{s.text}</p>
              </motion.div>
            ))}
          </motion.div>

          <motion.div initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }}
            className="mt-16 overflow-hidden rounded-3xl bg-gradient-to-br from-teal-600 via-teal-600 to-sky-600 p-8 text-white shadow-2xl sm:p-12">
            <div className="flex flex-col items-start justify-between gap-6 md:flex-row md:items-center">
              <div>
                <h3 className="text-2xl font-bold sm:text-3xl">Ready when you are.</h3>
                <p className="mt-2 max-w-lg text-teal-50">It takes about 3 minutes. You can speak or type — whatever feels easier.</p>
              </div>
              <Button asChild size="xl" variant="secondary" className="bg-white text-teal-700 hover:bg-teal-50">
                <Link href="/login?role=patient"><ClipboardCheck /> Start my check-in</Link>
              </Button>
            </div>
          </motion.div>
        </section>
      </main>

      <footer className="relative z-10 border-t bg-card/60 backdrop-blur">
        <div className="container flex flex-col items-center justify-between gap-4 py-8 text-sm text-muted-foreground sm:flex-row">
          <Logo />
          <p className="text-center">AI output is preliminary and always reviewed by a doctor. In an emergency, call your local emergency number.</p>
          <p>© {new Date().getFullYear()} HST Clinic</p>
        </div>
      </footer>
    </div>
  );
}
