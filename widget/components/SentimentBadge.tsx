"use client";

import { cn } from "@/lib/utils";
import { TrendingUp, Minus, TrendingDown } from "lucide-react";
import type { SentimentResult } from "@/lib/types";

interface SentimentBadgeProps {
  sentiment: SentimentResult;
  stale: boolean;
}

const labelColors: Record<SentimentResult["label"], string> = {
  positive: "bg-green-50 text-green-700 border-green-200 dark:bg-green-500/10 dark:text-green-400 dark:border-green-500/20",
  neutral: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/10 dark:text-amber-400 dark:border-amber-500/20",
  negative: "bg-orange-50 text-orange-700 border-orange-200 dark:bg-orange-500/10 dark:text-orange-400 dark:border-orange-500/20",
  frustrated: "bg-red-50 text-red-700 border-red-200 dark:bg-red-500/10 dark:text-red-400 dark:border-red-500/20",
};

const TrendIcon: Record<SentimentResult["trend"], React.ComponentType<{ className?: string }>> = {
  escalating: TrendingUp,
  stable: Minus,
  improving: TrendingDown,
};

function intensityLabel(intensity: number): string {
  if (intensity > 0.7) return "Strong";
  if (intensity >= 0.4) return "Moderate";
  return "Mild";
}

export function SentimentBadge({ sentiment, stale }: SentimentBadgeProps) {
  const colorClass = labelColors[sentiment.label];
  const Icon = TrendIcon[sentiment.trend];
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
      <Icon className={cn("h-3 w-3", sentiment.trend === "escalating" && "animate-pulse")} />
      <span>{strength}</span>
    </div>
  );
}
