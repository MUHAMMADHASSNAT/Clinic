import Link from "next/link";
import { HeartPulse } from "lucide-react";
import { cn } from "@/lib/utils";

export function Logo({ className, href = "/" }: { className?: string; href?: string }) {
  return (
    <Link href={href} className={cn("group inline-flex items-center gap-2.5 font-bold tracking-tight", className)}>
      <span className="relative grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-teal-500 to-sky-500 text-white shadow-lift transition-transform group-hover:scale-105">
        <HeartPulse className="h-5 w-5" />
      </span>
      <span className="text-lg">
        HST <span className="text-primary">Clinic</span>
      </span>
    </Link>
  );
}
