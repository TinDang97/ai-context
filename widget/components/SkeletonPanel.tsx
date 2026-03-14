"use client";

import { Skeleton } from "@/components/ui/skeleton";

export function SkeletonPanel() {
  return (
    <div data-testid="skeleton-panel" className="space-y-4">
      {/* Context card skeleton */}
      <div className="rounded-lg border border-border p-4 space-y-3">
        <div className="flex items-center gap-3">
          <Skeleton className="h-10 w-10 rounded-full animate-pulse" />
          <div className="space-y-2 flex-1">
            <Skeleton className="h-5 w-32" />
            <Skeleton className="h-4 w-full" />
          </div>
        </div>
      </div>

      {/* Sentiment skeleton */}
      <Skeleton className="h-7 w-36 rounded-full" />

      {/* Suggested responses skeleton */}
      <div className="space-y-2">
        {[0, 1, 2].map((i) => (
          <div key={i} className="rounded-lg border border-border p-3 space-y-2">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-3/4" />
          </div>
        ))}
      </div>

      {/* Next best actions skeleton */}
      <div className="space-y-2">
        {[0, 1].map((i) => (
          <div key={i} className="rounded-lg border border-border p-3">
            <Skeleton className="h-4 w-2/3" />
          </div>
        ))}
      </div>

      {/* Summary skeleton */}
      <div className="rounded-lg border border-border p-3 space-y-2">
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-4 w-full" />
        ))}
      </div>
    </div>
  );
}
