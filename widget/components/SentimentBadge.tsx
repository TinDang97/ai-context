"use client";

import { cn } from "@/lib/utils";
import type { SentimentResult } from "@/lib/types";

interface SentimentBadgeProps {
  sentiment: SentimentResult;
  stale: boolean;
}

const labelColors: Record<SentimentResult["label"], string> = {
  positive: "bg-green-100 text-green-800 border-green-200",
  neutral: "bg-yellow-100 text-yellow-800 border-yellow-200",
  negative: "bg-orange-100 text-orange-800 border-orange-200",
  frustrated: "bg-red-100 text-red-800 border-red-200",
};

const trendArrow: Record<SentimentResult["trend"], string> = {
  escalating: "↑",
  stable: "→",
  improving: "↓",
};

function intensityLabel(intensity: number): string {
  if (intensity > 0.7) return "Strong";
  if (intensity >= 0.4) return "Moderate";
  return "Mild";
}

export function SentimentBadge({ sentiment, stale }: SentimentBadgeProps) {
  const colorClass = labelColors[sentiment.label];
  const arrow = trendArrow[sentiment.trend];
  const strength = intensityLabel(sentiment.intensity);

  return (
    <div
      data-testid="sentiment-badge"
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium",
        colorClass,
        stale && "opacity-60"
      )}
    >
      <span className="capitalize">{sentiment.label}</span>
      <span>{arrow}</span>
      <span>{strength}</span>
    </div>
  );
}
