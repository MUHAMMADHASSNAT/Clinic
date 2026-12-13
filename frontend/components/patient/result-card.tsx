"use client";
import { motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Clock, FlaskConical, HeartPulse, Phone, Stethoscope } from "lucide-react";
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
