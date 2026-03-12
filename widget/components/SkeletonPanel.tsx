"use client";

import { Skeleton } from "@/components/ui/skeleton";

export function SkeletonPanel() {
  return (
    <div data-testid="skeleton-panel" className="space-y-4">
      {/* Context card skeleton */}
      <div className="rounded-xl ring-1 ring-foreground/10 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <Skeleton className="h-5 w-32" />
          <Skeleton className="h-5 w-12" />
        </div>
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-3/4" />
      </div>

      {/* Sentiment skeleton */}
      <Skeleton className="h-7 w-36 rounded-full" />

      {/* Suggested responses skeleton */}
      <div className="rounded-xl ring-1 ring-foreground/10 p-4 space-y-2">
        <Skeleton className="h-5 w-40" />
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-12 w-full" />
        ))}
      </div>

      {/* Next best actions skeleton */}
      <div className="rounded-xl ring-1 ring-foreground/10 p-4 space-y-2">
        <Skeleton className="h-5 w-40" />
        {[0, 1].map((i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>

      {/* Summary skeleton */}
      <div className="rounded-xl ring-1 ring-foreground/10 p-4 space-y-2">
        <Skeleton className="h-5 w-24" />
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-4 w-full" />
        ))}
      </div>
    </div>
  );
}
