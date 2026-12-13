"use client";
import { useEffect, useState } from "react";
import { useTheme } from "next-themes";
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type Point = { name: string; count: number };

/** Reports per specialty: one hue (magnitude, not identity), horizontal bars, direct value labels, hover tooltip. */
export function SpecialtyChart({ data }: { data: Point[] }) {
  const { resolvedTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  const dark = mounted && resolvedTheme === "dark";
  const bar = dark ? "#2dd4bf" : "#0d9488";
  const grid = dark ? "#1e293b" : "#e2e8f0";
  const ink = dark ? "#94a3b8" : "#64748b";
  if (!mounted) return <div className="h-64 w-full" />;
  const height = Math.max(160, data.length * 36 + 24);

  return (
    <div style={{ height }} className="w-full" role="img" aria-label={`Reports per specialty: ${data.map((d) => `${d.name} ${d.count}`).join(", ")}`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 28, left: 8, bottom: 0 }}>
          <CartesianGrid horizontal={false} stroke={grid} />
          <XAxis type="number" allowDecimals={false} tick={{ fill: ink, fontSize: 12 }} axisLine={false} tickLine={false} />
          <YAxis type="category" dataKey="name" width={130} tick={{ fill: ink, fontSize: 12 }} axisLine={false} tickLine={false} />
          <Tooltip
            cursor={{ fill: dark ? "rgba(45,212,191,.08)" : "rgba(13,148,136,.07)" }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <div className="rounded-xl border bg-popover px-3 py-2 text-sm shadow-lg">
                  <p className="text-xs text-muted-foreground">{String(payload[0]!.payload.name)}</p>
                  <p className="font-semibold text-foreground">{payload[0]!.value} report{payload[0]!.value === 1 ? "" : "s"}</p>
                </div>
              ) : null
            }
          />
          <Bar dataKey="count" fill={bar} radius={[0, 4, 4, 0]} maxBarSize={22} isAnimationActive={false}>
            <LabelList dataKey="count" position="right" fill={ink} fontSize={12} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
