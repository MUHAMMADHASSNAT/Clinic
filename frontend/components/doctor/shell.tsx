"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import { BookOpen, FileText, LayoutDashboard, ListChecks, LogOut, Settings, Stethoscope } from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Logo } from "@/components/shared/logo";
import { ThemeToggle } from "@/components/shared/theme-toggle";
import { InstallButton } from "@/components/shared/install-button";
import { useAuth } from "@/hooks/use-auth";
import { useFeatures } from "@/hooks/use-features";
import { cn, initials } from "@/lib/utils";

const NAV = [
  { href: "/doctor", label: "Overview", short: "Home", icon: LayoutDashboard },
  { href: "/doctor/reports", label: "Reports", short: "Reports", icon: FileText },
  { href: "/doctor/questions", label: "Set Questions", short: "Questions", icon: ListChecks },
  { href: "/doctor/settings", label: "Settings", short: "Settings", icon: Settings },
];
// Shown only when the backend has MULTI_AGENT_ENABLED=true
const MULTI_NAV = [
  { href: "/doctor/knowledge", label: "Knowledge Base", short: "Library", icon: BookOpen },
  { href: "/doctor/specialties", label: "Specialties", short: "Experts", icon: Stethoscope },
];

const isActive = (path: string, href: string) => (href === "/doctor" ? path === "/doctor" : path.startsWith(href));

function useNav() {
  const { multiAgent } = useFeatures();
  if (!multiAgent) return NAV;
  return [...NAV.slice(0, 3), ...MULTI_NAV, ...NAV.slice(3)];
}

function SideNav() {
  const path = usePathname();
  const NAV = useNav();
  return (
    <nav className="space-y-1" aria-label="Doctor">
      {NAV.map((n) => {
        const active = isActive(path, n.href);
        return (
          <Link key={n.href} href={n.href} aria-current={active ? "page" : undefined}
            className={cn("relative flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors",
              active ? "text-primary" : "text-muted-foreground hover:bg-secondary hover:text-foreground")}>
            {active && <motion.span layoutId="nav-active" className="absolute inset-0 rounded-xl bg-primary/10" transition={{ type: "spring", bounce: 0.2, duration: 0.4 }} />}
            <n.icon className="relative h-[18px] w-[18px]" />
            <span className="relative">{n.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}

/** App-style bottom tab bar for phones and small tablets. */
function BottomNav() {
  const path = usePathname();
  const NAV = useNav();
  return (
    <nav aria-label="Doctor" className="glass fixed inset-x-0 bottom-0 z-30 border-t pb-[env(safe-area-inset-bottom)] lg:hidden">
      <ul className="mx-auto grid max-w-md" style={{ gridTemplateColumns: `repeat(${NAV.length}, minmax(0, 1fr))` }}>
        {NAV.map((n) => {
          const active = isActive(path, n.href);
          return (
            <li key={n.href}>
              <Link href={n.href} aria-current={active ? "page" : undefined}
                className={cn("relative flex flex-col items-center gap-1 py-2.5 text-[11px] font-semibold transition-colors",
                  active ? "text-primary" : "text-muted-foreground")}>
                {active && <motion.span layoutId="tab-active" className="absolute top-0 h-0.5 w-10 rounded-full bg-primary" transition={{ type: "spring", bounce: 0.2, duration: 0.4 }} />}
                <span className={cn("grid h-8 w-12 place-items-center rounded-full transition-colors", active && "bg-primary/10")}>
                  <n.icon className="h-5 w-5" />
                </span>
                {n.short}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function DoctorShell({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const path = usePathname();
  const nav = useNav();
  const title = nav.find((n) => isActive(path, n.href))?.label ?? "Dashboard";

  return (
    <div className="bg-app min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[70] focus:rounded-xl focus:bg-card focus:px-4 focus:py-2 focus:shadow-lg">Skip to content</a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r bg-card/80 p-5 backdrop-blur-xl lg:flex">
        <Logo href="/doctor" className="mb-8 px-1" />
        <SideNav />
        <div className="mt-auto rounded-2xl bg-gradient-to-br from-teal-500 to-sky-500 p-4 text-white">
          <p className="text-sm font-semibold">Every report needs you</p>
          <p className="mt-1 text-xs text-teal-50">AI output is preliminary. Your review makes it final.</p>
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="glass sticky top-0 z-20 flex h-16 items-center gap-3 border-b px-4 pt-[env(safe-area-inset-top)] sm:px-6">
          <Logo href="/doctor" className="lg:hidden [&>span:last-child]:hidden sm:[&>span:last-child]:inline" />
          <h1 className="text-lg font-semibold">{title}</h1>
          <div className="ml-auto flex items-center gap-1.5">
            <InstallButton compact className="sm:hidden" />
            <InstallButton className="hidden sm:inline-flex" />
            <ThemeToggle />
            <DropdownMenu>
              <DropdownMenuTrigger className="flex items-center gap-2.5 rounded-xl p-1 pr-2 transition-colors hover:bg-secondary focus-visible:ring-2 focus-visible:ring-ring" aria-label="Account menu">
                <Avatar className="h-9 w-9"><AvatarFallback>{initials(user?.name)}</AvatarFallback></Avatar>
                <span className="hidden text-left sm:block">
                  <span className="block text-sm font-semibold leading-tight">{user?.name ?? "Doctor"}</span>
                  <span className="block text-xs text-muted-foreground">Doctor</span>
                </span>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuLabel>
                  <span className="block">{user?.name}</span>
                  <span className="block text-xs font-normal text-muted-foreground">{user?.email}</span>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild><Link href="/doctor/settings"><Settings /> Settings</Link></DropdownMenuItem>
                <DropdownMenuItem onClick={logout} className="text-destructive focus:text-destructive"><LogOut /> Sign out</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>
        <main id="main" className="mx-auto max-w-7xl p-4 pb-28 sm:p-6 sm:pb-28 lg:p-8">{children}</main>
      </div>
      <BottomNav />
    </div>
  );
}
