"use client";

import { cn } from "@/lib/utils";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardDescription,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { ContextCardResponse } from "@/lib/types";

interface ContextCardProps {
  data: ContextCardResponse;
  stale: boolean;
}

function tierVariant(tier: string): "default" | "secondary" | "outline" {
  if (tier === "VIP") return "default";
  if (tier === "Returning") return "secondary";
  return "outline";
}

export function ContextCard({ data, stale }: ContextCardProps) {
  return (
    <Card className={cn(stale && "opacity-60")}>
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle>{data.name}</CardTitle>
          <div className="flex items-center gap-2">
            <Badge variant={tierVariant(data.inferred_tier)}>
              {data.inferred_tier}
            </Badge>
            {stale && (
              <Badge variant="outline" className="text-muted-foreground">
                stale
              </Badge>
            )}
          </div>
        </div>
        <CardDescription>{data.past_issue_summary}</CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="space-y-1">
          {data.channel_history.map((item, idx) => (
            <li
              key={idx}
              className="flex items-center gap-2 text-xs text-muted-foreground"
            >
              <span className="capitalize font-medium">{item.channel}</span>
              <span>#{item.conversation_id}</span>
              <span>{new Date(item.timestamp).toLocaleDateString()}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
