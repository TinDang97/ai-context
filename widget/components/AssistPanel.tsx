"use client";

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
      <div className="flex flex-col gap-4 p-5 max-w-3xl mx-auto">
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
    <div className="flex flex-col gap-6 p-5 max-w-3xl mx-auto overflow-y-auto transition-opacity duration-300">
      <DegradedBanner status={status} />

      {contextCard && (
        <section>
          <h3 className="section-label">Customer Context</h3>
          <ContextCard data={contextCard} stale={isStale} />
        </section>
      )}

      {assistData ? (
        <>
          <section>
            <h3 className="section-label">Current Sentiment</h3>
            <SentimentBadge sentiment={assistData.sentiment} stale={isStale} />
          </section>

          <section>
            <h3 className="section-label">Suggested Responses</h3>
            <SuggestedResponses
              responses={assistData.suggested_responses}
              stale={isStale}
            />
          </section>

          <section>
            <h3 className="section-label">Recommended Actions</h3>
            <NextBestActions
              actions={assistData.next_best_actions}
              stale={isStale}
            />
          </section>

          <section>
            <h3 className="section-label">Conversation Summary</h3>
            <ConversationSummary
              summary={assistData.conversation_summary}
              stale={isStale}
            />
          </section>
        </>
      ) : (
        <SkeletonPanel />
      )}
    </div>
  );
}
