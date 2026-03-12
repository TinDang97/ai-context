"use client";

import { cn } from "@/lib/utils";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";

interface ConversationSummaryProps {
  summary: string[];
  stale: boolean;
}

export function ConversationSummary({ summary, stale }: ConversationSummaryProps) {
  return (
    <Card className={cn(stale && "opacity-60")}>
      <CardHeader>
        <CardTitle>Summary</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="space-y-1.5">
          {summary.map((point, idx) => (
            <li key={idx} className="flex items-start gap-2 text-sm">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-muted-foreground" />
              <span>{point}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
