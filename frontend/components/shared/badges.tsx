import { AlertTriangle, CheckCircle2, Clock, PencilLine, Stethoscope, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { ReportStatus, Urgency } from "@/lib/types";
import { cn } from "@/lib/utils";

const statusIcon = { pending: Clock, approved: CheckCircle2, rejected: XCircle, edited: PencilLine };
const statusLabel = { pending: "Pending review", approved: "Approved", rejected: "Disapproved", edited: "Edited" };

export function StatusBadge({ status, className }: { status: ReportStatus; className?: string }) {
  const Icon = statusIcon[status];
  return (
    <Badge variant={status} className={className}>
      <Icon className="h-3 w-3" aria-hidden /> {statusLabel[status]}
    </Badge>
  );
}

export function UrgencyBadge({ urgency, className }: { urgency: Urgency; className?: string }) {
  if (urgency === "emergency") {
    return (
      <Badge variant="emergency" className={cn("relative", className)}>
        <span className="absolute inset-0 animate-ping-slow rounded-full bg-red-500/60" aria-hidden />
        <AlertTriangle className="relative h-3 w-3" aria-hidden />
        <span className="relative">Emergency</span>
      </Badge>
    );
  }
  return <Badge variant={urgency} className={className}>{urgency} urgency</Badge>;
}

/** Specialist that produced a multi-agent report. */
export function SpecialtyBadge({ name, className }: { name: string; className?: string }) {
  return (
    <span className={cn("inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-800 dark:bg-sky-950/60 dark:text-sky-200", className)}>
      <Stethoscope className="h-3 w-3" aria-hidden /> {name}
    </span>
  );
}
