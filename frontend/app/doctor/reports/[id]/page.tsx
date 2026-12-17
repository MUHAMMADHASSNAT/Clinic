"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { toast } from "sonner";
import {
  AlertTriangle, ArrowLeft, Bot, Check, CheckCircle2, ClipboardList, FlaskConical, History, Loader2, MessageSquareText,
  PencilLine, Save, Shuffle, Sparkles, Stethoscope, ThumbsDown, X,
} from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Disclaimer } from "@/components/shared/disclaimer";
import { SpecialtyBadge, StatusBadge, UrgencyBadge } from "@/components/shared/badges";
import { PageTransition } from "@/components/shared/page-transition";
import { FilePreview } from "@/components/doctor/file-preview";
import {
  AgentTrace, ConditionsCard, MedicinesCard, RerouteButton, ReviewerCard, RoutingCard, SourcesCard,
} from "@/components/doctor/multi-agent-panel";
import { api } from "@/lib/api";
import type { ReportDetail, Urgency } from "@/lib/types";
import { cn, formatDate, initials } from "@/lib/utils";

const KIND_LABEL: Record<string, { label: string; icon: typeof Bot; tone: string }> = {
  ai_initial: { label: "AI preliminary report", icon: Bot, tone: "bg-teal-500" },
  ai_lab_update: { label: "AI updated after test", icon: FlaskConical, tone: "bg-sky-500" },
  edited: { label: "Edited by doctor", icon: PencilLine, tone: "bg-indigo-500" },
  approved: { label: "Approved", icon: CheckCircle2, tone: "bg-emerald-500" },
  rejected: { label: "Disapproved", icon: ThumbsDown, tone: "bg-rose-500" },
  rerouted: { label: "Re-routed to another specialist", icon: Shuffle, tone: "bg-sky-600" },
};

const STAGE_LABEL: Record<string, string> = { base: "Clinic questions", triage: "Codi's follow-up questions", specialist: "Specialist questions" };

