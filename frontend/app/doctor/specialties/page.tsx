"use client";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { BookOpen, Loader2, PencilLine, Plus, Save, ShieldAlert, Stethoscope, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { EmptyState } from "@/components/shared/empty-state";
import { PageTransition } from "@/components/shared/page-transition";
import { useFeatures } from "@/hooks/use-features";
import { api } from "@/lib/api";
import type { Specialty } from "@/lib/types";
import { cn } from "@/lib/utils";

type Form = { key: string; name: string; description: string; trigger_keywords: string; system_prompt: string;
  follow_up_guidelines: string; follow_up_questions: string; default_tests: string };

const toForm = (s?: Specialty): Form => ({
  key: s?.key ?? "", name: s?.name ?? "", description: s?.description ?? "",
  trigger_keywords: (s?.trigger_keywords ?? []).join(", "), system_prompt: s?.system_prompt ?? "",
  follow_up_guidelines: s?.follow_up_guidelines ?? "", follow_up_questions: (s?.follow_up_questions ?? []).join("\n"),
  default_tests: (s?.default_tests ?? []).join(", "),
});
const fromForm = (f: Form) => ({
  name: f.name.trim(), description: f.description.trim(), system_prompt: f.system_prompt.trim(),
  follow_up_guidelines: f.follow_up_guidelines.trim(),
  trigger_keywords: f.trigger_keywords.split(",").map((x) => x.trim().toLowerCase()).filter(Boolean),
  follow_up_questions: f.follow_up_questions.split("\n").map((x) => x.trim()).filter(Boolean).slice(0, 12),
  default_tests: f.default_tests.split(",").map((x) => x.trim()).filter(Boolean),
});

function SpecialtyDialog({ spec, onSaved }: { spec?: Specialty; onSaved: () => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [f, setF] = useState<Form>(toForm(spec));
  const [busy, setBusy] = useState(false);
  const isNew = !spec;
  useEffect(() => { if (open) setF(toForm(spec)); }, [open, spec]);

  async function save() {
    setBusy(true);
    try {
      if (isNew) await api.createSpecialty({ key: f.key.trim().toLowerCase(), ...fromForm(f), enabled: true });
      else await api.updateSpecialty(spec.key, fromForm(f));
      toast.success(isNew ? "Specialist added" : "Specialist updated");
      setOpen(false);
      await onSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  const field = (k: keyof Form, label: string, opts: { area?: number; hint?: string; disabled?: boolean } = {}) => (
    <div className="space-y-1.5">
      <Label htmlFor={`sp-${k}`}>{label}</Label>
      {opts.area
        ? <Textarea id={`sp-${k}`} rows={opts.area} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
        : <Input id={`sp-${k}`} value={f[k]} disabled={opts.disabled} onChange={(e) => setF({ ...f, [k]: e.target.value })} />}
      {opts.hint && <p className="text-xs text-muted-foreground">{opts.hint}</p>}
    </div>
  );

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {isNew ? <Button><Plus /> Add specialist</Button> : <Button size="sm" variant="outline"><PencilLine /> Edit</Button>}
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{isNew ? "Add a specialist" : `Edit ${spec.name}`}</DialogTitle>
          <DialogDescription>No code change needed. Add reference notes for it on the Knowledge Base page.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          <div className="grid gap-3 sm:grid-cols-2">
            {field("key", "Key", { disabled: !isNew, hint: "Lowercase letters, numbers, underscores" })}
            {field("name", "Name (e.g. Nephrologist)")}
          </div>
          {field("description", "Description")}
          {field("trigger_keywords", "Trigger keywords", { hint: "Comma separated words that route a complaint here" })}
          {field("system_prompt", "System prompt", { area: 4 })}
          {field("follow_up_guidelines", "Follow-up guidelines", { area: 2 })}
          {field("follow_up_questions", "Follow-up questions", { area: 6, hint: "One per line. The assistant asks 4-6 of them, one at a time." })}
          {field("default_tests", "Default tests", { hint: "Comma separated" })}
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button onClick={save} disabled={busy || f.name.trim().length < 2 || (isNew && !/^[a-z0-9_]{2,40}$/.test(f.key.trim().toLowerCase()))}>
            {busy ? <Loader2 className="animate-spin" /> : <Save />} Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function SpecialtiesPage() {
  const { multiAgent, loaded } = useFeatures();
  const [specs, setSpecs] = useState<Specialty[] | null>(null);
  const load = useCallback(async () => { setSpecs(await api.specialties()); }, []);
  useEffect(() => { if (multiAgent) load().catch((e) => toast.error(e.message)); }, [multiAgent, load]);

  async function toggle(s: Specialty, enabled: boolean) {
    setSpecs((list) => list?.map((x) => (x.key === s.key ? { ...x, enabled } : x)) ?? null);
    try {
      await api.updateSpecialty(s.key, { enabled });
      toast.success(`${s.name} ${enabled ? "enabled" : "disabled"}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not update");
      await load();
    }
  }

  if (loaded && !multiAgent) {
    return <EmptyState icon={Stethoscope} title="Specialist agents are off" description="Set MULTI_AGENT_ENABLED=true on the backend to configure specialist assistants." />;
  }

  return (
    <PageTransition className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Specialties</h2>
          <p className="text-muted-foreground">Codi routes each patient to one of these assistants. Disabled ones are skipped; General Physician is the fallback.</p>
        </div>
        <SpecialtyDialog onSaved={load} />
      </div>

      {!specs ? (
        <div className="grid gap-4 md:grid-cols-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-44" />)}</div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {specs.map((s) => (
            <Card key={s.key} className={cn(!s.enabled && "opacity-60")}>
              <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
                <div className="min-w-0">
                  <CardTitle className="flex items-center gap-2 text-lg"><Stethoscope className="h-5 w-5 text-primary" /> {s.name}</CardTitle>
                  <CardDescription className="mt-1">{s.description}</CardDescription>
                </div>
                <Switch checked={s.enabled} disabled={s.key === "general"} onCheckedChange={(v) => toggle(s, v)} aria-label={`${s.enabled ? "Disable" : "Enable"} ${s.name}`} />
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-wrap gap-1.5">
                  {s.trigger_keywords.slice(0, 10).map((k) => <span key={k} className="rounded-full bg-secondary px-2 py-0.5 text-[11px] text-muted-foreground">{k}</span>)}
                  {s.trigger_keywords.length > 10 && <span className="text-[11px] text-muted-foreground">+{s.trigger_keywords.length - 10} more</span>}
                </div>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
                  <span>{s.follow_up_questions.length} follow-up questions</span>
                  <span className="inline-flex items-center gap-1"><BookOpen className="h-3.5 w-3.5" /> {s.knowledge_docs ?? 0} documents</span>
                  {s.age_rule && <span>Patients under {s.age_rule.max_age + 1}</span>}
                  {s.crisis_safety && <span className="inline-flex items-center gap-1 text-rose-600"><ShieldAlert className="h-3.5 w-3.5" /> Crisis safety</span>}
                </div>
                <div className="flex gap-2">
                  <SpecialtyDialog spec={s} onSaved={load} />
                  {s.key !== "general" && (
                    <AlertDialog>
                      <AlertDialogTrigger asChild><Button size="sm" variant="ghost" className="text-rose-600"><Trash2 /> Delete</Button></AlertDialogTrigger>
                      <AlertDialogContent>
                        <AlertDialogHeader>
                          <AlertDialogTitle>Delete {s.name}?</AlertDialogTitle>
                          <AlertDialogDescription>Patients will no longer be routed here. Existing reports keep their specialty. Disabling is usually enough.</AlertDialogDescription>
                        </AlertDialogHeader>
                        <AlertDialogFooter>
                          <AlertDialogCancel>Cancel</AlertDialogCancel>
                          <AlertDialogAction onClick={async () => {
                            try { await api.deleteSpecialty(s.key); toast.success(`${s.name} deleted`); await load(); }
                            catch (e) { toast.error(e instanceof Error ? e.message : "Delete failed"); }
                          }}>Delete</AlertDialogAction>
                        </AlertDialogFooter>
                      </AlertDialogContent>
                    </AlertDialog>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </PageTransition>
  );
}
