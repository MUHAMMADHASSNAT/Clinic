import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export function EmptyState({ icon: Icon, title, description, action, className }: {
  icon: LucideIcon; title: string; description?: string; action?: React.ReactNode; className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-2xl border border-dashed bg-card/60 px-6 py-14 text-center", className)}>
      <div className="relative mb-5">
        <div className="absolute inset-0 -m-3 rounded-full bg-teal-100/70 blur-xl dark:bg-teal-900/30" aria-hidden />
        <div className="relative grid h-16 w-16 place-items-center rounded-2xl bg-gradient-to-br from-teal-50 to-sky-50 text-primary ring-1 ring-teal-100 dark:from-teal-950 dark:to-slate-900 dark:ring-teal-900">
          <Icon className="h-8 w-8" aria-hidden />
        </div>
      </div>
      <h3 className="text-base font-semibold">{title}</h3>
      {description && <p className="mt-1 max-w-sm text-sm text-muted-foreground">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
