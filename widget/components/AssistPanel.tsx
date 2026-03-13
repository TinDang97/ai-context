"use client";

import { cn } from "@/lib/utils";
import type { AssistState } from "@/lib/types";
import { DegradedBanner } from "@/components/DegradedBanner";
import { ContextCard } from "@/components/ContextCard";
import { SentimentBadge } from "@/components/SentimentBadge";
import { SuggestedResponses } from "@/components/SuggestedResponses";
import { NextBestActions } from "@/components/NextBestActions";
import { ConversationSummary } from "@/components/ConversationSummary";
import { SkeletonPanel } from "@/components/SkeletonPanel";

interface AssistPanelProps {
  state: AssistState;
}

export function AssistPanel({ state }: AssistPanelProps) {
  const { status, contextCard, assistData } = state;
  const isStale = status === "stale";

  if (status === "idle") {
    return (
      <div className="flex items-center justify-center h-full">
        <p className="text-sm text-muted-foreground">Select a conversation</p>
      </div>
    );
  }

  if ((status === "connecting" || status === "degraded" || status === "stale") && !contextCard && !assistData) {
    return (
      <div className="flex flex-col gap-4 p-4">
        <DegradedBanner status={status} />
        {status === "connecting" ? (
          <SkeletonPanel />
        ) : (
          <div className="flex items-center justify-center h-40">
            <p className="text-sm text-muted-foreground">
              No assist data available for this conversation
            </p>
          </div>
        )}
      </div>
    );
  }

  return (
    <div
      className={cn(
        "flex flex-col gap-4 p-4 overflow-y-auto transition-opacity duration-300"
      )}
    >
      <DegradedBanner status={status} />

      {contextCard && (
        <ContextCard data={contextCard} stale={isStale} />
      )}

      {assistData ? (
        <>
          <SentimentBadge sentiment={assistData.sentiment} stale={isStale} />
          <SuggestedResponses
            responses={assistData.suggested_responses}
            stale={isStale}
          />
          <NextBestActions
            actions={assistData.next_best_actions}
            stale={isStale}
          />
          <ConversationSummary
            summary={assistData.conversation_summary}
            stale={isStale}
          />
        </>
      ) : (
        <SkeletonPanel />
      )}
    </div>
  );
}
