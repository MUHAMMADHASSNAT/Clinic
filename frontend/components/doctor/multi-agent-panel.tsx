"use client";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import {
  AlertTriangle, BookOpen, Bot, Check, CheckCircle2, ClipboardCheck, GitBranch, Loader2, PencilLine, Pill, Route,
  ShieldCheck, Shuffle, Stethoscope, Timer, X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import { SpecialtyBadge } from "@/components/shared/badges";
import { api } from "@/lib/api";
import type { AgentLog, Medicine, MedicineStatus, ReportDetail, Specialty } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";

const MED_STATUS: Record<MedicineStatus, { label: string; cls: string }> = {
  pending: { label: "Pending", cls: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300" },
  approved: { label: "Approved", cls: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300" },
  rejected: { label: "Rejected", cls: "bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300" },
  modified: { label: "Modified", cls: "bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300" },
};

const pct = (n: number) => `${Math.round(n * 100)}%`;

/** Routing summary shown under the report header. */
export function RoutingCard({ r }: { r: ReportDetail }) {
  const routing = r.routing;
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2"><Route className="h-5 w-5 text-primary" /> Triage & routing</CardTitle>
        <CardDescription>Master Triage Agent (Codi) · {routing?.mode ?? r.ai_mode}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          {r.specialty_name && <SpecialtyBadge name={`${r.specialty_name} (primary)`} />}
          {(r.secondary_specialties ?? []).map((s) => (
            <span key={s} className="rounded-full bg-secondary px-2 py-0.5 text-[11px] font-semibold capitalize text-muted-foreground">{s}</span>
          ))}
          {routing && <span className="text-xs text-muted-foreground">Confidence {pct(routing.confidence)}</span>}
        </div>
        {routing?.routing_reason && <p className="text-sm leading-relaxed">{routing.routing_reason}</p>}
        {r.needs_manual_review && (
          <p className="flex items-start gap-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> The specialist output could not be validated, so the General Physician fallback was used. Please review manually.
          </p>
        )}
        {r.follow_up_timeline && <p className="flex items-center gap-2 text-sm"><Timer className="h-4 w-4 text-primary" /> Follow-up: {r.follow_up_timeline}</p>}
      </CardContent>
    </Card>
  );
}

export function ConditionsCard({ r }: { r: ReportDetail }) {
  const conditions = r.possible_conditions ?? [];
  if (!conditions.length) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Stethoscope className="h-5 w-5 text-primary" /> Possible conditions</CardTitle>
        <CardDescription>Preliminary / AI-generated, for doctor review only · model-estimated likelihood</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="space-y-4">
          {conditions.map((c) => {
            const v = typeof c.likelihood === "number" ? c.likelihood : c.likelihood === "high" ? 0.7 : c.likelihood === "moderate" ? 0.45 : 0.2;
            return (
              <li key={`${c.specialty}-${c.name}`}>
                <div className="flex items-baseline justify-between gap-3">
                  <p className="text-sm font-medium">{c.name}</p>
                  <span className="shrink-0 text-sm font-semibold tabular-nums">{pct(v)}</span>
                </div>
                <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-secondary" role="meter" aria-valuenow={Math.round(v * 100)} aria-valuemin={0} aria-valuemax={100} aria-label={`${c.name} likelihood`}>
                  <div className="h-full rounded-full bg-primary" style={{ width: pct(v) }} />
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {c.specialty_name && <span className="font-medium">{c.specialty_name} · </span>}{c.reasoning || c.rationale}
                </p>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}

function MedicineEditDialog({ m, onSave }: { m: Medicine; onSave: (d: { dose_range: string; frequency: string; duration: string; doctor_note: string }) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ dose_range: m.dose_range, frequency: m.frequency, duration: m.duration, doctor_note: m.doctor_note ?? "" });
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button size="sm" variant="outline"><PencilLine /> Edit</Button></DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edit {m.generic_name}</DialogTitle>
          <DialogDescription>Your changes mark this medicine as modified and approved by you.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          {(["dose_range", "frequency", "duration"] as const).map((k) => (
            <div key={k} className="space-y-1.5">
              <Label htmlFor={`med-${k}`}>{k === "dose_range" ? "Dose" : k[0]!.toUpperCase() + k.slice(1)}</Label>
              <Input id={`med-${k}`} value={form[k]} maxLength={200} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
            </div>
          ))}
          <div className="space-y-1.5">
            <Label htmlFor="med-note">Note for the patient (optional)</Label>
            <Textarea id="med-note" rows={2} value={form.doctor_note} maxLength={1000} onChange={(e) => setForm({ ...form, doctor_note: e.target.value })} />
          </div>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button disabled={busy} onClick={async () => { setBusy(true); try { await onSave(form); setOpen(false); } finally { setBusy(false); } }}>
            {busy ? <Loader2 className="animate-spin" /> : <Check />} Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function MedicinesCard({ r, onChange, locked }: { r: ReportDetail; onChange: () => Promise<unknown>; locked: boolean }) {
  const meds = r.suggested_medicines ?? [];
  const [busy, setBusy] = useState<string | null>(null);

  async function act(i: number, action: "approve" | "reject") {
    setBusy(`${action}-${i}`);
    try {
      await api.medicineAction(r.id, i, action);
      toast.success(action === "approve" ? "Medicine approved" : "Medicine rejected");
      await onChange();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Pill className="h-5 w-5 text-primary" /> Suggested medicines</CardTitle>
        <CardDescription>
          Checked against allergies, age, pregnancy and current medicines. The patient sees only medicines you approve
          {r.visible_to_patient ? " (plan is visible to the patient)." : ". Approving the report approves every medicine you have not rejected."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {!meds.length && <p className="text-sm text-muted-foreground">No medicines suggested{r.urgency === "emergency" ? " — emergency care comes first." : "."}</p>}
        {meds.map((m, i) => {
          const st = MED_STATUS[m.status] ?? MED_STATUS.pending;
          return (
            <div key={`${m.generic_name}-${i}`} className={cn("rounded-xl border p-4", m.status === "rejected" && "opacity-60")}>
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-semibold">{m.generic_name}</p>
                    <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-semibold", st.cls)}>{st.label}</span>
                    {m.specialty && <span className="text-xs capitalize text-muted-foreground">{m.specialty}</span>}
                  </div>
                  {!!m.brand_examples?.length && <p className="text-xs text-muted-foreground">e.g. {m.brand_examples.join(", ")}</p>}
                  <dl className="mt-2 grid grid-cols-[auto,1fr] gap-x-3 gap-y-0.5 text-sm">
                    <dt className="text-muted-foreground">Dose</dt><dd>{m.dose_range}</dd>
                    <dt className="text-muted-foreground">How often</dt><dd>{m.frequency}</dd>
                    {m.duration && <><dt className="text-muted-foreground">Duration</dt><dd>{m.duration}</dd></>}
                    {m.purpose && <><dt className="text-muted-foreground">Purpose</dt><dd>{m.purpose}</dd></>}
                  </dl>
                  {!!m.warnings?.length && (
                    <ul className="mt-2 space-y-0.5 text-xs text-amber-800 dark:text-amber-300">
                      {m.warnings.map((w) => <li key={w} className="flex gap-1.5"><AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" /> {w}</li>)}
                    </ul>
                  )}
                  <p className="mt-2 flex items-center gap-1.5 text-[11px] text-muted-foreground">
                    <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" /> Checked: {m.contraindications_checked.join(", ")}
                  </p>
                  {m.doctor_note && <p className="mt-2 rounded-lg bg-secondary p-2 text-xs"><span className="font-semibold">Note:</span> {m.doctor_note}</p>}
                </div>
                <div className="flex shrink-0 gap-2">
                  <Button size="sm" variant="success" disabled={locked || !!busy || m.status === "approved"} onClick={() => act(i, "approve")}>
                    {busy === `approve-${i}` ? <Loader2 className="animate-spin" /> : <Check />} Approve
                  </Button>
                  <Button size="sm" variant="outline" className="text-rose-600" disabled={locked || !!busy || m.status === "rejected"} onClick={() => act(i, "reject")}>
                    {busy === `reject-${i}` ? <Loader2 className="animate-spin" /> : <X />} Reject
                  </Button>
                  {!locked && (
                    <MedicineEditDialog m={m} onSave={async (d) => {
                      await api.modifyMedicine(r.id, i, d);
                      toast.success("Medicine updated");
                      await onChange();
                    }} />
                  )}
                </div>
              </div>
            </div>
          );
        })}
        {!!r.conflicts?.length && (
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3 dark:border-amber-900 dark:bg-amber-950/30">
            <p className="text-sm font-semibold text-amber-900 dark:text-amber-200">Conflicts found (not suggested)</p>
            <ul className="mt-1 space-y-0.5 text-xs text-amber-900 dark:text-amber-200">{r.conflicts.map((c) => <li key={c}>• {c}</li>)}</ul>
          </div>
        )}
        {(!!r.non_drug_advice?.length || !!r.tests_recommended?.length) && (
          <div className="grid gap-3 sm:grid-cols-2">
            {!!r.non_drug_advice?.length && (
              <div className="rounded-xl bg-teal-50/70 p-3 dark:bg-teal-950/30">
                <p className="text-sm font-semibold">Non-drug advice</p>
                <ul className="mt-1 space-y-0.5 text-sm">{r.non_drug_advice.map((a) => <li key={a}>• {a}</li>)}</ul>
              </div>
            )}
            {!!r.tests_recommended?.length && (
              <div className="rounded-xl bg-sky-50/70 p-3 dark:bg-sky-950/30">
                <p className="text-sm font-semibold">Tests recommended</p>
                <ul className="mt-1 space-y-0.5 text-sm">{r.tests_recommended.map((t) => <li key={t}>• {t}</li>)}</ul>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function ReviewerCard({ r }: { r: ReportDetail }) {
  const notes = r.reviewer_notes ?? [];
  if (!notes.length) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><ClipboardCheck className="h-5 w-5 text-primary" /> Safety reviewer notes</CardTitle>
        <CardDescription>Allergy, age, pregnancy, interaction, red-flag and formulary checks</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {notes.map((n) => (
          <div key={n.specialty} className="rounded-xl border p-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-semibold capitalize">{n.specialty}</span>
              {n.final.approved_for_doctor
                ? <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"><CheckCircle2 className="h-3 w-3" /> Passed{n.revised ? " after revision" : ""}</span>
                : <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800 dark:bg-amber-950 dark:text-amber-300"><AlertTriangle className="h-3 w-3" /> Issues remain</span>}
            </div>
            {!!n.first_pass.issues.length && (
              <>
                <p className="mt-2 text-xs font-semibold text-muted-foreground">Issues found on first review</p>
                <ul className="mt-0.5 space-y-0.5 text-xs">{n.first_pass.issues.map((i) => <li key={i}>• {i}</li>)}</ul>
              </>
            )}
            {!!n.corrections_applied.length && (
              <>
                <p className="mt-2 text-xs font-semibold text-muted-foreground">Corrections applied</p>
                <ul className="mt-0.5 space-y-0.5 text-xs">{n.corrections_applied.map((i) => <li key={i}>• {i}</li>)}</ul>
              </>
            )}
            {!!n.final.issues.length && (
              <ul className="mt-2 space-y-0.5 text-xs text-amber-800 dark:text-amber-300">{n.final.issues.map((i) => <li key={i}>• {i}</li>)}</ul>
            )}
            {!n.first_pass.issues.length && <p className="mt-1 text-xs text-muted-foreground">No issues found.</p>}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

export function SourcesCard({ r }: { r: ReportDetail }) {
  if (!r.sources_used?.length) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><BookOpen className="h-5 w-5 text-primary" /> Sources used</CardTitle>
        <CardDescription>Retrieved from each specialist&apos;s own knowledge base</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="space-y-1.5 text-sm">{r.sources_used.map((s) => <li key={s} className="flex gap-2"><BookOpen className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" /> {s}</li>)}</ul>
      </CardContent>
    </Card>
  );
}

function describe(log: AgentLog): string {
  const d = log.detail as Record<string, unknown>;
  switch (log.action) {
    case "routing": return `Routed to ${d.primary} (${d.urgency}, confidence ${pct(Number(d.confidence ?? 0))})`;
    case "emergency": return `Emergency red flags: ${(d.red_flags as string[] | undefined)?.join(", ") ?? ""}`;
    case "assessment": return `${d.conditions} condition(s), ${d.medicines} medicine(s), ${d.rag_hits} knowledge chunk(s) via ${d.rag_method}${d.with_lab ? ", with lab results" : ""}`;
    case "review": return d.approved ? "Approved for doctor" : `${d.issues} issue(s) found`;
    case "revision": return `${d.corrections_applied} correction(s) applied, ${d.remaining_issues} remaining`;
    case "merge": return `Merged ${(d.sections as string[] | undefined)?.join(" + ")} into one report`;
    case "follow-up complete": return `${d.questions} follow-up question(s) asked`;
    case "reroute": return `Re-routed to ${d.to}`;
    default: return log.action;
  }
}

export function AgentTrace({ sessionId, version }: { sessionId: string; version: number }) {
  const [logs, setLogs] = useState<AgentLog[] | null>(null);
  useEffect(() => { api.agentTrace(sessionId).then(setLogs).catch(() => setLogs([])); }, [sessionId, version]);
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><GitBranch className="h-5 w-5 text-primary" /> Agent trace</CardTitle>
        <CardDescription>Every agent step for this check-in (no patient data stored)</CardDescription>
      </CardHeader>
      <CardContent>
        {!logs ? <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" /> : !logs.length ? <p className="text-sm text-muted-foreground">No trace recorded.</p> : (
          <ol className="relative space-y-4 border-l-2 border-dashed border-border pl-6">
            {logs.map((l) => (
              <li key={l.id} className="relative">
                <span className={cn("absolute -left-[33px] grid h-5 w-5 place-items-center rounded-full text-white ring-4 ring-card",
                  l.action === "emergency" ? "bg-red-500" : l.agent.includes("Reviewer") ? "bg-emerald-500" : l.agent.includes("Codi") ? "bg-teal-500" : "bg-sky-500")}>
                  <Bot className="h-3 w-3" />
                </span>
                <p className="text-sm font-semibold">{l.agent}</p>
                <p className="text-xs">{describe(l)}</p>
                <p className="text-[11px] text-muted-foreground">{formatDate(l.at)}{l.duration_ms != null ? ` · ${l.duration_ms} ms` : ""}{l.mode ? ` · ${l.mode}` : ""}</p>
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}

export function RerouteButton({ r, onDone, disabled }: { r: ReportDetail; onDone: () => void; disabled: boolean }) {
  const [open, setOpen] = useState(false);
  const [specs, setSpecs] = useState<Specialty[]>([]);
  const [choice, setChoice] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (open && !specs.length) api.specialties().then((s) => setSpecs(s.filter((x) => x.enabled))).catch(() => {}); }, [open, specs.length]);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button variant="outline" disabled={disabled}><Shuffle /> Re-route</Button></DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Send to another specialist</DialogTitle>
          <DialogDescription>The chosen specialist assistant re-assesses the case and a new version is created.</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="reroute-spec">Specialist</Label>
            <select id="reroute-spec" value={choice} onChange={(e) => setChoice(e.target.value)}
              className="h-11 w-full rounded-xl border border-input bg-card px-3 text-sm focus-visible:ring-2 focus-visible:ring-ring">
              <option value="">Choose…</option>
              {specs.filter((s) => s.key !== r.specialty).map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
            </select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="reroute-reason">Reason (optional)</Label>
            <Textarea id="reroute-reason" rows={2} value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
          </div>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button disabled={!choice || busy} onClick={async () => {
            setBusy(true);
            try {
              await api.reroute(r.id, choice, reason || undefined);
              toast.success("Re-routing", { description: "The new specialist is reviewing the case." });
              setOpen(false);
              onDone();
            } catch (e) {
              toast.error(e instanceof Error ? e.message : "Could not re-route");
            } finally {
              setBusy(false);
            }
          }}>{busy ? <Loader2 className="animate-spin" /> : <Shuffle />} Re-route</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
