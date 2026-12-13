"use client";
import { motion } from "framer-motion";
import { Bot, Mic } from "lucide-react";
import type { VoiceState } from "@/hooks/use-voice-agent";
import { cn } from "@/lib/utils";

/** Codi's animated orb: pulses while listening, shows a wave while speaking, breathes when idle. */
export function VoiceOrb({ state, size = 200 }: { state: VoiceState | "thinking"; size?: number }) {
  const listening = state === "listening";
  const speaking = state === "speaking";
  const thinking = state === "thinking";
  return (
    <div className="relative grid place-items-center" style={{ width: size, height: size }} aria-hidden>
      {/* glow */}
      <div className={cn("absolute inset-0 rounded-full blur-3xl transition-colors duration-500",
        listening ? "bg-rose-400/30" : speaking ? "bg-sky-400/40" : "bg-teal-400/25")} />
      {/* rings while listening */}
      {listening && [0, 0.5, 1].map((d) => (
        <motion.span key={d} className="absolute inset-[12%] rounded-full border-2 border-rose-400/60"
          initial={{ scale: 0.8, opacity: 0.8 }} animate={{ scale: 1.45, opacity: 0 }}
          transition={{ duration: 1.8, repeat: Infinity, delay: d, ease: "easeOut" }} />
      ))}
      {/* rotating gradient halo while thinking */}
      {thinking && (
        <motion.span className="absolute inset-[6%] rounded-full bg-[conic-gradient(from_0deg,transparent,rgba(13,148,136,.6),transparent_60%)]"
          animate={{ rotate: 360 }} transition={{ duration: 1.6, repeat: Infinity, ease: "linear" }} />
      )}
      <motion.div
        className={cn("relative grid place-items-center rounded-full shadow-[0_30px_80px_-20px_rgba(13,148,136,.65)]",
          listening ? "bg-gradient-to-br from-rose-400 via-pink-400 to-orange-300"
            : "bg-gradient-to-br from-teal-400 via-emerald-400 to-sky-500")}
        style={{ width: size * 0.62, height: size * 0.62 }}
        animate={speaking ? { scale: [1, 1.06, 1] } : listening ? { scale: [1, 1.03, 1] } : { scale: [1, 1.025, 1] }}
        transition={{ duration: speaking ? 0.6 : 3, repeat: Infinity, ease: "easeInOut" }}
      >
        <div className="absolute inset-[10%] rounded-full bg-white/15 backdrop-blur-sm" />
        {speaking ? (
          <div className="relative flex h-1/3 items-center gap-[6%]" style={{ width: "50%" }}>
            {[0, 1, 2, 3, 4].map((i) => (
              <motion.span key={i} className="w-full rounded-full bg-white"
                animate={{ height: ["25%", "100%", "40%", "85%", "25%"] }}
                transition={{ duration: 0.9, repeat: Infinity, delay: i * 0.12, ease: "easeInOut" }} />
            ))}
          </div>
        ) : listening ? (
          <Mic className="relative text-white" style={{ width: size * 0.18, height: size * 0.18 }} />
        ) : (
          <Bot className="relative text-white" style={{ width: size * 0.2, height: size * 0.2 }} />
        )}
      </motion.div>
    </div>
  );
}
