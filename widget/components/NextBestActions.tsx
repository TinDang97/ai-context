"use client";

import { cn } from "@/lib/utils";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { NextBestAction } from "@/lib/types";

interface NextBestActionsProps {
  actions: NextBestAction[];
  stale: boolean;
}

const priorityVariant: Record<
  NextBestAction["priority"],
  "destructive" | "default" | "outline"
> = {
  high: "destructive",
  medium: "default",
  low: "outline",
};

export function NextBestActions({ actions, stale }: NextBestActionsProps) {
  return (
    <Card className={cn(stale && "opacity-60")}>
      <CardHeader>
        <CardTitle>Next Best Actions</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="space-y-3">
          {actions.map((action, idx) => (
            <li key={idx} className="flex items-start gap-2">
              <div className="flex-1">
                <p className="text-sm font-medium">{action.action}</p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  {action.reason}
                </p>
              </div>
              <Badge variant={priorityVariant[action.priority]}>
                {action.priority}
              </Badge>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
