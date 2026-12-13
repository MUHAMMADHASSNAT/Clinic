"use client";
import { useEffect, useState } from "react";
import { useTheme } from "next-themes";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type Point = { date: string; count: number };

function label(d: string) {
  return new Date(d + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

/** Single-series magnitude over days: one hue, no legend, thin rounded bars, recessive grid, hover tooltip. */
export function ReportsChart({ data }: { data: Point[] }) {
  const { resolvedTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  const dark = mounted && resolvedTheme === "dark";
  const bar = dark ? "#2dd4bf" : "#0d9488";
  const grid = dark ? "#1e293b" : "#e2e8f0";
  const ink = dark ? "#94a3b8" : "#64748b";

  // Render only after the theme is known: a colour change mid-animation leaves Recharts bars mis-positioned.
  if (!mounted) return <div className="h-64 w-full" />;

  return (
    <div className="h-64 w-full" role="img" aria-label={`Reports per day: ${data.map((d) => `${label(d.date)} ${d.count}`).join(", ")}`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 4, left: -20, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={grid} strokeDasharray="0" />
          <XAxis dataKey="date" tickFormatter={label} tick={{ fill: ink, fontSize: 12 }} axisLine={false} tickLine={false} interval="preserveStartEnd" minTickGap={16} />
          <YAxis allowDecimals={false} tick={{ fill: ink, fontSize: 12 }} axisLine={false} tickLine={false} width={44} />
          <Tooltip
            cursor={{ fill: dark ? "rgba(45,212,191,.08)" : "rgba(13,148,136,.07)" }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <div className="rounded-xl border bg-popover px-3 py-2 text-sm shadow-lg">
                  <p className="text-xs text-muted-foreground">{label(String(payload[0]!.payload.date))}</p>
                  <p className="font-semibold text-foreground">{payload[0]!.value} report{payload[0]!.value === 1 ? "" : "s"}</p>
                </div>
              ) : null
            }
          />
          <Bar dataKey="count" fill={bar} radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
