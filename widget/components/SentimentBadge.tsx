"use client";

import { cn } from "@/lib/utils";
import { TrendingUp, Minus, TrendingDown } from "lucide-react";
import type { SentimentResult } from "@/lib/types";

interface SentimentBadgeProps {
  sentiment: SentimentResult;
  stale: boolean;
}

const labelColors: Record<SentimentResult["label"], string> = {
  positive: "bg-sentiment-positive/10 text-sentiment-positive border-sentiment-positive/20",
  neutral: "bg-sentiment-neutral/10 text-sentiment-neutral border-sentiment-neutral/20",
  negative: "bg-sentiment-negative/10 text-sentiment-negative border-sentiment-negative/20",
  frustrated: "bg-sentiment-frustrated/10 text-sentiment-frustrated border-sentiment-frustrated/20",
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
