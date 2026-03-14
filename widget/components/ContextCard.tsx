"use client";

import { cn } from "@/lib/utils";
import {
  Card,
  CardHeader,
  CardContent,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { ContextCardResponse } from "@/lib/types";

interface ContextCardProps {
  data: ContextCardResponse;
  stale: boolean;
}

const tierStyles: Record<string, string> = {
  VIP: "bg-primary/10 text-primary border-primary/20",
  Returning: "bg-secondary text-secondary-foreground border-border",
  New: "bg-transparent text-muted-foreground border-border",
};

function getInitials(name: string): string {
  return name
    .split(" ")
    .map((w) => w[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
}

export function ContextCard({ data, stale }: ContextCardProps) {
  return (
    <Card className={cn(stale && "opacity-60")}>
      <CardHeader className="pb-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-primary/10 text-primary flex items-center justify-center text-sm font-semibold shrink-0">
            {getInitials(data.name)}
          </div>
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-base font-semibold truncate">{data.name}</span>
              <Badge variant="outline" className={cn("text-[11px] shrink-0", tierStyles[data.inferred_tier] || tierStyles.New)}>
                {data.inferred_tier}
              </Badge>
              {stale && (
                <span className="text-[11px] text-muted-foreground">(stale)</span>
              )}
            </div>
            <p className="text-sm text-muted-foreground leading-relaxed line-clamp-2 mt-0.5">
              {data.past_issue_summary}
            </p>
          </div>
        </div>
      </CardHeader>
      <CardContent className="pt-0">
        <div className="flex items-center gap-2 flex-wrap">
          {data.channel_history.map((item, idx) => (
            <span
              key={idx}
              className="inline-flex items-center gap-1 text-[11px] text-muted-foreground bg-muted rounded-md px-2 py-0.5"
            >
              <span className="capitalize font-medium">{item.channel}</span>
              <span>{new Date(item.timestamp).toLocaleDateString()}</span>
            </span>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
