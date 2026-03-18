"use client";

import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import type { NextBestAction } from "@/lib/types";

interface NextBestActionsV2Props {
  actions: NextBestAction[];
  stale: boolean;
}

const priorityCardStyles: Record<NextBestAction["priority"], string> = {
  high: "border-l-4 border-l-priority-high bg-priority-high/5",
  medium: "border-l-4 border-l-priority-medium bg-transparent",
  low: "border-l border-muted-foreground/30 bg-transparent opacity-70",
};

const priorityBadgeStyles: Record<NextBestAction["priority"], string> = {
  high: "bg-priority-high/10 text-priority-high border-priority-high/20",
  medium: "bg-priority-medium/10 text-priority-medium border-priority-medium/20",
  low: "bg-muted text-muted-foreground border-border",
};

const priorityDotColors: Record<NextBestAction["priority"], string> = {
  high: "bg-priority-high",
  medium: "bg-priority-medium",
  low: "bg-muted-foreground/40",
};

export function NextBestActionsV2({ actions, stale }: NextBestActionsV2Props) {
  return (
    <div className={cn("space-y-2", stale && "opacity-60")}>
      {actions.map((action, idx) => (
        <div
          key={idx}
          data-priority={action.priority}
          className={cn(
            "flex items-start gap-3 rounded-lg border border-border p-3",
            priorityCardStyles[action.priority]
          )}
        >
          <span className={cn("mt-1.5 h-2 w-2 rounded-full shrink-0", priorityDotColors[action.priority])} />
          <div className="flex-1 min-w-0">
            <p className={cn("text-sm", action.priority === "high" ? "font-semibold" : "font-medium")}>
              {action.action}
            </p>
            <p className="text-xs text-muted-foreground mt-0.5">{action.reason}</p>
          </div>
          <Badge variant="outline" className={cn("text-[11px] shrink-0", priorityBadgeStyles[action.priority])}>
            {action.priority}
          </Badge>
        </div>
      ))}
    </div>
  );
}
