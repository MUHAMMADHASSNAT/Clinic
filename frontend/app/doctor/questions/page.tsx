"use client";
import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { toast } from "sonner";
import {
  DndContext, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors, type DragEndEvent,
} from "@dnd-kit/core";
import { SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { Bot, Check, GripVertical, ListChecks, Loader2, Pencil, Plus, Trash2, Volume2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { EmptyState } from "@/components/shared/empty-state";
import { PageTransition } from "@/components/shared/page-transition";
import { api } from "@/lib/api";
import type { Question } from "@/lib/types";
import { cn } from "@/lib/utils";

function Row({ q, index, selected, onSelect, onChange, onDelete }: {
  q: Question; index: number; selected: boolean;
  onSelect: () => void; onChange: (q: Question) => void; onDelete: (id: string) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: q.id });
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(q.text);
  const [textUr, setTextUr] = useState(q.text_ur ?? "");
  const [saving, setSaving] = useState(false);

  async function save(patch: { text?: string; text_ur?: string; active?: boolean }) {
    setSaving(true);
    try {
      const updated = await api.updateQuestion(q.id, patch);
      onChange(updated);
      setEditing(false);
      toast.success(patch.active !== undefined ? (patch.active ? "Question turned on" : "Question turned off") : "Question updated");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not update");
    } finally {
      setSaving(false);
    }
  }

  return (
    <li ref={setNodeRef} style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn("group flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border bg-card p-3 shadow-soft transition-shadow sm:flex-nowrap",
        isDragging && "z-10 shadow-lift ring-2 ring-primary/40", selected && "border-primary/50", !q.active && "opacity-60")}
      onClick={onSelect}>
      <button {...attributes} {...listeners} aria-label={`Drag to reorder question ${index + 1}`}
        className="cursor-grab touch-none rounded-lg p-1.5 text-muted-foreground hover:bg-secondary active:cursor-grabbing">
        <GripVertical className="h-5 w-5" />
      </button>
      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-primary/10 text-sm font-bold text-primary">{index + 1}</span>
      <div className="min-w-0 flex-1 basis-[calc(100%-5.5rem)] sm:basis-auto">
        {editing ? (
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim().length >= 3) save({ text, text_ur: textUr.trim() }); }}>
            <div className="flex flex-1 flex-col gap-1.5">
              <Input autoFocus value={text} onChange={(e) => setText(e.target.value)} aria-label="Question text" maxLength={300} className="h-9" />
              <Input value={textUr} onChange={(e) => setTextUr(e.target.value)} aria-label="Roman Urdu version (optional)" maxLength={300} className="h-9"
                placeholder="Roman Urdu (optional), e.g. Kya aap ko khansi hai?" />
            </div>
            <Button size="icon" className="h-9 w-9 shrink-0" type="submit" disabled={saving || text.trim().length < 3} aria-label="Save">
              {saving ? <Loader2 className="animate-spin" /> : <Check />}
            </Button>
            <Button size="icon" variant="ghost" className="h-9 w-9 shrink-0" type="button" onClick={() => { setText(q.text); setTextUr(q.text_ur ?? ""); setEditing(false); }} aria-label="Cancel"><X /></Button>
          </form>
        ) : (
          <>
            <p className="text-sm font-medium leading-snug">{q.text}</p>
            {q.text_ur && <p className="mt-0.5 text-xs italic text-muted-foreground">{q.text_ur}</p>}
          </>
        )}
      </div>
      {!editing && (
        <div className="ml-auto flex w-full items-center justify-end gap-1 border-t pt-2 sm:w-auto sm:border-0 sm:pt-0">
          <span className="mr-auto text-xs text-muted-foreground sm:hidden">{q.active ? "Codi will ask this" : "Skipped"}</span>
          <Switch checked={q.active} onCheckedChange={(v) => save({ active: v })} aria-label={q.active ? "Turn question off" : "Turn question on"} onClick={(e) => e.stopPropagation()} />
          <Button variant="ghost" size="icon" className="h-9 w-9" onClick={(e) => { e.stopPropagation(); setEditing(true); }} aria-label="Edit question"><Pencil /></Button>
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button variant="ghost" size="icon" className="h-9 w-9 text-muted-foreground hover:text-destructive" aria-label="Delete question" onClick={(e) => e.stopPropagation()}><Trash2 /></Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Delete this question?</AlertDialogTitle>
                <AlertDialogDescription>&ldquo;{q.text}&rdquo; will no longer be asked by Codi. Past answers stay in patient records.</AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction onClick={() => onDelete(q.id)}>Delete</AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      )}
    </li>
  );
}

