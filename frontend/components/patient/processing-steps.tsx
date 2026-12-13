"use client";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { Check, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

/** Animated step list. Steps advance on a timer; the last one stays active until `done`. */
export function ProcessingSteps({ steps, done = false }: { steps: string[]; done?: boolean }) {
  const [active, setActive] = useState(0);
  useEffect(() => {
    if (done) { setActive(steps.length); return; }
    const t = setInterval(() => setActive((a) => Math.min(a + 1, steps.length - 1)), 1600);
    return () => clearInterval(t);
  }, [done, steps.length]);

  return (
    <ol className="mx-auto w-full max-w-sm space-y-3" aria-live="polite">
      {steps.map((s, i) => {
        const state = i < active ? "done" : i === active ? "active" : "todo";
        return (
          <motion.li key={s} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.12 }}
            className={cn("flex items-center gap-3 rounded-2xl border bg-card px-4 py-3 shadow-soft transition-colors",
              state === "active" && "border-primary/40 ring-2 ring-primary/15", state === "todo" && "opacity-50")}>
            <span className={cn("grid h-8 w-8 place-items-center rounded-full transition-colors",
              state === "done" ? "bg-emerald-500 text-white" : state === "active" ? "bg-primary/10 text-primary" : "bg-secondary text-muted-foreground")}>
              {state === "done" ? <Check className="h-4 w-4" /> : state === "active" ? <Loader2 className="h-4 w-4 animate-spin" /> : <span className="text-xs font-bold">{i + 1}</span>}
            </span>
            <span className={cn("text-sm font-medium", state === "todo" && "text-muted-foreground")}>{s}</span>
          </motion.li>
        );
      })}
    </ol>
  );
}
