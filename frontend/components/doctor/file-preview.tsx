"use client";
import { useEffect, useState } from "react";
import { Download, FileText, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { Upload } from "@/lib/types";

export function FilePreview({ upload }: { upload: Upload }) {
  const [url, setUrl] = useState<string | null>(null);
  const [err, setErr] = useState(false);

  useEffect(() => {
    let revoked: string | null = null;
    api.fileUrl(upload.id).then((u) => { revoked = u; setUrl(u); }).catch(() => setErr(true));
    return () => { if (revoked) URL.revokeObjectURL(revoked); };
  }, [upload.id]);

  return (
    <div className="overflow-hidden rounded-2xl border bg-secondary/40">
      <div className="flex items-center gap-3 border-b bg-card px-4 py-3">
        <FileText className="h-5 w-5 text-primary" />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">{upload.file_name}</p>
          <p className="text-xs text-muted-foreground">{(upload.size / 1024).toFixed(0)} KB · {upload.mime_type}</p>
        </div>
        {url && <Button asChild variant="outline" size="sm"><a href={url} download={upload.file_name}><Download /> Download</a></Button>}
      </div>
      <div className="grid min-h-48 place-items-center p-3">
        {err ? <p className="text-sm text-muted-foreground">Preview not available.</p>
          : !url ? <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
          : upload.mime_type === "application/pdf" ? <iframe title={`Preview of ${upload.file_name}`} src={url} className="h-96 w-full rounded-xl bg-white" />
          // eslint-disable-next-line @next/next/no-img-element
          : <img src={url} alt={`Uploaded test report ${upload.file_name}`} className="max-h-96 rounded-xl object-contain" />}
      </div>
    </div>
  );
}
