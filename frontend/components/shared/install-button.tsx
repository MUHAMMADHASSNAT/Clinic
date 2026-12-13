"use client";
import { useState } from "react";
import { Download, Share, SquarePlus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useInstallPrompt } from "@/hooks/use-install-prompt";
import { cn } from "@/lib/utils";

/** "Install app" button. Hidden when the app is already installed or the browser can't install it. */
export function InstallButton({ className, compact = false }: { className?: string; compact?: boolean }) {
  const { canInstall, showIOSHint, install } = useInstallPrompt();
  const [iosOpen, setIosOpen] = useState(false);
  if (!canInstall && !showIOSHint) return null;

  async function onClick() {
    if (canInstall) {
      if (await install()) toast.success("HST Clinic installed", { description: "Open it from your home screen or app list." });
    } else {
      setIosOpen(true);
    }
  }

  return (
    <>
      <Button variant="outline" size={compact ? "icon" : "sm"} onClick={onClick} className={cn(className)} aria-label="Install the HST Clinic app">
        <Download />{!compact && <span>Install app</span>}
      </Button>
      <Dialog open={iosOpen} onOpenChange={setIosOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Install HST Clinic</DialogTitle>
            <DialogDescription>Add the app to your home screen in two taps.</DialogDescription>
          </DialogHeader>
          <ol className="space-y-3 text-sm">
            <li className="flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-xl bg-secondary"><Share className="h-4 w-4" /></span> Tap the <b>Share</b> button in Safari.</li>
            <li className="flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-xl bg-secondary"><SquarePlus className="h-4 w-4" /></span> Choose <b>Add to Home Screen</b>.</li>
          </ol>
        </DialogContent>
      </Dialog>
    </>
  );
}
