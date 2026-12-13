import { WifiOff } from "lucide-react";

export const metadata = { title: "You are offline" };

export default function Offline() {
  return (
    <main className="bg-app grid min-h-screen place-items-center p-6 text-center">
      <div className="max-w-sm">
        <div className="mx-auto grid h-16 w-16 place-items-center rounded-2xl bg-primary/10 text-primary"><WifiOff className="h-8 w-8" /></div>
        <h1 className="mt-5 text-2xl font-bold">You&apos;re offline</h1>
        <p className="mt-2 text-muted-foreground">HST Clinic needs an internet connection to talk to Codi and load your reports. Please check your connection and try again.</p>
        <a href="/" className="mt-6 inline-flex h-11 items-center rounded-xl bg-primary px-5 text-sm font-semibold text-primary-foreground">Try again</a>
        <p className="mt-6 text-xs text-muted-foreground">In an emergency, call your local emergency number.</p>
      </div>
    </main>
  );
}
