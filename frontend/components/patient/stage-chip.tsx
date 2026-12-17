"use client";
import { AnimatePresence, motion } from "framer-motion";
import { Bot, Stethoscope } from "lucide-react";
import { t, type Lang } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** Shows who the patient is talking to: Codi (triage) or a specialist assistant. */
export function StageChip({ specialist, lang = "en" }: { specialist?: string | null; lang?: Lang }) {
  return (
    <AnimatePresence mode="wait">
      <motion.span key={specialist ?? "codi"} initial={{ opacity: 0, y: -6, scale: 0.95 }} animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 6 }} transition={{ duration: 0.25 }}
        className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold shadow-soft",
          specialist ? "border-sky-200 bg-sky-50 text-sky-800 dark:border-sky-900 dark:bg-sky-950/50 dark:text-sky-200"
            : "border-teal-200 bg-teal-50 text-teal-800 dark:border-teal-900 dark:bg-teal-950/50 dark:text-teal-200")}
        aria-live="polite">
        {specialist ? <Stethoscope className="h-3.5 w-3.5" /> : <Bot className="h-3.5 w-3.5" />}
        {specialist ? t("assistant", lang)(specialist) : t("talkingToCodi", lang)}
      </motion.span>
    </AnimatePresence>
  );
}

/** Animated hand-off from Codi to the specialist assistant. */
export function Handoff({ name, lang = "en" }: { name: string; lang?: Lang }) {
  return (
    <div className="flex flex-col items-center text-center">
      <div className="flex items-center gap-4">
        <motion.div initial={{ x: 0 }} animate={{ x: [0, 6, 0] }} transition={{ repeat: Infinity, duration: 1.4 }}
          className="grid h-16 w-16 place-items-center rounded-2xl bg-gradient-to-br from-teal-500 to-teal-600 text-white shadow-lift">
          <Bot className="h-8 w-8" />
        </motion.div>
        <div className="flex gap-1.5" aria-hidden>
          {[0, 1, 2].map((i) => (
            <motion.span key={i} className="h-2 w-2 rounded-full bg-primary"
              animate={{ opacity: [0.2, 1, 0.2] }} transition={{ repeat: Infinity, duration: 1.2, delay: i * 0.2 }} />
          ))}
        </div>
        <motion.div initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", bounce: 0.5, delay: 0.3 }}
          className="grid h-16 w-16 place-items-center rounded-2xl bg-gradient-to-br from-sky-500 to-indigo-500 text-white shadow-lift">
          <Stethoscope className="h-8 w-8" />
        </motion.div>
      </div>
      <h2 className="mt-6 text-2xl font-bold" aria-live="polite">{t("connecting", lang)(name)}</h2>
      <p className="mt-2 max-w-md text-muted-foreground">{t("connectingSub", lang)}</p>
    </div>
  );
}
