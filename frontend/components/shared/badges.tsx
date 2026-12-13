import { AlertTriangle, CheckCircle2, Clock, PencilLine, XCircle } from "lucide-react";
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
