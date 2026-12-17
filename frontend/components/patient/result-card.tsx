"use client";
import { motion } from "framer-motion";
import { AlertTriangle, CalendarClock, CheckCircle2, Clock, FlaskConical, HeartPulse, Phone, Pill, Stethoscope } from "lucide-react";
import { Disclaimer } from "@/components/shared/disclaimer";
import type { Lang } from "@/lib/i18n";
import type { PatientReport } from "@/lib/types";
import { cn } from "@/lib/utils";

const EMERGENCY_NUMBER = process.env.NEXT_PUBLIC_EMERGENCY_NUMBER || "1122";

const URGENCY_COPY = {
  low: { title: "Low urgency", text: "Your symptoms do not look urgent.", cls: "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100" },
  medium: { title: "Medium urgency", text: "Please follow the advice below and wait for your doctor's review.", cls: "border-yellow-200 bg-yellow-50 text-yellow-900 dark:border-yellow-900 dark:bg-yellow-950/40 dark:text-yellow-100" },
  high: { title: "High urgency", text: "Please contact the clinic today.", cls: "border-orange-200 bg-orange-50 text-orange-900 dark:border-orange-900 dark:bg-orange-950/40 dark:text-orange-100" },
  emergency: { title: "Get emergency help now", text: "Go to the nearest Emergency Room or call your local emergency number. Do not wait.", cls: "border-red-300 bg-red-600 text-white" },
};

/** Roman Urdu labels. Report text written by the AI / doctor stays as written (medicine names, doses). */
const UR = {
  urgency: {
    low: { title: "Kam fori", text: "Aap ki alamaat fori khatre wali nahi lagtin." },
    medium: { title: "Darmiyani fori", text: "Neeche di gayi hidayat par amal karein aur doctor ke jaize ka intezar karein." },
    high: { title: "Zyada fori", text: "Barah-e-karam aaj hi clinic se rabta karein." },
    emergency: { title: "Foran emergency madad lein", text: "Foran qareebi Emergency jayein ya emergency number par call karein. Intezar na karein." },
  },
  summary: "Aap ke liye khulasa", todo: "Ab kya karein", tests: "Aap ke test ke nataij", call: "Call karein",
  reviewedBy: (n: string) => `${n} ne dekh liya`, yourDoctor: "aap ke doctor", seeYou: "Aap ka doctor aap se milna chahta hai",
  waiting: "Doctor ke jaize ka intezar", checked: "Aap ke doctor ne yeh report dekh li hai.",
  contact: "Clinic aap se mulaqat tay karne ke liye rabta karega.", soon: "Doctor jald aap ki report dekhega. Yeh yahin mehfooz rahegi.",
  note: "Doctor ka note:", reviewing: "Aap ka doctor aap ki report dekh raha hai. Manzoori ke baad aap ka ilaaj ka plan yahan nazar aayega.",
};
const REVIEWING_EN = "Your doctor is reviewing your report. You will see your treatment plan here once it is approved.";

