"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { FileText, FlaskConical, ImageIcon, Loader2, UploadCloud, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const MAX_MB = 10;
const TYPES = ["application/pdf", "image/jpeg", "image/png"];

export function UploadCard({ testName, testReason, onUpload }: {
  testName?: string | null; testReason?: string | null; onUpload: (f: File) => Promise<void>;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const pick = useCallback((f: File | undefined) => {
    setError(null);
    if (!f) return;
    if (!TYPES.includes(f.type)) return setError("Please choose a PDF, JPG or PNG file.");
    if (f.size > MAX_MB * 1024 * 1024) return setError(`This file is too big. The limit is ${MAX_MB} MB.`);
    setFile(f);
    setPreview(f.type.startsWith("image/") ? URL.createObjectURL(f) : null);
  }, []);

  async function submit() {
    if (!file) return;
    setBusy(true);
    try { await onUpload(file); } finally { setBusy(false); }
  }

  return (
    <div className="mx-auto w-full max-w-xl">
      <div className="mb-6 flex items-start gap-4 rounded-2xl border border-sky-200 bg-sky-50/80 p-5 dark:border-sky-900 dark:bg-sky-950/40">
        <div className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-sky-500 text-white"><FlaskConical className="h-6 w-6" /></div>
        <div>
          <p className="text-sm font-medium text-sky-700 dark:text-sky-300">A test is needed</p>
          <p className="text-lg font-bold">{testName || "Blood test"}</p>
          {testReason && <p className="mt-1 text-sm text-muted-foreground">{testReason}</p>}
          <p className="mt-2 text-sm text-muted-foreground">Get the test done at any lab, then upload a photo or PDF of the result here. You can come back later — we&apos;ll remember where you left off.</p>
        </div>
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]); }}
        className={cn("relative rounded-3xl border-2 border-dashed bg-card p-8 text-center transition-all",
          drag ? "scale-[1.01] border-primary bg-primary/5" : "border-border hover:border-primary/50")}
      >
        <input ref={input} type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" className="sr-only" id="test-file"
          onChange={(e) => pick(e.target.files?.[0])} />
        <AnimatePresence mode="wait">
          {!file ? (
            <motion.label key="empty" htmlFor="test-file" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="block cursor-pointer">
              <motion.div animate={{ y: [0, -6, 0] }} transition={{ duration: 2.4, repeat: Infinity }}
                className="mx-auto grid h-16 w-16 place-items-center rounded-2xl bg-primary/10 text-primary">
                <UploadCloud className="h-8 w-8" />
              </motion.div>
              <p className="mt-4 font-semibold">Drag & drop your test report here</p>
              <p className="mt-1 text-sm text-muted-foreground">or <span className="font-semibold text-primary underline">browse files</span> · PDF, JPG or PNG · up to {MAX_MB} MB</p>
            </motion.label>
          ) : (
            <motion.div key="file" initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} className="space-y-4">
              {preview ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={preview} alt="Preview of your test report" className="mx-auto max-h-64 rounded-2xl border object-contain" />
              ) : (
                <div className="mx-auto grid h-24 w-20 place-items-center rounded-xl border bg-secondary"><FileText className="h-10 w-10 text-rose-500" /></div>
              )}
              <div className="flex items-center justify-center gap-2 text-sm">
                {file.type === "application/pdf" ? <FileText className="h-4 w-4" /> : <ImageIcon className="h-4 w-4" />}
                <span className="max-w-[16rem] truncate font-medium">{file.name}</span>
                <span className="text-muted-foreground">({(file.size / 1024 / 1024).toFixed(2)} MB)</span>
                <button onClick={() => { setFile(null); setPreview(null); if (input.current) input.current.value = ""; }}
                  className="rounded-full p-1 text-muted-foreground hover:bg-secondary hover:text-foreground" aria-label="Remove file"><X className="h-4 w-4" /></button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      {error && <p role="alert" className="mt-3 text-center text-sm text-destructive">{error}</p>}
      <Button size="lg" className="mt-5 w-full" disabled={!file || busy} onClick={submit}>
        {busy ? <Loader2 className="animate-spin" /> : <UploadCloud />} {busy ? "Uploading…" : "Upload and analyse"}
      </Button>
    </div>
  );
}
