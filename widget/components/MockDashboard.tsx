"use client";

import { useState } from "react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmotionJourney } from "@/components/EmotionJourney";
import {
  mockContextCard,
  mockEmotionJourney,
  mockSuggestedResponses,
  mockNextBestActions,
} from "@/lib/mock-data";
import type { NextBestAction, SuggestedResponse } from "@/lib/types";

const tierVariant: Record<string, "default" | "secondary" | "outline"> = {
  VIP: "default",
  Returning: "secondary",
  New: "outline",
};

const priorityVariant: Record<
  NextBestAction["priority"],
  "destructive" | "default" | "outline"
> = {
  high: "destructive",
  medium: "default",
  low: "outline",
};

const toneVariant: Record<
  SuggestedResponse["tone"],
  "secondary" | "outline" | "default"
> = {
  empathetic: "secondary",
  professional: "outline",
  casual: "default",
};

export function MockDashboard() {
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);

  function handleCopy(text: string, index: number) {
    navigator.clipboard.writeText(text).then(() => {
      setCopiedIndex(index);
      setTimeout(() => setCopiedIndex(null), 1500);
    });
  }

  return (
    <div className="flex flex-col gap-2 w-full max-w-[380px]">
      {/* Section 1: Customer Info */}
      <Card>
        <CardContent className="p-3">
          {/* Name + tier row */}
          <div className="flex items-center justify-between gap-2 mb-1">
            <span className="text-sm font-semibold">{mockContextCard.name}</span>
            <Badge variant={tierVariant[mockContextCard.inferred_tier] ?? "outline"}>
              {mockContextCard.inferred_tier}
            </Badge>
          </div>
          {/* Past issue summary */}
          <p className="text-xs text-muted-foreground leading-snug mb-2">
            {mockContextCard.past_issue_summary}
          </p>
          {/* Channel history as horizontal badges */}
          <div className="flex flex-wrap gap-1">
            {mockContextCard.channel_history.map((item, idx) => (
              <Badge key={idx} variant="outline" className="text-[10px] capitalize px-1.5 py-0">
                {item.channel}
              </Badge>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Section 2: Emotion Journey */}
      <EmotionJourney journey={mockEmotionJourney} />

      {/* Section 3: Actions & Responses combined */}
      <Card>
        <CardHeader className="pb-1 pt-3 px-3">
          <CardTitle className="text-sm">Suggested Actions</CardTitle>
        </CardHeader>
        <CardContent className="px-3 pb-3">
          {/* Next Best Actions */}
          <ul className="space-y-1.5 mb-3">
            {mockNextBestActions.map((action, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <Badge
                  variant={priorityVariant[action.priority]}
                  className="text-[10px] px-1.5 py-0 mt-0.5 shrink-0"
                >
                  {action.priority}
                </Badge>
                <div className="flex-1 min-w-0">
                  <p className="text-xs font-medium leading-snug">{action.action}</p>
                  <p className="text-[10px] text-muted-foreground leading-snug">
                    {action.reason}
                  </p>
                </div>
              </li>
            ))}
          </ul>

          {/* Separator */}
          <div className="border-t mb-2" />

          {/* Suggested Responses */}
          <div className="space-y-1.5">
            {mockSuggestedResponses.map((response, idx) => (
              <div
                key={idx}
                className="cursor-pointer rounded-md border px-2 py-1.5 hover:bg-muted/50 transition-colors"
                onClick={() => handleCopy(response.text, idx)}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="text-xs leading-snug flex-1">{response.text}</p>
                  <div className="flex items-center gap-1 shrink-0">
                    <Badge
                      variant={toneVariant[response.tone]}
                      className="text-[10px] px-1.5 py-0"
                    >
                      {response.tone}
                    </Badge>
                    {copiedIndex === idx && (
                      <span className="text-[10px] text-muted-foreground">Copied!</span>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
