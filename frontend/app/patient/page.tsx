"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { toast } from "sonner";
import {
  ArrowLeft, ArrowRight, Keyboard, LogOut, Mic, MicOff, Plus, RotateCcw, Send, Sparkles, Volume2, VolumeX,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { Logo } from "@/components/shared/logo";
import { ThemeToggle } from "@/components/shared/theme-toggle";
import { Disclaimer } from "@/components/shared/disclaimer";
import { InstallButton } from "@/components/shared/install-button";
import { VoiceOrb } from "@/components/patient/voice-orb";
import { ProcessingSteps } from "@/components/patient/processing-steps";
import { UploadCard } from "@/components/patient/upload-card";
import { ResultCard } from "@/components/patient/result-card";
import { useAuth } from "@/hooks/use-auth";
import { useVoiceAgent } from "@/hooks/use-voice-agent";
import { api } from "@/lib/api";
import type { Question, Session } from "@/lib/types";
import { cn } from "@/lib/utils";

type Stage = "loading" | "intro" | "questions" | "processing" | "upload" | "reprocessing" | "done";

const fade = {
  initial: { opacity: 0, y: 16 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.4, ease: [0.16, 1, 0.3, 1] } },
  exit: { opacity: 0, y: -12, transition: { duration: 0.2 } },
};

