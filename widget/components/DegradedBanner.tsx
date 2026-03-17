"use client";

import { AlertTriangle, Loader2 } from "lucide-react";
import type { AssistStatus } from "@/lib/types";

interface DegradedBannerProps {
  status: AssistStatus;
}

export function DegradedBanner({ status }: DegradedBannerProps) {
  if (status === "live" || status === "idle") {
    return null;
  }

  if (status === "connecting") {
    return (
      <div className="flex items-center gap-2 rounded-lg border border-border bg-muted/50 px-4 py-2 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin shrink-0" />
        AI assist is starting up
      </div>
    );
  }

  return (
    <div className="flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
      <Loader2 className="h-4 w-4 animate-spin shrink-0" />
      Generating AI assist analysis...
    </div>
  );
}
