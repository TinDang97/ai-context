"use client";

import Link from "next/link";
import { AlertTriangle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { EscalationItem } from "@/lib/types";

interface EscalationFeedProps {
  escalations: EscalationItem[];
  loading: boolean;
}

const sentimentBadgeClass: Record<string, string> = {
  frustrated:
    "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200 border-red-200 dark:border-red-800",
  negative:
    "bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-200 border-orange-200 dark:border-orange-800",
};

const trendIndicator: Record<string, string> = {
  escalating: "↑",
  stable: "→",
  improving: "↓",
};

function EscalationRowSkeleton() {
  return (
    <div className="flex items-center gap-3 py-3 border-b border-border last:border-0">
      <div className="flex-1 space-y-1.5">
        <Skeleton className="h-4 w-32" />
        <Skeleton className="h-3 w-20" />
      </div>
      <Skeleton className="h-5 w-20" />
      <Skeleton className="h-5 w-16" />
    </div>
  );
}

export function EscalationFeed({ escalations, loading }: EscalationFeedProps) {
  return (
    <Card>
      <CardHeader className="pb-2 pt-4 px-4">
        <CardTitle className="text-base flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-destructive" />
          Escalation Feed
        </CardTitle>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        {loading && (
          <div>
            <EscalationRowSkeleton />
            <EscalationRowSkeleton />
            <EscalationRowSkeleton />
          </div>
        )}

        {!loading && escalations.length === 0 && (
          <div className="flex flex-col items-center justify-center py-8 text-center gap-2">
            <AlertTriangle className="h-8 w-8 text-muted-foreground/40" />
            <p className="text-sm text-muted-foreground">
              No escalations right now
            </p>
          </div>
        )}

        {!loading && escalations.length > 0 && (
          <div>
            {escalations.map((item) => {
              const badgeClass =
                sentimentBadgeClass[item.sentiment_label] ??
                "bg-muted text-muted-foreground border-border";
              const trend =
                trendIndicator[item.sentiment_trend] ?? "→";

              return (
                <Link
                  key={item.conversation_id}
                  href={`/dashboard/manager/trends/conversations/${item.conversation_id}`}
                  className="flex items-center gap-3 py-3 border-b border-border last:border-0 hover:bg-muted/50 -mx-1 px-1 rounded transition-colors"
                >
                  {/* Contact name + channel */}
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium truncate">
                      {item.contact_name}
                    </p>
                    <Badge
                      variant="outline"
                      className="mt-0.5 text-xs capitalize"
                    >
                      {item.channel}
                    </Badge>
                  </div>

                  {/* Sentiment badge + intensity bar */}
                  <div className="flex items-center gap-2 shrink-0">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${badgeClass}`}
                    >
                      {item.sentiment_label}
                      <span className="font-bold">{trend}</span>
                    </span>
                    <div className="flex items-center gap-1">
                      <div className="h-1.5 w-14 rounded-full bg-muted overflow-hidden">
                        <div
                          className="h-full rounded-full bg-destructive"
                          style={{
                            width: `${(item.sentiment_intensity * 100).toFixed(0)}%`,
                          }}
                        />
                      </div>
                      <span className="text-xs text-muted-foreground tabular-nums w-8">
                        {(item.sentiment_intensity * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
