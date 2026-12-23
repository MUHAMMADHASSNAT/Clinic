"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { toast } from "sonner";
import {
  AlertTriangle, ArrowLeft, ArrowRight, HelpCircle, Keyboard, Languages, LogOut, Mic, MicOff, Phone, Plus, RotateCcw, Send, Sparkles, Volume2, VolumeX,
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
import { Handoff, StageChip } from "@/components/patient/stage-chip";
import { useAuth } from "@/hooks/use-auth";
import { useVoiceAgent } from "@/hooks/use-voice-agent";
import { useFeatures } from "@/hooks/use-features";
import { api } from "@/lib/api";
import { t, useLang, type Lang } from "@/lib/i18n";
import type { ChatTurn, Question, Session } from "@/lib/types";
import { cn } from "@/lib/utils";

type Stage = "loading" | "intro" | "questions" | "chat" | "handoff" | "emergency" | "processing" | "upload" | "reprocessing" | "done";

const EMERGENCY_NUMBER = process.env.NEXT_PUBLIC_EMERGENCY_NUMBER || "1122";

const fade = {
  initial: { opacity: 0, y: 16 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.4, ease: [0.16, 1, 0.3, 1] } },
  exit: { opacity: 0, y: -12, transition: { duration: 0.2 } },
};

