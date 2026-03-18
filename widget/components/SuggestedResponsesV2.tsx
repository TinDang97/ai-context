"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import { Copy, Check } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { SuggestedResponse } from "@/lib/types";

interface SuggestedResponsesV2Props {
  responses: SuggestedResponse[];
  stale: boolean;
}

const toneColors: Record<SuggestedResponse["tone"], string> = {
  empathetic: "bg-violet-500/10 text-violet-700 dark:text-violet-400",
  professional: "bg-blue-500/10 text-blue-700 dark:text-blue-400",
  casual: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400",
};

export function SuggestedResponsesV2({ responses, stale }: SuggestedResponsesV2Props) {
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);

  function handleCopy(text: string, index: number) {
    navigator.clipboard.writeText(text).then(
      () => {
        setCopiedIndex(index);
        setTimeout(() => setCopiedIndex(null), 1500);
      },
      () => {
        /* clipboard access denied — silently ignore in non-secure contexts */
      }
    );
  }

  return (
    <div className={cn("space-y-2", stale && "opacity-60")}>
      {responses.map((response, idx) => (
        <button
          key={idx}
          type="button"
          data-testid="response-card"
          className={cn(
            "group w-full text-left rounded-lg border border-border p-3 cursor-pointer transition-all duration-150",
            "hover:bg-accent/50 hover:border-primary/20",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            idx === 0 && "ring-1 ring-primary/10"
          )}
          onClick={() => handleCopy(response.text, idx)}
        >
          <p className="text-sm leading-relaxed">{response.text}</p>
          <div className="flex items-center justify-between mt-2">
            <Badge variant="secondary" className={cn("text-[11px] border-0", toneColors[response.tone])}>
              {response.tone}
            </Badge>
            <div className={cn(
              "transition-opacity duration-150",
              copiedIndex === idx ? "opacity-100" : "opacity-0 group-hover:opacity-100"
            )}>
              {copiedIndex === idx ? (
                <span className="inline-flex items-center gap-1 text-xs text-sentiment-positive">
                  <Check className="h-3 w-3" /> Copied
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                  <Copy className="h-3 w-3" /> Copy
                </span>
              )}
            </div>
          </div>
        </button>
      ))}
    </div>
  );
}
