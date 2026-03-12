"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { SuggestedResponse } from "@/lib/types";

interface SuggestedResponsesProps {
  responses: SuggestedResponse[];
  stale: boolean;
}

const toneVariant: Record<
  SuggestedResponse["tone"],
  "secondary" | "outline" | "default"
> = {
  empathetic: "secondary",
  professional: "outline",
  casual: "default",
};

export function SuggestedResponses({ responses, stale }: SuggestedResponsesProps) {
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);

  function handleCopy(text: string, index: number) {
    navigator.clipboard.writeText(text).then(() => {
      setCopiedIndex(index);
      setTimeout(() => setCopiedIndex(null), 1500);
    });
  }

  return (
    <div className={cn("space-y-2", stale && "opacity-60")}>
      {responses.map((response, idx) => (
        <Card
          key={idx}
          data-testid="response-card"
          className="cursor-pointer hover:bg-muted/50 transition-colors"
          onClick={() => handleCopy(response.text, idx)}
        >
          <CardContent className="pt-4 pb-3">
            <div className="flex items-start justify-between gap-2">
              <p className="text-sm leading-snug flex-1">{response.text}</p>
              <div className="flex items-center gap-1 shrink-0">
                <Badge variant={toneVariant[response.tone]}>
                  {response.tone}
                </Badge>
                {copiedIndex === idx && (
                  <span className="text-xs text-muted-foreground">Copied!</span>
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
