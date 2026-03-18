"use client";

import type { AssistStatus } from "@/lib/types";

interface StatusConfig {
  label: string;
  dotClass: string;
  textClass: string;
}

const statusConfig: Record<AssistStatus, StatusConfig> = {
  idle: {
    label: "Idle",
    dotClass: "bg-muted-foreground/40",
    textClass: "text-muted-foreground",
  },
  connecting: {
    label: "Connecting",
    dotClass: "bg-priority-medium animate-pulse",
    textClass: "text-priority-medium",
  },
  live: {
    label: "Live",
    dotClass: "bg-sentiment-positive",
    textClass: "text-sentiment-positive",
  },
  stale: {
    label: "Stale",
    dotClass: "bg-priority-medium",
    textClass: "text-priority-medium",
  },
  degraded: {
    label: "Degraded",
    dotClass: "bg-destructive",
    textClass: "text-destructive",
  },
};

interface ConnectionStatusProps {
  status: AssistStatus;
}

export function ConnectionStatus({ status }: ConnectionStatusProps) {
  const config = statusConfig[status];

  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={`h-2 w-2 rounded-full shrink-0 ${config.dotClass}`} />
      <span className={`text-xs font-medium ${config.textClass}`}>
        {config.label}
      </span>
    </span>
  );
}
