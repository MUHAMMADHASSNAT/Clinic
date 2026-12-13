"use client";
import Link from "next/link";
import { motion } from "framer-motion";
import { ChevronRight, FlaskConical } from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { SpecialtyBadge, StatusBadge, UrgencyBadge } from "@/components/shared/badges";
import { stagger } from "@/components/shared/page-transition";
import type { Report } from "@/lib/types";
import { cn, initials, timeAgo } from "@/lib/utils";

export function ReportRow({ r }: { r: Report }) {
  return (
    <motion.li variants={stagger.item}>
      <Link href={`/doctor/reports/${r.id}`}
        className={cn("group flex items-start gap-3 rounded-2xl border bg-card p-4 shadow-soft transition-all hover:-translate-y-0.5 hover:shadow-lift sm:items-center sm:gap-4",
          r.urgency === "emergency" && "border-red-200 dark:border-red-900/60",
          r.urgency === "emergency" && r.status === "pending" && "animate-pulse-ring")}>
        <Avatar className="h-11 w-11"><AvatarFallback>{initials(r.patient_name)}</AvatarFallback></Avatar>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <p className="font-semibold">{r.patient_name}</p>
            <UrgencyBadge urgency={r.urgency} />
            {r.specialty_name && <SpecialtyBadge name={r.specialty_name} />}
            {r.test_required && (
              <span className="inline-flex items-center gap-1 text-xs text-muted-foreground"><FlaskConical className="h-3.5 w-3.5" /> Test</span>
            )}
          </div>
          <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">{r.diagnosis}</p>
          {/* status + time on phones (on wider screens they sit on the right) */}
          <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 sm:hidden">
            <StatusBadge status={r.status} />
            <span className="whitespace-nowrap text-xs text-muted-foreground">{timeAgo(r.created_at)} · v{r.version}</span>
          </div>
        </div>
        <div className="hidden shrink-0 flex-col items-end gap-1 sm:flex">
          <StatusBadge status={r.status} />
          <span className="text-xs text-muted-foreground">{timeAgo(r.created_at)} · v{r.version}</span>
        </div>
        <ChevronRight className="mt-3 h-5 w-5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-1 sm:mt-0" />
      </Link>
    </motion.li>
  );
}

/** Pending emergencies are pinned to the top; everything else keeps the server order (newest first). */
export function pinEmergencies(reports: Report[]): Report[] {
  const pinned = (r: Report) => r.urgency === "emergency" && r.status === "pending";
  return [...reports.filter(pinned), ...reports.filter((r) => !pinned(r))];
}

export function ReportList({ reports }: { reports: Report[] }) {
  return (
    <motion.ul initial="hidden" animate="show" variants={stagger.container} className="space-y-3">
      {pinEmergencies(reports).map((r) => <ReportRow key={r.id} r={r} />)}
    </motion.ul>
  );
}
