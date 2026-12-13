import { ShieldAlert } from "lucide-react";
import { cn } from "@/lib/utils";

export function Disclaimer({ className, big = false }: { className?: string; big?: boolean }) {
  return (
    <div
      role="note"
      className={cn(
        "flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50/90 text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200",
        big ? "p-4 sm:p-5" : "p-3 text-sm",
        className,
      )}
    >
      <ShieldAlert className={cn("shrink-0", big ? "mt-0.5 h-6 w-6" : "h-5 w-5")} aria-hidden />
      <div>
        <p className={cn("font-semibold", big && "text-base")}>Preliminary / AI-generated</p>
        <p className={cn(big ? "text-sm" : "text-xs", "opacity-90")}>
          This is not a final diagnosis. It must be reviewed and confirmed by a qualified doctor.
        </p>
      </div>
    </div>
  );
}