export default function PatientPage() {
  const { user, logout } = useAuth();
  const voice = useVoiceAgent();
  const [stage, setStage] = useState<Stage>("loading");
  const [questions, setQuestions] = useState<Question[]>([]);
  const [session, setSession] = useState<Session | null>(null);
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [draft, setDraft] = useState("");
  const [typing, setTyping] = useState(false);
  const [saving, setSaving] = useState(false);
  const autoListen = useRef(false);
  const textRef = useRef<HTMLTextAreaElement>(null);

  const firstName = user?.name?.split(" ")[0] ?? "there";
  const q = questions[index];

  // ---------- resume where the patient left off ----------
  const routeSession = useCallback((s: Session) => {
    setSession(s);
    if (s.status === "processing") setStage("processing");
    else if (s.status === "awaiting_test") setStage("upload");
    else if (s.status === "reprocessing") setStage("reprocessing");
    else if (s.status === "completed") setStage("done");
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const [qs, sessions] = await Promise.all([api.patientQuestions(), api.mySessions()]);
        setQuestions(qs);
        const latest = sessions[0];
        if (latest && latest.status !== "in_progress") {
          routeSession(await api.session(latest.id));
        } else {
          setStage("intro");
        }
      } catch (e) {
        toast.error(e instanceof Error ? e.message : "Could not load");
        setStage("intro");
      }
    })();
  }, [routeSession]);

  // ---------- poll while the AI works ----------
  useEffect(() => {
    if (!session || !["processing", "reprocessing"].includes(stage)) return;
    const t = setInterval(async () => {
      try {
        const s = await api.session(session.id);
        if (s.error) toast.error(s.error);
        if (s.status !== session.status || s.status === "completed") {
          if (s.status === "awaiting_test") toast.info("One more step: a test is needed");
          if (s.status === "completed") toast.success("Your report is ready");
          if (s.status === "in_progress") { setStage("questions"); setSession(s); return; }
          routeSession(s);
        }
      } catch { /* keep polling */ }
    }, 2000);
    return () => clearInterval(t);
  }, [session, stage, routeSession]);

  // ---------- voice: transcript -> draft ----------
  useEffect(() => { if (voice.state === "listening" || voice.transcript) setDraft(voice.transcript); }, [voice.transcript, voice.state]);
  useEffect(() => { if (voice.error) toast.error(voice.error); }, [voice.error]);

  const ask = useCallback(async (question: Question, i: number, total: number) => {
    const prefix = i === 0 ? `Hi ${firstName}, I'm Codi. ` : "";
    await voice.speak(`${prefix}Question ${i + 1} of ${total}. ${question.text}`);
    if (autoListen.current && voice.support.listen) voice.listen();
  }, [firstName, voice]);

  // speak each question when it appears
  useEffect(() => {
    if (stage !== "questions" || !q) return;
    setDraft(answers[q.id] ?? "");
    voice.setTranscript("");
    voice.setError(null);
    ask(q, index, questions.length);
    return () => voice.stopAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stage, index, q?.id]);

  useEffect(() => { if (typing) textRef.current?.focus(); }, [typing, index]);

  async function start() {
    if (questions.length === 0) return toast.error("The clinic hasn't set up any questions yet. Please try again later.");
    try {
      const s = await api.startSession();
      setSession(s);
      setAnswers({});
      setIndex(0);
      autoListen.current = voice.support.listen && !typing;
      setStage("questions");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not start");
    }
  }

  async function next() {
    if (!session || !q) return;
    const text = draft.trim();
    if (!text) return toast.warning("Please answer the question, or type 'skip' if you prefer not to answer.");
    voice.stopAll();
    setSaving(true);
    try {
      await api.saveAnswer(session.id, q.id, text);
      setAnswers((a) => ({ ...a, [q.id]: text }));
      if (index < questions.length - 1) {
        setIndex(index + 1);
      } else {
        await api.submit(session.id);
        setStage("processing");
        voice.speak("Thank you. I'm preparing your report now.");
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save your answer");
    } finally {
      setSaving(false);
    }
  }

  function toggleMic() {
    if (voice.state === "listening") { voice.stopListening(); autoListen.current = false; return; }
    autoListen.current = true;
    setTyping(false);
    voice.listen();
  }

  async function upload(file: File) {
    if (!session) return;
    try {
      await api.uploadTest(session.id, file);
      toast.success("Report uploaded", { description: "We're analysing it now." });
      setSession({ ...session, status: "reprocessing" });
      setStage("reprocessing");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Upload failed");
      throw e;
    }
  }

  const orbState = stage === "processing" || stage === "reprocessing" ? "thinking" : voice.state;

  return (
    <div className="bg-app relative min-h-screen overflow-hidden">
      <div className="pointer-events-none absolute -left-40 top-20 h-[28rem] w-[28rem] rounded-full bg-teal-300/25 blur-3xl dark:bg-teal-800/20" aria-hidden />
      <div className="pointer-events-none absolute -right-40 bottom-0 h-[28rem] w-[28rem] rounded-full bg-sky-300/25 blur-3xl dark:bg-sky-900/20" aria-hidden />

      <header className="container relative z-10 flex h-16 items-center justify-between pt-[env(safe-area-inset-top)]">
        <Logo href="/patient" />
        <div className="flex items-center gap-1">
          <InstallButton compact />
          <Button variant="ghost" size="icon" onClick={voice.toggleMute} aria-label={voice.muted ? "Turn Codi's voice on" : "Mute Codi's voice"}>
            {voice.muted ? <VolumeX /> : <Volume2 />}
          </Button>
          <ThemeToggle />
          <Button variant="ghost" size="sm" onClick={logout}><LogOut /> <span className="hidden sm:inline">Sign out</span></Button>
        </div>
      </header>

      <main className="container relative z-10 flex min-h-[calc(100vh-4rem)] flex-col items-center px-4 pb-10 pt-4">
        <AnimatePresence mode="wait">
          {stage === "loading" && (
            <motion.div key="loading" {...fade} className="mt-16 flex flex-col items-center gap-6">
              <Skeleton className="h-48 w-48 rounded-full" /><Skeleton className="h-6 w-64" /><Skeleton className="h-12 w-48" />
            </motion.div>
          )}

          {stage === "intro" && (
            <motion.section key="intro" {...fade} className="mt-6 flex w-full max-w-xl flex-col items-center text-center">
              <VoiceOrb state={voice.state} size={220} />
              <h1 className="mt-6 text-3xl font-bold tracking-tight sm:text-4xl">Hi {firstName}, I&apos;m <span className="text-gradient">Codi</span></h1>
              <p className="mt-3 text-lg text-muted-foreground">
                I&apos;ll ask you {questions.length || "a few"} short questions about how you feel. It takes about 3 minutes. Your doctor will review everything.
              </p>
              <div className="mt-8 flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
                <Button size="xl" onClick={() => { setTyping(false); start(); }} disabled={!questions.length}>
                  <Mic /> Start talking
                </Button>
                <Button size="xl" variant="outline" onClick={() => { setTyping(true); start(); }} disabled={!questions.length}>
                  <Keyboard /> I&apos;d rather type
                </Button>
              </div>
              {voice.support.ready && !voice.support.listen && (
                <p className="mt-4 text-sm text-muted-foreground">Voice input isn&apos;t supported in this browser — you can type your answers instead.</p>
              )}
              {!questions.length && <p className="mt-4 text-sm text-destructive">The clinic hasn&apos;t set up questions yet.</p>}
              <Disclaimer className="mt-10 text-left" />
            </motion.section>
          )}

          {stage === "questions" && q && (
            <motion.section key="questions" {...fade} className="flex w-full max-w-2xl flex-col items-center">
              <div className="w-full">
                <div className="mb-2 flex items-center justify-between text-sm">
                  <span className="font-semibold">Question {index + 1} of {questions.length}</span>
                  <span className="text-muted-foreground">{Math.round((index / questions.length) * 100)}% done</span>
                </div>
                <Progress value={(index / questions.length) * 100} aria-label="Progress" />
              </div>

              <div className="mt-6"><VoiceOrb state={voice.state} size={180} /></div>
              <p className="mt-2 h-5 text-sm font-medium text-muted-foreground" aria-live="polite">
                {voice.state === "speaking" ? "Codi is speaking…" : voice.state === "listening" ? "Listening… speak now" : typing ? "Type your answer below" : "Tap the mic to answer"}
              </p>

              <AnimatePresence mode="wait">
                <motion.h2 key={q.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }}
                  className="mt-5 text-center text-2xl font-bold leading-snug tracking-tight sm:text-3xl" id="question-text">
                  {q.text}
                </motion.h2>
              </AnimatePresence>

              <div className="mt-6 w-full">
                {typing ? (
                  <Textarea ref={textRef} value={draft} onChange={(e) => setDraft(e.target.value)} rows={3} maxLength={2000}
                    aria-labelledby="question-text" placeholder="Type your answer here…" className="text-base"
                    onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); next(); } }} />
                ) : (
                  <div className={cn("min-h-[92px] rounded-2xl border bg-card/80 p-4 text-lg shadow-soft backdrop-blur transition-colors",
                    voice.state === "listening" && "border-rose-300 ring-4 ring-rose-100 dark:border-rose-800 dark:ring-rose-950")}
                    aria-live="polite" aria-label="Your answer">
                    {draft ? <p>{draft}</p> : <p className="text-muted-foreground">{voice.state === "listening" ? "I'm listening…" : "Your answer will appear here."}</p>}
                  </div>
                )}
              </div>

              <div className="mt-5 grid w-full grid-cols-2 gap-2 sm:grid-cols-4">
                <Button variant={voice.state === "listening" ? "destructive" : "outline"} size="lg" onClick={toggleMic} disabled={!voice.support.listen}
                  aria-label={voice.state === "listening" ? "Stop listening" : "Answer with your voice"}>
                  {voice.state === "listening" ? <MicOff /> : <Mic />} {voice.state === "listening" ? "Stop" : "Mic"}
                </Button>
                <Button variant="outline" size="lg" onClick={() => { voice.stopAll(); autoListen.current = false; setTyping((t) => !t); }}>
                  {typing ? <Mic /> : <Keyboard />} {typing ? "Use voice" : "Type instead"}
                </Button>
                <Button variant="outline" size="lg" onClick={() => { voice.stopListening(); ask(q, index, questions.length); }}>
                  <RotateCcw /> Repeat
                </Button>
                <Button size="lg" onClick={next} disabled={saving || !draft.trim()}>
                  {index === questions.length - 1 ? <><Send /> Submit</> : <>Next <ArrowRight /></>}
                </Button>
              </div>
              {index > 0 && (
                <Button variant="link" className="mt-3" onClick={() => { voice.stopAll(); setIndex(index - 1); }}><ArrowLeft /> Previous question</Button>
              )}
            </motion.section>
          )}

          {(stage === "processing" || stage === "reprocessing") && (
            <motion.section key={stage} {...fade} className="mt-6 flex w-full max-w-xl flex-col items-center text-center">
              <VoiceOrb state="thinking" size={200} />
              <h2 className="mt-6 text-2xl font-bold">{stage === "processing" ? "Preparing your report" : "Reading your test report"}</h2>
              <p className="mt-2 text-muted-foreground">This usually takes less than a minute. You can stay on this page.</p>
              <div className="mt-8 w-full">
                <ProcessingSteps steps={stage === "processing"
                  ? ["Saving your answers", "Analysing your symptoms", "Generating your report"]
                  : ["Uploading your report", "Reading test values", "Updating your assessment"]} />
              </div>
            </motion.section>
          )}

          {stage === "upload" && session && (
            <motion.section key="upload" {...fade} className="mt-4 flex w-full flex-col items-center">
              <div className="mb-6 text-center">
                <Sparkles className="mx-auto h-8 w-8 text-primary" />
                <h2 className="mt-2 text-2xl font-bold">Almost done, {firstName}</h2>
                <p className="mt-1 text-muted-foreground">Your first assessment is ready. Your doctor needs one test result to be sure.</p>
              </div>
              {session.report && session.report.urgency !== "low" && (
                <p className="mb-4 max-w-xl text-center text-sm text-muted-foreground">{session.report.recommended_action}</p>
              )}
              <UploadCard testName={session.report?.test_name} testReason={session.report?.test_reason} onUpload={upload} />
              <Disclaimer className="mt-8 w-full max-w-xl" />
            </motion.section>
          )}

          {stage === "done" && session?.report && (
            <motion.section key="done" {...fade} className="mt-2 flex w-full flex-col items-center">
              <div className="mb-6 text-center">
                <motion.div initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", bounce: 0.5 }}
                  className="mx-auto grid h-16 w-16 place-items-center rounded-full bg-gradient-to-br from-teal-500 to-sky-500 text-white shadow-lift">
                  <Sparkles className="h-8 w-8" />
                </motion.div>
                <h2 className="mt-4 text-2xl font-bold sm:text-3xl">Thank you, {firstName}</h2>
                <p className="mt-1 text-muted-foreground">Here is your preliminary report. Your doctor will review it.</p>
              </div>
              <ResultCard report={session.report} />
              <Button variant="outline" size="lg" className="mt-8" onClick={() => { setSession(null); setStage("intro"); }}>
                <Plus /> Start a new check-in
              </Button>
            </motion.section>
          )}
        </AnimatePresence>
      </main>
    </div>
  );
}
