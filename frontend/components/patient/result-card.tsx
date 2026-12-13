"use client";
import { motion } from "framer-motion";
import { AlertTriangle, CalendarClock, CheckCircle2, Clock, FlaskConical, HeartPulse, Phone, Pill, Stethoscope } from "lucide-react";
import { Disclaimer } from "@/components/shared/disclaimer";
import type { PatientReport } from "@/lib/types";
import { cn } from "@/lib/utils";

const EMERGENCY_NUMBER = process.env.NEXT_PUBLIC_EMERGENCY_NUMBER || "1122";

const URGENCY_COPY = {
  low: { title: "Low urgency", text: "Your symptoms do not look urgent.", cls: "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100" },
  medium: { title: "Medium urgency", text: "Please follow the advice below and wait for your doctor's review.", cls: "border-yellow-200 bg-yellow-50 text-yellow-900 dark:border-yellow-900 dark:bg-yellow-950/40 dark:text-yellow-100" },
  high: { title: "High urgency", text: "Please contact the clinic today.", cls: "border-orange-200 bg-orange-50 text-orange-900 dark:border-orange-900 dark:bg-orange-950/40 dark:text-orange-100" },
  emergency: { title: "Get emergency help now", text: "Go to the nearest Emergency Room or call your local emergency number. Do not wait.", cls: "border-red-300 bg-red-600 text-white" },
};

export function ResultCard({ report }: { report: PatientReport }) {
  const u = URGENCY_COPY[report.urgency];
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
              <Phone className="h-4 w-4" /> Call {EMERGENCY_NUMBER}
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
        <p className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">Summary for you</p>
        <p className="mt-2 text-lg leading-relaxed">{report.patient_friendly_summary}</p>
        <div className="mt-5 rounded-xl bg-teal-50/70 p-4 dark:bg-teal-950/30">
          <p className="text-sm font-semibold">What to do now</p>
          <p className="mt-1 text-sm leading-relaxed">{report.recommended_action}</p>
        </div>
        {!!report.lab_findings?.length && (
          <div className="mt-4 rounded-xl bg-sky-50/70 p-4 dark:bg-sky-950/30">
            <p className="flex items-center gap-2 text-sm font-semibold"><FlaskConical className="h-4 w-4" /> Your test results</p>
            <ul className="mt-2 space-y-1 text-sm">{report.lab_findings.map((f) => <li key={f}>• {f}</li>)}</ul>
          </div>
        )}
      </div>

      {report.multi_agent && report.plan && <TreatmentPlan plan={report.plan} />}

      <div className="flex items-start gap-4 rounded-2xl border bg-card p-5 shadow-soft">
        <div className={cn("grid h-11 w-11 shrink-0 place-items-center rounded-xl", reviewed ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300" : "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300")}>
          {reviewed ? <CheckCircle2 className="h-6 w-6" /> : report.status === "rejected" ? <Stethoscope className="h-6 w-6" /> : <Clock className="h-6 w-6" />}
        </div>
        <div>
          <p className="font-semibold">
            {reviewed ? `Reviewed by ${report.reviewed_by_name ?? "your doctor"}` : report.status === "rejected" ? "Your doctor would like to see you" : "Waiting for doctor review"}
          </p>
          <p className="text-sm text-muted-foreground">
            {reviewed ? "Your doctor has checked this report." : report.status === "rejected" ? "The clinic will contact you to arrange a visit." : "A doctor will review your report soon. We'll keep it here for you."}
          </p>
          {reviewed && report.doctor_notes && <p className="mt-2 rounded-xl bg-secondary p-3 text-sm"><span className="font-semibold">Doctor&apos;s note:</span> {report.doctor_notes}</p>}
        </div>
      </div>

      <Disclaimer />
    </motion.div>
  );
}

type Plan = NonNullable<PatientReport["plan"]>;

/** Shown only after the doctor approves a multi-agent report. */
function TreatmentPlan({ plan }: { plan: Plan }) {
  return (
    <div className="rounded-2xl border border-emerald-200 bg-card p-6 shadow-soft dark:border-emerald-900">
      <p className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-300">
        <CheckCircle2 className="h-4 w-4" /> Your plan, approved by your doctor
      </p>
      {plan.medicines.length > 0 ? (
        <ul className="mt-4 space-y-3">
          {plan.medicines.map((m) => (
            <li key={m.generic_name} className="rounded-xl bg-secondary/60 p-4">
              <p className="flex items-center gap-2 font-semibold"><Pill className="h-4 w-4 text-primary" /> {m.generic_name}</p>
              {m.purpose && <p className="mt-0.5 text-sm text-muted-foreground">For: {m.purpose}</p>}
              <p className="mt-2 text-sm"><span className="font-medium">How much:</span> {m.dose_range} · {m.frequency}</p>
              {m.duration && <p className="text-sm"><span className="font-medium">For how long:</span> {m.duration}</p>}
              {m.doctor_note && <p className="mt-2 rounded-lg bg-card p-2 text-sm"><span className="font-semibold">Doctor:</span> {m.doctor_note}</p>}
              {m.warnings.length > 0 && (
                <ul className="mt-2 space-y-1 text-xs text-amber-800 dark:text-amber-300">
                  {m.warnings.map((w) => <li key={w} className="flex gap-1.5"><AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" /> {w}</li>)}
                </ul>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-sm text-muted-foreground">No medicines were prescribed for this visit.</p>
      )}
      {plan.advice.length > 0 && (
        <div className="mt-4">
          <p className="text-sm font-semibold">Things that help</p>
          <ul className="mt-1 space-y-1 text-sm">{plan.advice.map((a) => <li key={a}>• {a}</li>)}</ul>
        </div>
      )}
      {plan.tests.length > 0 && (
        <p className="mt-4 flex items-start gap-2 text-sm"><FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" /> Tests: {plan.tests.join(", ")}</p>
      )}
      {plan.follow_up && (
        <p className="mt-2 flex items-start gap-2 text-sm"><CalendarClock className="mt-0.5 h-4 w-4 shrink-0 text-primary" /> Follow-up: {plan.follow_up}</p>
      )}
      {plan.disclaimer && <p className="mt-4 text-xs text-muted-foreground">{plan.disclaimer} Take medicines only as your doctor approved.</p>}
    </div>
  );
}
