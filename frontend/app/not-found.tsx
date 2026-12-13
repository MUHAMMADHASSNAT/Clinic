import Link from "next/link";
import { Compass } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main className="bg-app grid min-h-screen place-items-center p-6 text-center">
      <div>
        <Compass className="mx-auto h-12 w-12 text-primary" aria-hidden />
        <h1 className="mt-4 text-3xl font-bold">Page not found</h1>
        <p className="mt-2 text-muted-foreground">The page you are looking for does not exist.</p>
        <Button asChild className="mt-6"><Link href="/">Back to home</Link></Button>
      </div>
    </main>
  );
}
