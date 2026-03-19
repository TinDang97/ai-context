"use client";

import { PieChart, Pie, Cell } from "recharts";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  ChartLegend,
  ChartLegendContent,
} from "@/components/ui/chart";
import type { ChartConfig } from "@/components/ui/chart";
import type { SentimentPoint } from "@/lib/types";

interface SentimentDistributionPieProps {
  data: SentimentPoint[];
}

const sentimentConfig: ChartConfig = {
  positive: {
    label: "Positive",
    color: "var(--sentiment-positive)",
  },
  neutral: {
    label: "Neutral",
    color: "var(--sentiment-neutral)",
  },
  negative: {
    label: "Negative",
    color: "var(--sentiment-negative)",
  },
  frustrated: {
    label: "Frustrated",
    color: "var(--sentiment-frustrated)",
  },
};

const SENTIMENT_KEYS = ["positive", "neutral", "negative", "frustrated"] as const;

export function SentimentDistributionPie({ data }: SentimentDistributionPieProps) {
  const totals = SENTIMENT_KEYS.reduce(
    (acc, key) => {
      acc[key] = data.reduce((sum, point) => sum + (point[key] ?? 0), 0);
      return acc;
    },
    {} as Record<(typeof SENTIMENT_KEYS)[number], number>
  );

  const totalSum = SENTIMENT_KEYS.reduce((sum, key) => sum + totals[key], 0);

  const isEmpty = totalSum === 0;

  const chartData = SENTIMENT_KEYS.map((key) => ({
    name: key,
    value: totals[key],
    fill: `var(--color-${key})`,
  }));

  return (
    <div
      data-testid="sentiment-distribution-pie"
      className="rounded-lg border border-border bg-card p-4"
    >
      <h3 className="text-sm font-semibold mb-3">Sentiment Distribution</h3>
      {isEmpty ? (
        <p className="text-sm text-muted-foreground">No sentiment data</p>
      ) : (
        <ChartContainer config={sentimentConfig} className="h-[220px] w-full">
          <PieChart accessibilityLayer>
            <Pie
              data={chartData}
              dataKey="value"
              nameKey="name"
              innerRadius={0}
              isAnimationActive={false}
            >
              {chartData.map((entry) => (
                <Cell key={entry.name} fill={`var(--color-${entry.name})`} />
              ))}
            </Pie>
            <ChartTooltip content={<ChartTooltipContent />} />
            <ChartLegend content={<ChartLegendContent />} />
          </PieChart>
        </ChartContainer>
      )}
    </div>
  );
}
