"use client";
import { Suspense, useEffect, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { toast } from "sonner";
import { FileSearch, RotateCcw, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/shared/empty-state";
import { PageTransition } from "@/components/shared/page-transition";
import { ReportList } from "@/components/doctor/report-list";
import { api } from "@/lib/api";
import { useFeatures } from "@/hooks/use-features";
import type { Report, Specialty } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUSES = [
  { v: "", label: "All" }, { v: "pending", label: "Pending" }, { v: "approved", label: "Approved" },
  { v: "edited", label: "Edited" }, { v: "rejected", label: "Disapproved" },
];
const URGENCIES = [
  { v: "", label: "Any urgency" }, { v: "emergency", label: "Emergency" }, { v: "high", label: "High" },
  { v: "medium", label: "Medium" }, { v: "low", label: "Low" },
];

function ReportsInner() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const status = params.get("status") ?? "";
  const urgency = params.get("urgency") ?? "";
  const specialty = params.get("specialty") ?? "";
  const { multiAgent } = useFeatures();
  const [specialties, setSpecialties] = useState<Specialty[]>([]);
  useEffect(() => { if (multiAgent) api.specialties().then(setSpecialties).catch(() => setSpecialties([])); }, [multiAgent]);
  const [q, setQ] = useState(params.get("q") ?? "");
  const [reports, setReports] = useState<Report[] | null>(null);

  function setParam(key: string, value: string) {
    const sp = new URLSearchParams(params.toString());
    if (value) sp.set(key, value); else sp.delete(key);
    router.replace(`${pathname}?${sp.toString()}`, { scroll: false });
  }

  // debounce search into the URL
  useEffect(() => {
    const t = setTimeout(() => { if ((params.get("q") ?? "") !== q) setParam("q", q.trim()); }, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  useEffect(() => {
    setReports(null);
    api.reports({ status, urgency, specialty, q: params.get("q") ?? "" }).then(setReports).catch((e) => { toast.error(e.message); setReports([]); });
  }, [status, urgency, specialty, params]);

  const filtered = status || urgency || specialty || params.get("q");

  return (
    <PageTransition className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Patient reports</h2>
        <p className="text-muted-foreground">Search, filter and open a report to review it.</p>
      </div>

      <div className="flex flex-col gap-3 rounded-2xl border bg-card p-3 shadow-soft lg:flex-row lg:items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input aria-label="Search by patient name" placeholder="Search by patient name…" value={q} onChange={(e) => setQ(e.target.value)} className="pl-10" />
        </div>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="-mx-1 flex gap-1 overflow-x-auto rounded-xl bg-secondary p-1 [scrollbar-width:none] sm:mx-0" role="group" aria-label="Filter by status">
            {STATUSES.map((s) => (
              <button key={s.v} onClick={() => setParam("status", s.v)} aria-pressed={status === s.v}
                className={cn("shrink-0 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
                  status === s.v ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
                {s.label}
              </button>
            ))}
          </div>
          <select aria-label="Filter by urgency" value={urgency} onChange={(e) => setParam("urgency", e.target.value)}
            className="h-10 w-full rounded-xl border border-input bg-card px-3 text-sm focus-visible:ring-2 focus-visible:ring-ring sm:w-auto">
            {URGENCIES.map((u) => <option key={u.v} value={u.v}>{u.label}</option>)}
          </select>
          {multiAgent && (
            <select aria-label="Filter by specialty" value={specialty} onChange={(e) => setParam("specialty", e.target.value)}
              className="h-10 w-full rounded-xl border border-input bg-card px-3 text-sm focus-visible:ring-2 focus-visible:ring-ring sm:w-auto">
              <option value="">Any specialty</option>
              {specialties.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
            </select>
          )}
          {filtered && (
            <Button variant="ghost" size="sm" onClick={() => { setQ(""); router.replace(pathname); }}><RotateCcw /> Reset</Button>
          )}
        </div>
      </div>

      {!reports ? (
        <div className="space-y-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-[76px] w-full" />)}</div>
      ) : reports.length === 0 ? (
        <EmptyState icon={FileSearch} title={filtered ? "No matching reports" : "No reports yet"}
          description={filtered ? "Try a different name or clear the filters." : "Reports appear here after patients finish their check-in with Codi."} />
      ) : (
        <>
          <p className="text-sm text-muted-foreground">{reports.length} report{reports.length > 1 ? "s" : ""}</p>
          <ReportList reports={reports} />
        </>
      )}
    </PageTransition>
  );
}

export default function ReportsPage() {
  return <Suspense><ReportsInner /></Suspense>;
}