export function ResultCard({ report, lang = "en" }: { report: PatientReport; lang?: Lang }) {
  const ur = lang === "ur";
  const u = ur ? { ...URGENCY_COPY[report.urgency], ...UR.urgency[report.urgency] } : URGENCY_COPY[report.urgency];
  const action = ur && report.recommended_action === REVIEWING_EN ? UR.reviewing : report.recommended_action;
  const reviewed = report.status === "approved" || report.status === "edited";
  return (
    <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="mx-auto w-full max-w-2xl space-y-4">
      <div className={cn("flex items-start gap-4 rounded-2xl border p-5", u.cls)} role={report.urgency === "emergency" ? "alert" : undefined}>
        <div className="relative">
          {report.urgency === "emergency" && <span className="absolute inset-0 animate-ping-slow rounded-full bg-white/40" />}
          {report.urgency === "emergency" ? <AlertTriangle className="relative h-7 w-7" /> : <HeartPulse className="h-7 w-7" />}
        </div>
        <div>
          <p className="text-lg font-bold">{u.title}</p>
          <p className="text-sm opacity-90">{u.text}</p>
          {report.urgency === "emergency" && (
            <a href={`tel:${EMERGENCY_NUMBER}`} className="mt-3 inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2 text-sm font-bold text-red-700 shadow">
              <Phone className="h-4 w-4" /> {ur ? UR.call : "Call"} {EMERGENCY_NUMBER}
            </a>
          )}
        </div>
      </div>

      <div className="rounded-2xl border bg-card p-6 shadow-soft">
        {report.multi_agent && report.specialty_name && (
          <span className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800 dark:bg-sky-950/50 dark:text-sky-200">
            <Stethoscope className="h-3.5 w-3.5" /> {report.specialty_name} Assistant
          </span>
        )}
        <p className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">{ur ? UR.summary : "Summary for you"}</p>
        <p className="mt-2 text-lg leading-relaxed">{report.patient_friendly_summary}</p>
        <div className="mt-5 rounded-xl bg-teal-50/70 p-4 dark:bg-teal-950/30">
          <p className="text-sm font-semibold">{ur ? UR.todo : "What to do now"}</p>
          <p className="mt-1 text-sm leading-relaxed">{action}</p>
        </div>
        {!!report.lab_findings?.length && (
          <div className="mt-4 rounded-xl bg-sky-50/70 p-4 dark:bg-sky-950/30">
            <p className="flex items-center gap-2 text-sm font-semibold"><FlaskConical className="h-4 w-4" /> {ur ? UR.tests : "Your test results"}</p>
            <ul className="mt-2 space-y-1 text-sm">{report.lab_findings.map((f) => <li key={f}>• {f}</li>)}</ul>
          </div>
        )}
      </div>

      {report.multi_agent && report.plan && <TreatmentPlan plan={report.plan} ur={ur} />}

      <div className="flex items-start gap-4 rounded-2xl border bg-card p-5 shadow-soft">
        <div className={cn("grid h-11 w-11 shrink-0 place-items-center rounded-xl", reviewed ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300" : "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300")}>
          {reviewed ? <CheckCircle2 className="h-6 w-6" /> : report.status === "rejected" ? <Stethoscope className="h-6 w-6" /> : <Clock className="h-6 w-6" />}
        </div>
        <div>
          <p className="font-semibold">
            {ur
              ? (reviewed ? UR.reviewedBy(report.reviewed_by_name ?? UR.yourDoctor) : report.status === "rejected" ? UR.seeYou : UR.waiting)
              : (reviewed ? `Reviewed by ${report.reviewed_by_name ?? "your doctor"}` : report.status === "rejected" ? "Your doctor would like to see you" : "Waiting for doctor review")}
          </p>
          <p className="text-sm text-muted-foreground">
            {ur
              ? (reviewed ? UR.checked : report.status === "rejected" ? UR.contact : UR.soon)
              : (reviewed ? "Your doctor has checked this report." : report.status === "rejected" ? "The clinic will contact you to arrange a visit." : "A doctor will review your report soon. We'll keep it here for you.")}
          </p>
          {reviewed && report.doctor_notes && <p className="mt-2 rounded-xl bg-secondary p-3 text-sm"><span className="font-semibold">{ur ? UR.note : "Doctor's note:"}</span> {report.doctor_notes}</p>}
        </div>
      </div>

      <Disclaimer />
    </motion.div>
  );
}

type Plan = NonNullable<PatientReport["plan"]>;

/** Shown only after the doctor approves a multi-agent report. */
const PLAN_UR = {
  title: "Aap ka plan, doctor ki manzoori ke saath", for: "Kis liye:", much: "Kitni:", long: "Kitne din:", doctor: "Doctor:",
  none: "Is dafa koi dawai tajweez nahi ki gayi.", help: "Faida mand baatein", tests: "Tests:", follow: "Dobara dikhana:",
  only: "Dawai sirf utni hi lein jitni doctor ne manzoor ki hai.",
};

function TreatmentPlan({ plan, ur = false }: { plan: Plan; ur?: boolean }) {
  return (
    <div className="rounded-2xl border border-emerald-200 bg-card p-6 shadow-soft dark:border-emerald-900">
      <p className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-300">
        <CheckCircle2 className="h-4 w-4" /> {ur ? PLAN_UR.title : "Your plan, approved by your doctor"}
      </p>
      {plan.medicines.length > 0 ? (
        <ul className="mt-4 space-y-3">
          {plan.medicines.map((m) => (
            <li key={m.generic_name} className="rounded-xl bg-secondary/60 p-4">
              <p className="flex items-center gap-2 font-semibold"><Pill className="h-4 w-4 text-primary" /> {m.generic_name}</p>
              {m.purpose && <p className="mt-0.5 text-sm text-muted-foreground">{ur ? PLAN_UR.for : "For:"} {m.purpose}</p>}
              <p className="mt-2 text-sm"><span className="font-medium">{ur ? PLAN_UR.much : "How much:"}</span> {m.dose_range} · {m.frequency}</p>
              {m.duration && <p className="text-sm"><span className="font-medium">{ur ? PLAN_UR.long : "For how long:"}</span> {m.duration}</p>}
              {m.doctor_note && <p className="mt-2 rounded-lg bg-card p-2 text-sm"><span className="font-semibold">{ur ? PLAN_UR.doctor : "Doctor:"}</span> {m.doctor_note}</p>}
              {m.warnings.length > 0 && (
                <ul className="mt-2 space-y-1 text-xs text-amber-800 dark:text-amber-300">
                  {m.warnings.map((w) => <li key={w} className="flex gap-1.5"><AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" /> {w}</li>)}
                </ul>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-sm text-muted-foreground">{ur ? PLAN_UR.none : "No medicines were prescribed for this visit."}</p>
      )}
      {plan.advice.length > 0 && (
        <div className="mt-4">
          <p className="text-sm font-semibold">{ur ? PLAN_UR.help : "Things that help"}</p>
          <ul className="mt-1 space-y-1 text-sm">{plan.advice.map((a) => <li key={a}>• {a}</li>)}</ul>
        </div>
      )}
      {plan.tests.length > 0 && (
        <p className="mt-4 flex items-start gap-2 text-sm"><FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" /> {ur ? PLAN_UR.tests : "Tests:"} {plan.tests.join(", ")}</p>
      )}
      {plan.follow_up && (
        <p className="mt-2 flex items-start gap-2 text-sm"><CalendarClock className="mt-0.5 h-4 w-4 shrink-0 text-primary" /> {ur ? PLAN_UR.follow : "Follow-up:"} {plan.follow_up}</p>
      )}
      {plan.disclaimer && <p className="mt-4 text-xs text-muted-foreground">{plan.disclaimer} {ur ? PLAN_UR.only : "Take medicines only as your doctor approved."}</p>}
    </div>
  );
}
