"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { toast } from "sonner";
import { AlertTriangle, ArrowRight, CheckCircle2, Clock, FileText, FlaskConical, Inbox, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { AnimatedCounter } from "@/components/shared/animated-counter";
import { EmptyState } from "@/components/shared/empty-state";
import { PageTransition, stagger } from "@/components/shared/page-transition";
import { ReportList } from "@/components/doctor/report-list";
import { ReportsChart } from "@/components/doctor/reports-chart";
import { SpecialtyChart } from "@/components/doctor/specialty-chart";
import { useAuth } from "@/hooks/use-auth";
import { api } from "@/lib/api";
import type { Report, Stats } from "@/lib/types";
import { cn } from "@/lib/utils";

const CARDS = [
  { key: "total", label: "Total reports", icon: FileText, tone: "text-teal-600 bg-teal-50 dark:bg-teal-950 dark:text-teal-300", href: "/doctor/reports" },
  { key: "pending", label: "Pending review", icon: Clock, tone: "text-amber-600 bg-amber-50 dark:bg-amber-950 dark:text-amber-300", href: "/doctor/reports?status=pending" },
  { key: "approved", label: "Approved", icon: CheckCircle2, tone: "text-emerald-600 bg-emerald-50 dark:bg-emerald-950 dark:text-emerald-300", href: "/doctor/reports?status=approved" },
  { key: "rejected", label: "Disapproved", icon: XCircle, tone: "text-rose-600 bg-rose-50 dark:bg-rose-950 dark:text-rose-300", href: "/doctor/reports?status=rejected" },
  { key: "emergency", label: "Emergency", icon: AlertTriangle, tone: "text-red-600 bg-red-50 dark:bg-red-950 dark:text-red-300", href: "/doctor/reports?urgency=emergency" },
] as const;

export default function Overview() {
  const { user } = useAuth();
  const [stats, setStats] = useState<Stats | null>(null);
  const [recent, setRecent] = useState<Report[] | null>(null);
  const [names, setNames] = useState<Record<string, string>>({});

  useEffect(() => {
    Promise.all([api.stats(), api.reports()])
      .then(([s, r]) => {
        setStats(s);
        setRecent(r.slice(0, 5));
        if (s.per_specialty?.length) {
          api.specialties().then((sp) => setNames(Object.fromEntries(sp.map((x) => [x.key, x.name])))).catch(() => {});
        }
      })
      .catch((e) => toast.error(e.message));
  }, []);

  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";

  return (
    <PageTransition className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">{greet}, {user?.name?.split(" ").slice(0, 2).join(" ") ?? "Doctor"}</h2>
          <p className="mt-1 text-muted-foreground">
            {stats ? (stats.pending > 0 ? `You have ${stats.pending} report${stats.pending > 1 ? "s" : ""} waiting for review.` : "All caught up. Nice work!") : "Loading your clinic summary…"}
          </p>
        </div>
        <Button asChild><Link href="/doctor/reports?status=pending">Review pending <ArrowRight /></Link></Button>
      </div>

      <motion.div initial="hidden" animate="show" variants={stagger.container} className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
        {CARDS.map((c) => (
          <motion.div key={c.key} variants={stagger.item} whileHover={{ y: -4 }} className={cn(c.key === "emergency" && "col-span-2 md:col-span-1")}>
            <Link href={c.href} className={cn("flex h-full items-center gap-4 rounded-2xl border bg-card p-4 shadow-soft transition-shadow hover:shadow-lift md:block md:p-5",
              c.key === "emergency" && (stats?.emergency ?? 0) > 0 && "border-red-200 dark:border-red-900/60")}>
              <div className={cn("grid h-10 w-10 shrink-0 place-items-center rounded-xl", c.tone)}><c.icon className="h-5 w-5" /></div>
              <div className="min-w-0">
                <p className="text-sm text-muted-foreground md:mt-4">{c.label}</p>
                {stats ? <AnimatedCounter value={stats[c.key]} className="block text-2xl font-bold tabular-nums md:mt-1 md:text-3xl" /> : <Skeleton className="mt-2 h-8 w-14" />}
              </div>
            </Link>
          </motion.div>
        ))}
      </motion.div>

      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="xl:col-span-3">
          <CardHeader className="flex-row items-start justify-between space-y-0">
            <div>
              <CardTitle>Reports per day</CardTitle>
              <CardDescription>New AI reports in the last 14 days</CardDescription>
            </div>
            {stats && (
              <span className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-sky-50 px-2.5 py-1 text-xs font-medium text-sky-700 dark:bg-sky-950 dark:text-sky-300">
                <FlaskConical className="h-3.5 w-3.5" /> {stats.awaiting_test} awaiting test
              </span>
            )}
          </CardHeader>
          <CardContent>{stats ? <ReportsChart data={stats.per_day} /> : <Skeleton className="h-64 w-full" />}</CardContent>
        </Card>

        {!!stats?.per_specialty?.length && (
          <Card className="xl:col-span-3 xl:order-last">
            <CardHeader>
              <CardTitle>Reports per specialty</CardTitle>
              <CardDescription>Which specialist assistant handled each check-in</CardDescription>
            </CardHeader>
            <CardContent>
              <SpecialtyChart data={stats.per_specialty.map((p) => ({ name: names[p.specialty] ?? p.specialty, count: p.count }))} />
            </CardContent>
          </Card>
        )}

        <Card className="xl:col-span-2">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Recent reports</CardTitle>
              <CardDescription>Latest patient check-ins</CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm"><Link href="/doctor/reports">View all</Link></Button>
          </CardHeader>
          <CardContent>
            {!recent ? (
              <div className="space-y-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-[76px] w-full" />)}</div>
            ) : recent.length === 0 ? (
              <EmptyState icon={Inbox} title="No reports yet" description="When patients finish talking to Codi, their reports will appear here." />
            ) : (
              <ReportList reports={recent} />
            )}
          </CardContent>
        </Card>
      </div>
    </PageTransition>
  );
}
