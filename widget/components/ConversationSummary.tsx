"use client";

import { cn } from "@/lib/utils";

interface ConversationSummaryProps {
  summary: string[];
  stale: boolean;
}

export function ConversationSummary({ summary, stale }: ConversationSummaryProps) {
  return (
    <div className={cn("rounded-lg border border-border p-3", stale && "opacity-60")}>
      <ul className="space-y-1.5">
        {summary.map((point, idx) => (
          <li key={idx} className="flex items-start gap-2 text-sm leading-relaxed">
            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-primary/40" />
            <span>{point}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