export default function QuestionsPage() {
  const [items, setItems] = useState<Question[] | null>(null);
  const [newText, setNewText] = useState("");
  const [adding, setAdding] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));

  useEffect(() => { api.questions().then(setItems).catch((e) => { toast.error(e.message); setItems([]); }); }, []);

  const active = useMemo(() => (items ?? []).filter((q) => q.active), [items]);
  const preview = (items ?? []).find((q) => q.id === selectedId && q.active) ?? active[0];
  const previewIndex = preview ? active.findIndex((q) => q.id === preview.id) : -1;

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (newText.trim().length < 3) return;
    setAdding(true);
    try {
      const q = await api.createQuestion(newText.trim());
      setItems((prev) => [...(prev ?? []), q]);
      setSelectedId(q.id);
      setNewText("");
      toast.success("Question added");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not add question");
    } finally {
      setAdding(false);
    }
  }

  async function remove(id: string) {
    const prev = items;
    setItems((p) => p?.filter((q) => q.id !== id) ?? null);
    try {
      await api.deleteQuestion(id);
      toast.success("Question deleted");
    } catch (err) {
      setItems(prev);
      toast.error(err instanceof Error ? err.message : "Could not delete");
    }
  }

  async function onDragEnd(e: DragEndEvent) {
    if (!items || !e.over || e.active.id === e.over.id) return;
    const prev = items;
    const next = arrayMove(items, items.findIndex((q) => q.id === e.active.id), items.findIndex((q) => q.id === e.over!.id));
    setItems(next);
    try {
      await api.reorderQuestions(next.map((q) => q.id));
      toast.success("Order saved");
    } catch (err) {
      setItems(prev);
      toast.error(err instanceof Error ? err.message : "Could not save order");
    }
  }

  function speakPreview() {
    if (!preview || !("speechSynthesis" in window)) return toast.info("Speech is not supported in this browser");
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(preview.text));
  }

  return (
    <PageTransition className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Set questions</h2>
        <p className="text-muted-foreground">Codi asks patients these questions in this order. Drag to reorder; turn off a question to skip it.</p>
      </div>

      <div className="grid gap-6 xl:grid-cols-5">
        <div className="space-y-4 xl:col-span-3">
          <form onSubmit={add} className="flex gap-2 rounded-2xl border bg-card p-3 shadow-soft">
            <Input value={newText} onChange={(e) => setNewText(e.target.value)} placeholder="Type a new question, e.g. Do you have a cough?" aria-label="New question" maxLength={300} />
            <Button type="submit" disabled={adding || newText.trim().length < 3}>{adding ? <Loader2 className="animate-spin" /> : <Plus />} Add</Button>
          </form>

          {!items ? (
            <div className="space-y-3">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-16 w-full" />)}</div>
          ) : items.length === 0 ? (
            <EmptyState icon={ListChecks} title="No questions yet" description="Add your first question above. Patients can't start a check-in until there is at least one active question." />
          ) : (
            <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
              <SortableContext items={items.map((q) => q.id)} strategy={verticalListSortingStrategy}>
                <ul className="space-y-2.5">
                  {items.map((q, i) => (
                    <Row key={q.id} q={q} index={i} selected={preview?.id === q.id} onSelect={() => setSelectedId(q.id)}
                      onChange={(u) => setItems((p) => p?.map((x) => (x.id === u.id ? u : x)) ?? null)} onDelete={remove} />
                  ))}
                </ul>
              </SortableContext>
            </DndContext>
          )}
          {items && items.length > 0 && <p className="text-xs text-muted-foreground">{active.length} of {items.length} questions active. Tip: use Tab + Space + arrow keys to reorder with the keyboard.</p>}
        </div>

        <div className="xl:col-span-2">
          <Card className="sticky top-24 overflow-hidden">
            <CardHeader className="bg-gradient-to-br from-teal-500 to-sky-500 text-white">
              <CardTitle className="flex items-center gap-2"><Bot className="h-5 w-5" /> Live preview</CardTitle>
              <CardDescription className="text-teal-50">This is how Codi will ask it. Click a question to preview it.</CardDescription>
            </CardHeader>
            <CardContent className="pt-6">
              {preview ? (
                <AnimatePresence mode="wait">
                  <motion.div key={preview.id + preview.text} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}>
                    <div className="mx-auto mb-6 grid h-24 w-24 place-items-center">
                      <div className="relative grid h-20 w-20 place-items-center rounded-full bg-gradient-to-br from-teal-400 via-emerald-400 to-sky-500 shadow-lift">
                        <span className="absolute inset-0 animate-ping-slow rounded-full bg-teal-400/30" />
                        <Bot className="relative h-8 w-8 text-white" />
                      </div>
                    </div>
                    <p className="text-center text-xs font-medium uppercase tracking-wide text-muted-foreground">Question {previewIndex + 1} of {active.length}</p>
                    <div className="mt-3 rounded-2xl rounded-tl-sm bg-secondary p-4 text-lg font-semibold leading-snug">{preview.text}</div>
                    <Button variant="outline" className="mt-4 w-full" onClick={speakPreview}><Volume2 /> Hear Codi say it</Button>
                  </motion.div>
                </AnimatePresence>
              ) : (
                <p className="py-10 text-center text-sm text-muted-foreground">No active questions to preview.</p>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </PageTransition>
  );
}
