"use client";

import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import type { NextBestAction } from "@/lib/types";

interface NextBestActionsProps {
  actions: NextBestAction[];
  stale: boolean;
}

const priorityColors: Record<NextBestAction["priority"], string> = {
  high: "bg-orange-50 text-orange-700 border-orange-200 dark:bg-orange-500/10 dark:text-orange-400 dark:border-orange-500/20",
  medium: "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/10 dark:text-blue-400 dark:border-blue-500/20",
  low: "bg-muted text-muted-foreground border-border",
};

const priorityDotColors: Record<NextBestAction["priority"], string> = {
  high: "bg-orange-500 dark:bg-orange-400",
  medium: "bg-blue-500 dark:bg-blue-400",
  low: "bg-muted-foreground/40",
};

export function NextBestActions({ actions, stale }: NextBestActionsProps) {
  return (
    <div className={cn("space-y-2", stale && "opacity-60")}>
      {actions.map((action, idx) => (
        <div key={idx} className="flex items-start gap-3 rounded-lg border border-border p-3">
          <span className={cn("mt-1.5 h-2 w-2 rounded-full shrink-0", priorityDotColors[action.priority])} />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium">{action.action}</p>
            <p className="text-xs text-muted-foreground mt-0.5">{action.reason}</p>
          </div>
          <Badge variant="outline" className={cn("text-[11px] shrink-0", priorityColors[action.priority])}>
            {action.priority}
          </Badge>
        </div>
      ))}
    </div>
  );
}
