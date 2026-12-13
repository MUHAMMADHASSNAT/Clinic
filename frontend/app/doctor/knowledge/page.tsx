"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { BookOpen, FileText, Loader2, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { EmptyState } from "@/components/shared/empty-state";
import { PageTransition } from "@/components/shared/page-transition";
import { SpecialtyBadge } from "@/components/shared/badges";
import { useFeatures } from "@/hooks/use-features";
import { api } from "@/lib/api";
import type { KnowledgeDoc, KnowledgeHit, Specialty } from "@/lib/types";
import { formatDate } from "@/lib/utils";

const MAX_MB = 10;
const selectCls = "h-11 w-full rounded-xl border border-input bg-card px-3 text-sm focus-visible:ring-2 focus-visible:ring-ring";

export default function KnowledgePage() {
  const { multiAgent, loaded } = useFeatures();
  const [specs, setSpecs] = useState<Specialty[]>([]);
  const [docs, setDocs] = useState<KnowledgeDoc[] | null>(null);
  const [backend, setBackend] = useState<{ search: string; embedding: string | null }>({ search: "", embedding: null });
  const [filter, setFilter] = useState("");
  const [upSpec, setUpSpec] = useState("");
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [qSpec, setQSpec] = useState("");
  const [hits, setHits] = useState<KnowledgeHit[] | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const names = Object.fromEntries(specs.map((s) => [s.knowledge_folder || s.key, s.name]));

  const load = useCallback(async () => {
    const res = await api.knowledge(filter || undefined);
    setDocs(res.documents);
    setBackend({ search: res.search_backend, embedding: res.embedding_model });
  }, [filter]);

  useEffect(() => {
    if (!multiAgent) return;
    api.specialties().then((s) => { setSpecs(s); setUpSpec((v) => v || s[0]?.key || ""); setQSpec((v) => v || s[0]?.key || ""); }).catch((e) => toast.error(e.message));
  }, [multiAgent]);
  useEffect(() => { if (multiAgent) load().catch((e) => toast.error(e.message)); }, [multiAgent, load]);

  async function upload() {
    if (!file || !upSpec) return;
    if (!/\.(pdf|txt|md)$/i.test(file.name)) return toast.error("Only PDF, TXT or MD files are allowed");
    if (file.size > MAX_MB * 1024 * 1024) return toast.error(`File is too large. Maximum size is ${MAX_MB} MB`);
    setBusy("upload");
    try {
      const d = await api.uploadKnowledge(upSpec, file, title.trim() || undefined);
      toast.success("Document indexed", { description: `${d.title} · ${d.chunk_count} chunks` });
      setFile(null); setTitle(""); if (fileRef.current) fileRef.current.value = "";
      await load();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(null);
    }
  }

  async function reindex() {
    setBusy("reindex");
    try {
      const r = await api.reindexKnowledge(filter || undefined);
      toast.success("Re-indexed", { description: `${r.documents} documents, ${r.chunks} chunks · ${r.backend} search` });
      await load();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Re-index failed");
    } finally {
      setBusy(null);
    }
  }

  async function search() {
    if (query.trim().length < 2 || !qSpec) return;
    setBusy("search");
    try { setHits(await api.searchKnowledge(qSpec, query.trim())); } catch (e) { toast.error(e instanceof Error ? e.message : "Search failed"); } finally { setBusy(null); }
  }

  if (loaded && !multiAgent) {
    return <EmptyState icon={BookOpen} title="Knowledge Base is off" description="Set MULTI_AGENT_ENABLED=true on the backend to use specialist agents and their knowledge bases." />;
  }

  return (
    <PageTransition className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Knowledge Base</h2>
          <p className="text-muted-foreground">Reference notes each specialist assistant reads before answering. Each specialist only searches its own folder.</p>
        </div>
        <Button variant="outline" onClick={reindex} disabled={!!busy}>
          {busy === "reindex" ? <Loader2 className="animate-spin" /> : <RefreshCw />} Re-index{filter ? ` ${names[filter] ?? filter}` : " all"}
        </Button>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><Upload className="h-5 w-5 text-primary" /> Add a document</CardTitle>
            <CardDescription>PDF, TXT or Markdown, up to {MAX_MB} MB. Guidelines, dosing tables, referral criteria…</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="kb-spec">Specialty</Label>
              <select id="kb-spec" className={selectCls} value={upSpec} onChange={(e) => setUpSpec(e.target.value)}>
                {specs.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="kb-title">Title (optional)</Label>
              <Input id="kb-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Migraine guideline 2026" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="kb-file">File</Label>
              <Input id="kb-file" ref={fileRef} type="file" accept=".pdf,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="pt-2.5" />
            </div>
            <Button className="w-full" onClick={upload} disabled={!file || !upSpec || !!busy}>
              {busy === "upload" ? <Loader2 className="animate-spin" /> : <Upload />} Upload & index
            </Button>
            <p className="text-xs text-muted-foreground">
              Search: <span className="font-medium">{backend.search || "…"}</span>
              {backend.embedding ? ` · embeddings: ${backend.embedding}` : " · no embedding key, keyword search is used"}
            </p>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
            <div>
              <CardTitle className="flex items-center gap-2"><BookOpen className="h-5 w-5 text-primary" /> Indexed documents</CardTitle>
              <CardDescription>{docs ? `${docs.length} document${docs.length === 1 ? "" : "s"}` : "Loading…"}</CardDescription>
            </div>
            <select aria-label="Filter by specialty" className={`${selectCls} h-10 w-auto`} value={filter} onChange={(e) => setFilter(e.target.value)}>
              <option value="">All specialties</option>
              {specs.map((s) => <option key={s.key} value={s.knowledge_folder || s.key}>{s.name}</option>)}
            </select>
          </CardHeader>
          <CardContent>
            {!docs ? (
              <div className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16 w-full" />)}</div>
            ) : !docs.length ? (
              <EmptyState icon={FileText} title="No documents" description="Upload a document, or run python ingest.py on the server." />
            ) : (
              <ul className="divide-y">
                {docs.map((d) => (
                  <li key={d.id} className="flex items-start gap-3 py-3">
                    <FileText className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-medium">{d.title}</p>
                        <SpecialtyBadge name={names[d.specialty] ?? d.specialty} />
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {d.filename || "—"} · {d.chunk_count} chunks · {d.source === "seed" ? "built-in" : "uploaded"} · indexed {formatDate(d.indexed_at)}
                        {d.embedding_model ? ` · ${d.embedding_model}` : ""}
                      </p>
                    </div>
                    <AlertDialog>
                      <AlertDialogTrigger asChild>
                        <Button size="icon" variant="ghost" aria-label={`Delete ${d.title}`}><Trash2 className="text-rose-600" /></Button>
                      </AlertDialogTrigger>
                      <AlertDialogContent>
                        <AlertDialogHeader>
                          <AlertDialogTitle>Delete this document?</AlertDialogTitle>
                          <AlertDialogDescription>“{d.title}” will no longer be used by the {names[d.specialty] ?? d.specialty} assistant.</AlertDialogDescription>
                        </AlertDialogHeader>
                        <AlertDialogFooter>
                          <AlertDialogCancel>Cancel</AlertDialogCancel>
                          <AlertDialogAction onClick={async () => {
                            try { await api.deleteKnowledge(d.id); toast.success("Document deleted"); await load(); }
                            catch (e) { toast.error(e instanceof Error ? e.message : "Delete failed"); }
                          }}>Delete</AlertDialogAction>
                        </AlertDialogFooter>
                      </AlertDialogContent>
                    </AlertDialog>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><Search className="h-5 w-5 text-primary" /> Test retrieval</CardTitle>
          <CardDescription>See which passages a specialist would read for a question (top 5, own specialty only).</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-col gap-2 sm:flex-row">
            <select aria-label="Specialty to search" className={`${selectCls} sm:w-56`} value={qSpec} onChange={(e) => setQSpec(e.target.value)}>
              {specs.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
            </select>
            <Input aria-label="Question" placeholder="e.g. first-line treatment for migraine" value={query} maxLength={300}
              onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") search(); }} />
            <Button onClick={search} disabled={query.trim().length < 2 || !!busy}>{busy === "search" ? <Loader2 className="animate-spin" /> : <Search />} Search</Button>
          </div>
          {hits && (hits.length ? (
            <ol className="space-y-3">
              {hits.map((h) => (
                <li key={`${h.doc_id}-${h.chunk}`} className="rounded-xl border p-3">
                  <p className="text-xs font-semibold text-muted-foreground">{h.title} · chunk {h.chunk + 1} · {h.method} score {h.score}</p>
                  <p className="mt-1 whitespace-pre-line text-sm">{h.text}</p>
                </li>
              ))}
            </ol>
          ) : <p className="text-sm text-muted-foreground">No matching passages in this specialty.</p>)}
        </CardContent>
      </Card>
    </PageTransition>
  );
}
