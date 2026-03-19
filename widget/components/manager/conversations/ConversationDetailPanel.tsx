"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { SentimentAreaTimeline } from "@/components/charts";
import { ConversationSummary } from "@/components/ConversationSummary";
import type { ConversationDetail } from "@/lib/types";
import type { SentimentResult } from "@/lib/types";

interface ConversationDetailPanelProps {
  detail: ConversationDetail;
}

const sentimentColors: Record<string, string> = {
  positive: "bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200",
  neutral: "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200",
  negative: "bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-200",
  frustrated: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
};

const trendArrow: Record<string, string> = {
  escalating: "↑",
  stable: "→",
  improving: "↓",
};

function formatDateTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function ConversationDetailPanel({ detail }: ConversationDetailPanelProps) {
  const { contact, channel, started_at, messages, analysis } = detail;

  // Build emotion journey from messages using final analysis sentiment
  const journey: Array<SentimentResult & { messageIndex: number }> = messages.map(
    (_, idx) => ({
      label: (analysis.final_sentiment || "neutral") as SentimentResult["label"],
      intensity: analysis.sentiment_intensity ?? 0.5,
      trend: (analysis.sentiment_trend || "stable") as SentimentResult["trend"],
      messageIndex: idx + 1,
    })
  );

  const sentimentBadgeClass =
    sentimentColors[analysis.final_sentiment ?? "neutral"] ??
    sentimentColors["neutral"];

  return (
    <div className="space-y-4">
      {/* Header */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <CardTitle className="text-lg">{contact.name}</CardTitle>
              {contact.email && (
                <p className="text-sm text-muted-foreground">{contact.email}</p>
              )}
            </div>
            <div className="flex items-center gap-2">
              <Badge variant="outline" className="capitalize">
                {channel}
              </Badge>
              <span className="text-xs text-muted-foreground">
                {formatDateTime(started_at)}
              </span>
            </div>
          </div>
        </CardHeader>
      </Card>

      {/* Analysis section */}
      <Card>
        <CardHeader className="pb-2 pt-3 px-4">
          <CardTitle className="text-sm">Analysis</CardTitle>
        </CardHeader>
        <CardContent className="px-4 pb-4">
          <div className="flex flex-wrap gap-3 items-center">
            {/* Sentiment badge */}
            {analysis.final_sentiment && (
              <div className="flex items-center gap-1.5">
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${sentimentBadgeClass}`}
                >
                  {analysis.final_sentiment}
                  {analysis.sentiment_trend && (
                    <span>{trendArrow[analysis.sentiment_trend] ?? "→"}</span>
                  )}
                </span>
                {analysis.sentiment_intensity !== null && (
                  <div className="flex items-center gap-1">
                    <div className="h-1.5 w-20 rounded-full bg-muted overflow-hidden">
                      <div
                        className="h-full rounded-full bg-current"
                        style={{
                          width: `${(analysis.sentiment_intensity * 100).toFixed(0)}%`,
                        }}
                      />
                    </div>
                    <span className="text-xs text-muted-foreground">
                      {(analysis.sentiment_intensity * 100).toFixed(0)}%
                    </span>
                  </div>
                )}
              </div>
            )}

            {/* Issue category */}
            {analysis.issue_category && (
              <Badge variant="secondary" className="capitalize">
                {analysis.issue_category}
              </Badge>
            )}

            {/* Intent */}
            {analysis.intent && (
              <span className="text-xs text-muted-foreground">
                Intent: <span className="text-foreground">{analysis.intent.replace(/_/g, " ")}</span>
              </span>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Emotion Journey */}
      {journey.length > 0 && <SentimentAreaTimeline journey={journey} />}

      {/* Key Facts */}
      {analysis.key_facts.length > 0 && (
        <Card>
          <CardHeader className="pb-2 pt-3 px-4">
            <CardTitle className="text-sm">Key Facts</CardTitle>
          </CardHeader>
          <CardContent className="px-4 pb-4">
            <div className="flex flex-wrap gap-2">
              {analysis.key_facts.map((fact, idx) => (
                <Badge key={idx} variant="outline" className="text-xs">
                  {fact}
                </Badge>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Conversation Summary */}
      {analysis.conversation_summary.length > 0 && (
        <Card>
          <CardHeader className="pb-2 pt-3 px-4">
            <CardTitle className="text-sm">Summary</CardTitle>
          </CardHeader>
          <CardContent className="px-4 pb-4">
            <ConversationSummary
              summary={analysis.conversation_summary}
              stale={false}
            />
          </CardContent>
        </Card>
      )}

      {/* Message Thread */}
      <Card>
        <CardHeader className="pb-2 pt-3 px-4">
          <CardTitle className="text-sm">
            Message Thread ({messages.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="px-4 pb-4">
          <div className="space-y-3">
            {messages.map((msg, idx) => {
              const isAgent = msg.role === "agent";
              return (
                <div
                  key={idx}
                  className={`flex ${isAgent ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[75%] rounded-lg px-3 py-2 text-sm ${
                      isAgent
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted text-foreground"
                    }`}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-xs font-medium capitalize opacity-75">
                        {msg.role}
                      </span>
                      <span className="text-xs opacity-50">
                        {formatDateTime(msg.timestamp)}
                      </span>
                    </div>
                    <p className="leading-relaxed">{msg.content}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