export default function PatientPage() {
  const { user, logout } = useAuth();
  const voice = useVoiceAgent();
  const { multiAgent } = useFeatures();
  const { lang, setLang } = useLang();
  /** base question being asked again because the answer was unclear */
  const [reask, setReask] = useState<{ qid: string; text: string; attempt: number } | null>(null);
  const [chat, setChat] = useState<ChatTurn | null>(null);
  const [specialistName, setSpecialistName] = useState<string | null>(null);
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
  const baseText = (x?: Question) => (x ? (lang === "ur" && x.text_ur ? x.text_ur : x.text) : "");

  useEffect(() => { voice.setLanguage(lang); }, [lang, voice.setLanguage]); // eslint-disable-line react-hooks/exhaustive-deps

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
    if (!session || !["processing", "reprocessing", "emergency"].includes(stage)) return;
    const t = setInterval(async () => {
      try {
        const s = await api.session(session.id);
        if (stage === "emergency") { setSession(s); return; } // keep the emergency message on screen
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
    const ur = lang === "ur";
    const prefix = i === 0 ? (ur ? `Assalam-o-alaikum ${firstName}, main Codi hoon. ` : `Hi ${firstName}, I'm Codi. `) : "";
    const num = ur ? `Sawal ${i + 1}.` : `Question ${i + 1} of ${total}.`;
    await voice.speak(`${prefix}${num} ${ur && question.text_ur ? question.text_ur : question.text}`);
    if (autoListen.current && voice.support.listen) voice.listen();
  }, [firstName, voice, lang]);

  // speak each question when it appears
  useEffect(() => {
    if (stage !== "questions" || !q) return;
    setDraft(answers[q.id] ?? "");
    voice.setTranscript("");
    voice.setError(null);
    ask(q, index, questions.length);
    return () => voice.stopAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stage, index, q?.id, lang]);

  // multi-agent: speak each Codi / specialist question
  useEffect(() => {
    if (stage !== "chat" || !chat?.question) return;
    setDraft("");
    voice.setTranscript("");
    voice.setError(null);
    (async () => {
      await voice.speak(chat.question!);
      if (autoListen.current && voice.support.listen) voice.listen();
    })();
    return () => voice.stopAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stage, chat?.question, chat?.number]);

  useEffect(() => { if (typing) textRef.current?.focus(); }, [typing, index, chat?.number]);

  async function handleTurn(turn: ChatTurn) {
    if (!session) return;
    if (turn.stage === "triage" || turn.stage === "specialist") {
      setChat(turn);
      setStage("chat");
    } else if (turn.stage === "handoff") {
      const name = turn.specialty?.name ?? turn.routing?.primary_name ?? "Specialist";
      setSpecialistName(name);
      setChat(null);
      setStage("handoff");
      await voice.speak(t("sayHandoff", lang)(name));
      setTimeout(() => { setChat({ ...turn, stage: "specialist" }); setStage("chat"); }, 1800);
    } else if (turn.stage === "ready") {
      await api.submit(session.id);
      setStage("processing");
      voice.speak(t("sayReady", lang));
    } else if (turn.stage === "emergency") {
      setChat(turn);
      setStage("emergency");
      voice.speak(t("sayEmergency", lang));
    }
  }

  async function sendChat() {
    if (!session || !chat) return;
    const text = draft.trim();
    if (!text) return toast.warning(t("pleaseAnswer", lang));
    voice.stopAll();
    setSaving(true);
    try {
      const turn = chat.stage === "triage" ? await api.triageMessage(session.id, text, lang) : await api.specialistMessage(session.id, text, lang);
      if (turn.reask) setDraft("");
      await handleTurn(turn);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not send your answer");
    } finally {
      setSaving(false);
    }
  }

  async function start(typingMode = typing) {
    if (questions.length === 0) return toast.error("The clinic hasn't set up any questions yet. Please try again later.");
    try {
      const s = await api.startSession();
      setSession(s);
      setAnswers({});
      setIndex(0);
      setChat(null);
      setSpecialistName(null);
      setReask(null);
      autoListen.current = voice.support.listen && !typingMode;
      setStage("questions");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not start");
    }
  }

  async function next() {
    if (!session || !q) return;
    const text = draft.trim();
    if (!text) return toast.warning(t("pleaseAnswer", lang));
    voice.stopAll();
    setSaving(true);
    try {
      // Is this really an answer to the question? If not, ask again once (rephrased), then accept.
      const attempt = reask?.qid === q.id ? reask.attempt : 0;
      // One request: the server checks the answer and saves it only if it is accepted.
      const check = await api.saveAnswer(session.id, q.id, text, { check: true, attempt, language: lang });
      if (check.accept === false && check.question) {
        setReask({ qid: q.id, text: check.question, attempt: attempt + 1 });
        setDraft("");
        voice.setTranscript("");
        setSaving(false);
        await voice.speak(check.question);
        if (autoListen.current && voice.support.listen) voice.listen();
        return;
      }
      setReask(null);
      if (check.saved === false) await api.saveAnswer(session.id, q.id, text); // older backend without check
      setAnswers((a) => ({ ...a, [q.id]: text }));
      if (index < questions.length - 1) {
        setIndex(index + 1);
      } else if (multiAgent) {
        await handleTurn(await api.triageMessage(session.id, undefined, lang)); // Codi's clarifying questions
      } else {
        await api.submit(session.id);
        setStage("processing");
        voice.speak(t("sayPreparing", lang));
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
  const inChat = stage === "chat" && !!chat?.question;
  const showQuestion = (stage === "questions" && !!q) || inChat;
  const baseReask = !inChat && !!q && reask?.qid === q.id;
  const qText = inChat ? chat!.question! : baseReask ? reask!.text : baseText(q);
  const isReask = inChat ? !!chat!.reask : baseReask;
  const qKey = inChat ? `chat-${chat!.stage}-${chat!.number}` : q?.id ?? "";
  const qNum = inChat ? chat!.number ?? 1 : index + 1;
  const qTotal = inChat ? chat!.max ?? 4 : questions.length;
  const isLastBase = !inChat && index === questions.length - 1;
  const repeat = () => { voice.stopListening(); if (inChat || baseReask) { voice.speak(qText); } else if (q) { ask(q, index, questions.length); } };
  const toggleLang = () => setLang(lang === "ur" ? "en" : "ur");

  return (
    <div className="bg-app relative min-h-screen overflow-hidden">
      <div className="pointer-events-none absolute -left-40 top-20 h-[28rem] w-[28rem] rounded-full bg-teal-300/25 blur-3xl dark:bg-teal-800/20" aria-hidden />
      <div className="pointer-events-none absolute -right-40 bottom-0 h-[28rem] w-[28rem] rounded-full bg-sky-300/25 blur-3xl dark:bg-sky-900/20" aria-hidden />

      <header className="container relative z-10 flex h-16 items-center justify-between pt-[env(safe-area-inset-top)]">
        <Logo href="/patient" />
        <div className="flex items-center gap-1">
          <InstallButton compact />
          <Button variant="ghost" size="sm" onClick={toggleLang} aria-label={lang === "ur" ? "Switch to English" : "Roman Urdu mein badlein"}>
            <Languages /> <span>{lang === "ur" ? "English" : "Urdu"}</span>
          </Button>
          <Button variant="ghost" size="icon" onClick={voice.toggleMute} aria-label={voice.muted ? "Turn Codi's voice on" : "Mute Codi's voice"}>
            {voice.muted ? <VolumeX /> : <Volume2 />}
          </Button>
          <ThemeToggle />
          <Button variant="ghost" size="sm" onClick={logout}><LogOut /> <span className="hidden sm:inline">{t("signOut", lang)}</span></Button>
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
              <h1 className="mt-6 text-3xl font-bold tracking-tight sm:text-4xl">{t("hi", lang)(firstName)} <span className="text-gradient">Codi</span></h1>
              <p className="mt-3 text-lg text-muted-foreground">{t("intro", lang)(questions.length || (lang === "ur" ? "kuch" : "a few"))}</p>
              <LanguagePicker lang={lang} onChange={setLang} />
              <div className="mt-8 flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
                <Button size="xl" onClick={() => { setTyping(false); start(false); }} disabled={!questions.length}>
                  <Mic /> {t("startTalking", lang)}
                </Button>
                <Button size="xl" variant="outline" onClick={() => { setTyping(true); start(true); }} disabled={!questions.length}>
                  <Keyboard /> {t("ratherType", lang)}
                </Button>
              </div>
              {voice.support.ready && !voice.support.listen && (
                <p className="mt-4 text-sm text-muted-foreground">{t("noVoice", lang)}</p>
              )}
              {!questions.length && <p className="mt-4 text-sm text-destructive">{t("noQuestions", lang)}</p>}
              <Disclaimer className="mt-10 text-left" />
            </motion.section>
          )}

          {showQuestion && (
            <motion.section key={inChat ? "chat" : "questions"} {...fade} className="flex w-full max-w-2xl flex-col items-center">
              {multiAgent && (
                <div className="mb-4"><StageChip lang={lang} specialist={inChat && chat!.stage === "specialist" ? specialistName ?? chat!.specialty?.name : null} /></div>
              )}
              <div className="w-full">
                <div className="mb-2 flex items-center justify-between text-sm">
                  <span className="font-semibold">{inChat ? t("questionOfUpTo", lang)(qNum, qTotal) : t("questionOf", lang)(qNum, qTotal)}</span>
                  <span className="text-muted-foreground">{inChat ? (chat!.stage === "triage" ? t("followUps", lang) : t("specialistQs", lang)) : t("done", lang)(Math.round((index / questions.length) * 100))}</span>
                </div>
                <Progress value={((qNum - 1) / Math.max(qTotal, 1)) * 100} aria-label="Progress" />
              </div>

              <div className="mt-6"><VoiceOrb state={voice.state} size={180} /></div>
              <p className="mt-2 h-5 text-sm font-medium text-muted-foreground" aria-live="polite">
                {voice.state === "speaking" ? t("speaking", lang) : voice.state === "listening" ? t("listening", lang) : typing ? t("typeBelow", lang) : t("tapMic", lang)}
              </p>

              {isReask && (
                <span className="mt-4 inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-100" role="status">
                  <HelpCircle className="h-3.5 w-3.5" /> {t("clarify", lang)}
                </span>
              )}
              <AnimatePresence mode="wait">
                <motion.h2 key={`${qKey}-${isReask ? "r" : "q"}`} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }}
                  className="mt-5 text-center text-2xl font-bold leading-snug tracking-tight sm:text-3xl" id="question-text">
                  {qText}
                </motion.h2>
              </AnimatePresence>

              <div className="mt-6 w-full">
                {typing ? (
                  <Textarea ref={textRef} value={draft} onChange={(e) => setDraft(e.target.value)} rows={3} maxLength={2000}
                    aria-labelledby="question-text" placeholder={t("placeholder", lang)} className="text-base"
                    onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (inChat) { sendChat(); } else { next(); } } }} />
                ) : (
                  <div className={cn("min-h-[92px] rounded-2xl border bg-card/80 p-4 text-lg shadow-soft backdrop-blur transition-colors",
                    voice.state === "listening" && "border-rose-300 ring-4 ring-rose-100 dark:border-rose-800 dark:ring-rose-950")}
                    aria-live="polite" aria-label="Your answer">
                    {draft ? <p>{draft}</p> : <p className="text-muted-foreground">{voice.state === "listening" ? t("imListening", lang) : t("answerHere", lang)}</p>}
                  </div>
                )}
              </div>

              <div className="mt-5 grid w-full grid-cols-2 gap-2 sm:grid-cols-4">
                <Button variant={voice.state === "listening" ? "destructive" : "outline"} size="lg" onClick={toggleMic} disabled={!voice.support.listen}
                  aria-label={voice.state === "listening" ? "Stop listening" : "Answer with your voice"}>
                  {voice.state === "listening" ? <MicOff /> : <Mic />} {voice.state === "listening" ? t("stop", lang) : t("mic", lang)}
                </Button>
                <Button variant="outline" size="lg" onClick={() => { voice.stopAll(); autoListen.current = false; setTyping((t) => !t); }}>
                  {typing ? <Mic /> : <Keyboard />} {typing ? t("useVoice", lang) : t("typeInstead", lang)}
                </Button>
                <Button variant="outline" size="lg" onClick={repeat}>
                  <RotateCcw /> {t("repeat", lang)}
                </Button>
                <Button size="lg" onClick={inChat ? sendChat : next} disabled={saving || !draft.trim()}>
                  {isLastBase && !multiAgent ? <><Send /> {t("submit", lang)}</> : <>{t("next", lang)} <ArrowRight /></>}
                </Button>
              </div>
              {!inChat && index > 0 && (
                <Button variant="link" className="mt-3" onClick={() => { voice.stopAll(); setReask(null); setIndex(index - 1); }}><ArrowLeft /> {t("previous", lang)}</Button>
              )}
            </motion.section>
          )}

          {stage === "handoff" && (
            <motion.section key="handoff" {...fade} className="mt-16 flex w-full max-w-xl flex-col items-center">
              <Handoff lang={lang} name={specialistName ?? "Specialist"} />
            </motion.section>
          )}

          {stage === "emergency" && (
            <motion.section key="emergency" {...fade} className="mt-6 flex w-full max-w-xl flex-col items-center text-center" role="alert">
              <div className="relative grid h-24 w-24 place-items-center rounded-full bg-red-600 text-white shadow-lift">
                <span className="absolute inset-0 animate-ping-slow rounded-full bg-red-500/50" aria-hidden />
                <AlertTriangle className="relative h-12 w-12" />
              </div>
              <h2 className="mt-6 text-3xl font-bold text-red-700 dark:text-red-400">{t("emergencyTitle", lang)}</h2>
              <p className="mt-3 text-lg">{t("emergencyText", lang)(chat?.red_flags?.length ? ` (${chat.red_flags.join(", ")})` : "")}</p>
              <a href={`tel:${EMERGENCY_NUMBER}`} className="mt-6 inline-flex items-center gap-2 rounded-2xl bg-red-600 px-6 py-4 text-lg font-bold text-white shadow-lift hover:bg-red-700">
                <Phone className="h-5 w-5" /> {t("call", lang)} {EMERGENCY_NUMBER}
              </a>
              <p className="mt-6 text-sm text-muted-foreground">{t("doctorAlerted", lang)}</p>
              {session?.report && session.status !== "processing" && (
                <Button variant="outline" size="lg" className="mt-4" onClick={() => routeSession(session)}>{t("seeReport", lang)}</Button>
              )}
              <Disclaimer className="mt-8 w-full text-left" />
            </motion.section>
          )}

          {(stage === "processing" || stage === "reprocessing") && (
            <motion.section key={stage} {...fade} className="mt-6 flex w-full max-w-xl flex-col items-center text-center">
              <VoiceOrb state="thinking" size={200} />
              <h2 className="mt-6 text-2xl font-bold">{stage === "processing" ? t("preparing", lang) : t("readingTest", lang)}</h2>
              <p className="mt-2 text-muted-foreground">{t("usually", lang)}</p>
              <div className="mt-8 w-full">
                <ProcessingSteps steps={[...(stage === "processing" ? (multiAgent ? t("stepsMulti", lang) : t("stepsBase", lang)) : t("stepsLab", lang))]} />
              </div>
            </motion.section>
          )}

          {stage === "upload" && session && (
            <motion.section key="upload" {...fade} className="mt-4 flex w-full flex-col items-center">
              <div className="mb-6 text-center">
                <Sparkles className="mx-auto h-8 w-8 text-primary" />
                <h2 className="mt-2 text-2xl font-bold">{t("almostDone", lang)(firstName)}</h2>
                <p className="mt-1 text-muted-foreground">{t("needTest", lang)}</p>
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
                <h2 className="mt-4 text-2xl font-bold sm:text-3xl">{t("thanks", lang)(firstName)}</h2>
                <p className="mt-1 text-muted-foreground">{t("prelim", lang)}</p>
              </div>
              <ResultCard report={session.report} lang={lang} />
              <Button variant="outline" size="lg" className="mt-8" onClick={() => { setSession(null); setStage("intro"); }}>
                <Plus /> {t("newCheckin", lang)}
              </Button>
            </motion.section>
          )}
        </AnimatePresence>
      </main>
    </div>
  );
}

function LanguagePicker({ lang, onChange }: { lang: Lang; onChange: (l: Lang) => void }) {
  const opts: { v: Lang; label: string; sub: string }[] = [
    { v: "en", label: "English", sub: "Questions in English" },
    { v: "ur", label: "Roman Urdu", sub: "Sawal Urdu mein" },
  ];
  return (
    <div className="mt-6 w-full sm:w-auto" role="radiogroup" aria-label="Language / Zubaan">
      <p className="mb-2 flex items-center justify-center gap-1.5 text-sm font-medium text-muted-foreground"><Languages className="h-4 w-4" /> Language / Zubaan</p>
      <div className="grid grid-cols-2 gap-2 rounded-2xl border bg-card/70 p-1.5 shadow-soft backdrop-blur">
        {opts.map((o) => (
          <button key={o.v} type="button" role="radio" aria-checked={lang === o.v} onClick={() => onChange(o.v)}
            className={cn("rounded-xl px-4 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              lang === o.v ? "bg-primary text-primary-foreground shadow-soft" : "hover:bg-secondary")}>
            <span className="block text-sm font-semibold">{o.label}</span>
            <span className={cn("block text-xs", lang === o.v ? "text-primary-foreground/80" : "text-muted-foreground")}>{o.sub}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