export default function ReportDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [r, setR] = useState<ReportDetail | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [form, setForm] = useState({ diagnosis: "", recommended_action: "", doctor_notes: "", urgency: "low" as Urgency });
  const [rejectNote, setRejectNote] = useState("");

  const load = useCallback(() => api.report(id).then((d) => {
    setR(d);
    setForm({ diagnosis: d.diagnosis, recommended_action: d.recommended_action, doctor_notes: d.doctor_notes ?? "", urgency: d.urgency });
  }).catch((e) => { if (e.status === 404) setNotFound(true); else toast.error(e.message); }), [id]);

  useEffect(() => { load(); }, [load]);

  // keep polling while the AI is still working on this session
  useEffect(() => {
    if (!r || !["processing", "reprocessing"].includes(r.session_status ?? "")) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [r, load]);

  async function run(kind: "approve" | "reject" | "save") {
    if (!r) return;
    setBusy(kind);
    try {
      if (kind === "approve") {
        await api.approve(r.id, form.doctor_notes || undefined);
        toast.success("Report approved", { description: `${r.patient_name} can now see the approved report.` });
      } else if (kind === "reject") {
        await api.reject(r.id, rejectNote || undefined);
        toast.success("Report disapproved", { description: "Your note has been saved." });
        setRejectNote("");
      } else {
        const changes: Record<string, string> = {};
        if (form.diagnosis !== r.diagnosis) changes.diagnosis = form.diagnosis;
        if (form.recommended_action !== r.recommended_action) changes.recommended_action = form.recommended_action;
        if (form.urgency !== r.urgency) changes.urgency = form.urgency;
        if (form.doctor_notes !== (r.doctor_notes ?? "")) changes.doctor_notes = form.doctor_notes;
        if (Object.keys(changes).length === 0) { toast.info("No changes to save"); setBusy(null); return; }
        await api.editReport(r.id, changes);
        toast.success("Changes saved", { description: "A new version was added to the history." });
        setEditing(false);
      }
      await load();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(null);
    }
  }

  if (notFound) {
    return (
      <div className="py-20 text-center">
        <p className="text-lg font-semibold">Report not found</p>
        <Button asChild variant="link"><Link href="/doctor/reports">Back to reports</Link></Button>
      </div>
    );
  }
  if (!r) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-20 w-full" /><Skeleton className="h-32 w-full" />
        <div className="grid gap-4 lg:grid-cols-3"><Skeleton className="h-80 lg:col-span-2" /><Skeleton className="h-80" /></div>
      </div>
    );
  }

  const working = ["processing", "reprocessing"].includes(r.session_status ?? "");

  return (
    <PageTransition className="space-y-6">
      <Link href="/doctor/reports" className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="h-4 w-4" /> All reports</Link>

      <Disclaimer big />

      {/* header */}
      <div className="flex flex-col gap-4 rounded-2xl border bg-card p-5 shadow-soft md:flex-row md:items-center">
        <Avatar className="h-14 w-14"><AvatarFallback className="text-lg">{initials(r.patient_name)}</AvatarFallback></Avatar>
        <div className="flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-bold">{r.patient_name}</h2>
            <StatusBadge status={r.status} />
            <UrgencyBadge urgency={r.urgency} />
            {r.specialty_name && <SpecialtyBadge name={r.specialty_name} />}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            {r.patient?.email} · Submitted {formatDate(r.created_at)} · Version {r.version}
            {r.reviewed_by_name && ` · Last reviewed by ${r.reviewed_by_name}`}
          </p>
        </div>
        <div className="grid w-full grid-cols-2 gap-2 md:flex md:w-auto">
          {r.multi_agent && <RerouteButton r={r} onDone={load} disabled={working || !!busy} />}
          <Button variant="outline" onClick={() => setEditing((e) => !e)} disabled={working}>
            {editing ? <><X /> Cancel edit</> : <><PencilLine /> Edit</>}
          </Button>
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="outline" className="border-rose-200 text-rose-600 hover:bg-rose-50 hover:text-rose-700 dark:border-rose-900 dark:hover:bg-rose-950" disabled={working || !!busy}>
                <ThumbsDown /> Disapprove
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Disapprove this report?</AlertDialogTitle>
                <AlertDialogDescription>The AI assessment will be marked as not accepted. Add a short note explaining why (recommended).</AlertDialogDescription>
              </AlertDialogHeader>
              <div className="space-y-2">
                <Label htmlFor="reject-note">Reason</Label>
                <Textarea id="reject-note" value={rejectNote} onChange={(e) => setRejectNote(e.target.value)} placeholder="e.g. Needs an in-person examination" />
              </div>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction onClick={() => run("reject")}>Disapprove</AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
          <Button variant="success" size="lg" className="order-first col-span-2 md:order-none md:col-span-1 md:h-10 md:px-4 md:text-sm" onClick={() => run("approve")} disabled={working || !!busy}>
            {busy === "approve" ? <Loader2 className="animate-spin" /> : <Check />} Approve
          </Button>
        </div>
      </div>

      {working && (
        <div className="flex items-center gap-3 rounded-2xl border border-sky-200 bg-sky-50 p-4 text-sky-800 dark:border-sky-900 dark:bg-sky-950/40 dark:text-sky-200">
          <Loader2 className="h-5 w-5 animate-spin" /> The AI is updating this report. It will refresh automatically.
        </div>
      )}
      {r.urgency === "emergency" && (
        <div className="flex items-start gap-3 rounded-2xl border border-red-300 bg-red-50 p-4 text-red-800 dark:border-red-900 dark:bg-red-950/50 dark:text-red-200">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
          <div>
            <p className="font-semibold">Emergency warning signs detected</p>
            <p className="text-sm">{r.red_flags?.length ? `Red flags: ${r.red_flags.join(", ")}. ` : ""}The patient was advised to seek emergency care immediately. Please contact them.</p>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          {r.multi_agent && <RoutingCard r={r} />}
          {/* AI summary */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><Sparkles className="h-5 w-5 text-primary" /> AI symptom summary</CardTitle>
              <CardDescription>By the Intake Analyst agent · {r.ai_mode}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="leading-relaxed">{r.symptoms_summary}</p>
              {!r.multi_agent && !!r.possible_conditions?.length && (
                <div>
                  <p className="mb-2 text-sm font-semibold">Possible conditions</p>
                  <ul className="grid gap-2 sm:grid-cols-2">
                    {r.possible_conditions.map((c) => (
                      <li key={c.name} className="rounded-xl border bg-secondary/40 p-3">
                        <div className="flex items-start justify-between gap-2">
                          <p className="text-sm font-medium">{c.name}</p>
                          <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold capitalize",
                            c.likelihood === "high" ? "bg-orange-100 text-orange-700 dark:bg-orange-950 dark:text-orange-300"
                              : c.likelihood === "moderate" ? "bg-yellow-100 text-yellow-800 dark:bg-yellow-950 dark:text-yellow-300"
                              : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300")}>{c.likelihood}</span>
                        </div>
                        {c.rationale && <p className="mt-1 text-xs text-muted-foreground">{c.rationale}</p>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </CardContent>
          </Card>

          {r.multi_agent && <ConditionsCard r={r} />}
          {r.multi_agent && <MedicinesCard r={r} onChange={load} locked={working} />}
          {r.multi_agent && <ReviewerCard r={r} />}

          {/* Diagnosis + action (editable) */}
          <Card className={cn(editing && "ring-2 ring-primary/40")}>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><Stethoscope className="h-5 w-5 text-primary" /> Preliminary diagnosis & recommended action</CardTitle>
              <CardDescription>{editing ? "Edit the text below, then save. Saving creates a new version." : "By the Diagnosis Assistant agent"}</CardDescription>
            </CardHeader>
            <CardContent>
              <AnimatePresence mode="wait" initial={false}>
                {editing ? (
                  <motion.div key="edit" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="space-y-4">
                    <div className="space-y-2">
                      <Label htmlFor="diagnosis">Diagnosis</Label>
                      <Textarea id="diagnosis" rows={4} value={form.diagnosis} onChange={(e) => setForm({ ...form, diagnosis: e.target.value })} />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="action">Recommended action</Label>
                      <Textarea id="action" rows={4} value={form.recommended_action} onChange={(e) => setForm({ ...form, recommended_action: e.target.value })} />
                    </div>
                    <div className="grid gap-4 sm:grid-cols-3">
                      <div className="space-y-2">
                        <Label htmlFor="urgency">Urgency</Label>
                        <select id="urgency" value={form.urgency} onChange={(e) => setForm({ ...form, urgency: e.target.value as Urgency })}
                          className="h-11 w-full rounded-xl border border-input bg-card px-3 text-sm focus-visible:ring-2 focus-visible:ring-ring">
                          {["low", "medium", "high", "emergency"].map((u) => <option key={u} value={u}>{u[0]!.toUpperCase() + u.slice(1)}</option>)}
                        </select>
                      </div>
                      <div className="space-y-2 sm:col-span-2">
                        <Label htmlFor="notes">Doctor notes</Label>
                        <Textarea id="notes" rows={2} value={form.doctor_notes} onChange={(e) => setForm({ ...form, doctor_notes: e.target.value })} placeholder="Notes for the record and the patient" />
                      </div>
                    </div>
                    <div className="flex justify-end gap-2">
                      <Button variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
                      <Button onClick={() => run("save")} disabled={busy === "save" || form.diagnosis.trim().length < 3 || form.recommended_action.trim().length < 3}>
                        {busy === "save" ? <Loader2 className="animate-spin" /> : <Save />} Save changes
                      </Button>
                    </div>
                  </motion.div>
                ) : (
                  <motion.div key="view" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="space-y-4">
                    <div className="rounded-xl bg-secondary/50 p-4">
                      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Diagnosis</p>
                      <p className="mt-1 leading-relaxed">{r.diagnosis}</p>
                    </div>
                    <div className={cn("rounded-xl p-4", r.urgency === "emergency" ? "bg-red-50 dark:bg-red-950/40" : "bg-teal-50/70 dark:bg-teal-950/30")}>
                      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Recommended action</p>
                      <p className="mt-1 leading-relaxed">{r.recommended_action}</p>
                    </div>
                    {r.test_required && (
                      <div className="flex items-start gap-3 rounded-xl border p-4">
                        <FlaskConical className="mt-0.5 h-5 w-5 text-sky-600" />
                        <div>
                          <p className="font-medium">Test requested: {r.test_name}</p>
                          {r.test_reason && <p className="text-sm text-muted-foreground">{r.test_reason}</p>}
                        </div>
                      </div>
                    )}
                    {r.doctor_notes && (
                      <div className="rounded-xl border border-indigo-200 bg-indigo-50/60 p-4 dark:border-indigo-900 dark:bg-indigo-950/30">
                        <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700 dark:text-indigo-300">Doctor notes</p>
                        <p className="mt-1">{r.doctor_notes}</p>
                      </div>
                    )}
                    {r.status === "pending" && (
                      <div className="space-y-2">
                        <Label htmlFor="approve-notes">Note to add when approving (optional)</Label>
                        <Textarea id="approve-notes" rows={2} value={form.doctor_notes} onChange={(e) => setForm({ ...form, doctor_notes: e.target.value })} />
                      </div>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
            </CardContent>
          </Card>

          {/* test report */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><FlaskConical className="h-5 w-5 text-primary" /> Test report</CardTitle>
              <CardDescription>{r.uploads.length ? "Uploaded by the patient and analysed by the Lab Report Analyst agent" : r.test_required ? "Waiting for the patient to upload the test report" : "No test was needed"}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {r.lab_analysis && (
                <div className="rounded-xl bg-sky-50/70 p-4 dark:bg-sky-950/30">
                  <p className="text-sm font-semibold">Lab analysis</p>
                  <ul className="mt-2 space-y-1.5">
                    {r.lab_analysis.key_findings.map((f) => (
                      <li key={f} className="flex items-start gap-2 text-sm">
                        <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", /high|low/i.test(f) ? "bg-orange-500" : "bg-emerald-500")} aria-hidden />
                        {f}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {r.uploads.map((u) => <FilePreview key={u.id} upload={u} />)}
              {!r.uploads.length && <p className="text-sm text-muted-foreground">Nothing uploaded.</p>}
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          {/* Transcript */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><MessageSquareText className="h-5 w-5 text-primary" /> Q&A transcript</CardTitle>
              <CardDescription>{r.answers.length} answers recorded by Codi</CardDescription>
            </CardHeader>
            <CardContent>
              <ol className="space-y-4">
                {r.answers.map((a, i) => (
                  <li key={a.id} className="space-y-1.5">
                    {r.multi_agent && (i === 0 || (r.answers[i - 1]!.stage ?? "base") !== (a.stage ?? "base")) && (
                      <p className="pt-1 text-xs font-semibold uppercase tracking-wide text-primary">
                        {a.stage === "specialist" && r.specialty_name ? `${r.specialty_name} Assistant` : STAGE_LABEL[a.stage ?? "base"]}
                      </p>
                    )}
                    <div className="flex gap-2">
                      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-primary/10 text-xs font-bold text-primary">{i + 1}</span>
                      <p className="text-sm font-medium">{a.question_text}</p>
                    </div>
                    <p className="ml-8 rounded-xl rounded-tl-sm bg-secondary px-3 py-2 text-sm">
                      {a.answer_text}
                      {a.unclear && (
                        <span className="ml-2 inline-flex rounded-full bg-amber-100 px-2 py-0.5 align-middle text-[11px] font-semibold text-amber-900 dark:bg-amber-950 dark:text-amber-200"
                          title="Codi asked again and the answer was still unclear">unclear</span>
                      )}
                    </p>
                  </li>
                ))}
                {!r.answers.length && <p className="text-sm text-muted-foreground">No answers.</p>}
              </ol>
            </CardContent>
          </Card>

          {r.multi_agent && <SourcesCard r={r} />}
          {r.multi_agent && <AgentTrace sessionId={r.session_id} version={r.version} />}

          {/* History */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><History className="h-5 w-5 text-primary" /> Version history</CardTitle>
            </CardHeader>
            <CardContent>
              <ol className="relative space-y-5 border-l-2 border-dashed border-border pl-6">
                {[...(r.history ?? [])].reverse().map((h, i) => {
                  const meta = KIND_LABEL[h.kind] ?? { label: h.kind, icon: ClipboardList, tone: "bg-slate-500" };
                  return (
                    <li key={i} className="relative">
                      <span className={cn("absolute -left-[35px] grid h-6 w-6 place-items-center rounded-full text-white ring-4 ring-card", meta.tone)}>
                        <meta.icon className="h-3.5 w-3.5" />
                      </span>
                      <p className="text-sm font-semibold">{meta.label} <span className="font-normal text-muted-foreground">· v{h.version}</span></p>
                      <p className="text-xs text-muted-foreground">{h.by} · {formatDate(h.at)}</p>
                      {h.note && <p className="mt-1 text-xs italic text-muted-foreground">{h.note}</p>}
                      <details className="mt-1.5 text-xs">
                        <summary className="cursor-pointer text-primary">Show content</summary>
                        <div className="mt-1.5 space-y-1 rounded-lg bg-secondary/60 p-2">
                          <p><span className="font-semibold">Diagnosis:</span> {h.diagnosis}</p>
                          <p><span className="font-semibold">Action:</span> {h.recommended_action}</p>
                          <p><span className="font-semibold">Urgency:</span> {h.urgency}</p>
                        </div>
                      </details>
                    </li>
                  );
                })}
              </ol>
            </CardContent>
          </Card>
        </div>
      </div>
    </PageTransition>
  );
}
