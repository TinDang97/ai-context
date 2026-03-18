"use client";

import { useState } from "react";
import type { AssistState } from "@/lib/types";
import { MessageSquare, RefreshCw } from "lucide-react";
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
  onRefresh?: () => Promise<void>;
}

export function AssistPanel({ state, onRefresh }: AssistPanelProps) {
  const { status, contextCard, assistData } = state;
  const isStale = status === "stale";
  const [refreshing, setRefreshing] = useState(false);

  const handleRefresh = async () => {
    if (!onRefresh || refreshing) return;
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setTimeout(() => setRefreshing(false), 2000);
    }
  };

  const canRefresh = onRefresh && status !== "idle" && status !== "connecting";

  return (
    <div className="flex flex-col h-full">
      {/* Persistent header — always rendered regardless of status */}
      <div className="flex items-center justify-between px-5 py-3 border-b border-border shrink-0">
        <span className="text-sm font-semibold">AI Assist</span>
        <div className="flex items-center gap-2">
          {canRefresh && (
            <button
              onClick={handleRefresh}
              disabled={refreshing}
              className="p-1 rounded-md text-muted-foreground hover:text-foreground hover:bg-accent transition-colors disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              title="Refresh assist analysis"
              aria-label="Refresh assist analysis"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            </button>
          )}
          <ConnectionStatus status={status} />
        </div>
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
