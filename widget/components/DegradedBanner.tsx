"use client";

import type { AssistStatus } from "@/lib/types";

interface DegradedBannerProps {
  status: AssistStatus;
}

export function DegradedBanner({ status }: DegradedBannerProps) {
  if (status === "live" || status === "idle") {
    return null;
  }

  const message =
    status === "connecting"
      ? "AI assist is starting up"
      : "AI assist temporarily unavailable";

  return (
    <div className="rounded-lg border bg-amber-50 border-amber-200 px-4 py-2 text-amber-800 text-sm">
      {message}
    </div>
  );
}
