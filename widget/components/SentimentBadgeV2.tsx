"use client";

import { cn } from "@/lib/utils";
import { TrendingUp, Minus, TrendingDown } from "lucide-react";
import type { SentimentResult } from "@/lib/types";

interface SentimentBadgeV2Props {
  sentiment: SentimentResult;
  stale: boolean;
}

const labelColors: Record<SentimentResult["label"], string> = {
  positive: "bg-green-500/10 text-green-700 border-green-500/20",
  neutral: "bg-amber-500/10 text-amber-700 border-amber-500/20",
  negative: "bg-orange-500/10 text-orange-700 border-orange-500/20",
  frustrated: "bg-destructive/10 text-destructive border-destructive/20",
};

const TrendIcon: Record<SentimentResult["trend"], React.ComponentType<{ className?: string }>> = {
  escalating: TrendingUp,
  stable: Minus,
  improving: TrendingDown,
};

function intensityFillColor(intensity: number): string {
  if (intensity > 0.7) return "bg-destructive/70";
  if (intensity >= 0.4) return "bg-amber-500/70";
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
