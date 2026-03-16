"use client";

import type { AssistState } from "@/lib/types";
import { MessageSquare } from "lucide-react";
import { ConnectionStatus } from "@/components/ConnectionStatus";
import { EmptyState } from "@/components/EmptyState";
import { DegradedBanner } from "@/components/DegradedBanner";
import { ContextCard } from "@/components/ContextCard";
import { SentimentBadgeV2 } from "@/components/SentimentBadgeV2";
import { SuggestedResponsesV2 } from "@/components/SuggestedResponsesV2";
import { NextBestActionsV2 } from "@/components/NextBestActionsV2";
import { ConversationSummary } from "@/components/ConversationSummary";
import { SkeletonPanel } from "@/components/SkeletonPanel";

interface AssistPanelProps {
  state: AssistState;
}

export function AssistPanel({ state }: AssistPanelProps) {
  const { status, contextCard, assistData } = state;
  const isStale = status === "stale";

  return (
    <div className="flex flex-col h-full">
      {/* Persistent header — always rendered regardless of status */}
      <div className="flex items-center justify-between px-5 py-3 border-b border-border shrink-0">
        <span className="text-sm font-semibold">AI Assist</span>
        <ConnectionStatus status={status} />
      </div>

      {/* Content area */}
      <div className="flex-1 overflow-y-auto">
        {status === "idle" ? (
          <div className="flex items-center justify-center h-full">
            <EmptyState
              icon={MessageSquare}
              title="Select a conversation"
              description="Choose a conversation from the list to see AI-powered insights and suggestions"
            />
          </div>
        ) : (status === "connecting" || status === "degraded" || status === "stale") && !contextCard && !assistData ? (
          <div className="flex flex-col gap-4 p-5 max-w-3xl mx-auto">
            {status === "degraded" && <DegradedBanner status={status} />}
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
        ) : (
          <div className="flex flex-col gap-6 p-5 max-w-3xl mx-auto transition-opacity duration-300">
            {/* DegradedBanner retained only for degraded status as an inline alert */}
            {status === "degraded" && <DegradedBanner status={status} />}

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
                  <SentimentBadgeV2 sentiment={assistData.sentiment} stale={isStale} />
                </section>

                <section>
                  <h3 className="section-label">Suggested Responses</h3>
                  <SuggestedResponsesV2
                    responses={assistData.suggested_responses}
                    stale={isStale}
                  />
                </section>

                <section>
                  <h3 className="section-label">Recommended Actions</h3>
                  <NextBestActionsV2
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
        )}
      </div>
    </div>
  );
}
