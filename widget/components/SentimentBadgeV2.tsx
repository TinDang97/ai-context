"use client";

import { cn } from "@/lib/utils";
import { TrendingUp, Minus, TrendingDown } from "lucide-react";
import type { SentimentResult } from "@/lib/types";

interface SentimentBadgeV2Props {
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

function intensityFillColor(intensity: number): string {
  if (intensity > 0.7) return "bg-sentiment-frustrated/70";
  if (intensity >= 0.4) return "bg-priority-medium/70";
  return "bg-muted-foreground/40";
}

export function SentimentBadgeV2({ sentiment, stale }: SentimentBadgeV2Props) {
  const colorClass = labelColors[sentiment.label];
  const Icon = TrendIcon[sentiment.trend];
  const pct = Math.round(sentiment.intensity * 100);
  const fillColor = intensityFillColor(sentiment.intensity);

  return (
    <div
      data-testid="sentiment-badge"
      className={cn("inline-flex flex-col gap-1", stale && "opacity-60")}
    >
      <div
        className={cn(
          "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium",
          colorClass
        )}
      >
        <span className="capitalize">{sentiment.label}</span>
        <Icon className={cn("h-3 w-3", sentiment.trend === "escalating" && "animate-pulse")} />
      </div>
      <div className="flex items-center gap-1.5">
        <div className="h-1.5 w-20 rounded-full bg-muted overflow-hidden">
          <div
            data-testid="intensity-fill"
            className={cn("h-full rounded-full transition-all duration-300", fillColor)}
            style={{ width: `${pct}%` }}
          />
        </div>
        <span className="text-[10px] tabular-nums text-muted-foreground">{pct}%</span>
      </div>
    </div>
  );
}
