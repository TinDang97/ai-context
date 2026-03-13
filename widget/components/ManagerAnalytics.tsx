"use client";

import { useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  ChartLegend,
  ChartLegendContent,
} from "@/components/ui/chart";
import type { ChartConfig } from "@/components/ui/chart";
import { useAnalytics } from "@/hooks/useAnalytics";

const volumeConfig: ChartConfig = {
  chat: { label: "Chat", color: "var(--chart-1)" },
  email: { label: "Email", color: "var(--chart-2)" },
  voice: { label: "Voice", color: "var(--chart-3)" },
  other: { label: "Other", color: "var(--chart-4)" },
};

const sentimentConfig: ChartConfig = {
  positive: { label: "Positive", color: "var(--chart-1)" },
  neutral: { label: "Neutral", color: "var(--chart-2)" },
  negative: { label: "Negative", color: "var(--chart-3)" },
  frustrated: { label: "Frustrated", color: "var(--chart-4)" },
};

function formatDate(isoDate: string): string {
  const d = new Date(isoDate);
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export function ManagerAnalytics() {
  const [range, setRange] = useState<"7d" | "30d">("7d");
  const { data, loading, error } = useAnalytics(range);

  return (
    <div className="p-6 space-y-6">
      {/* Date range selector */}
      <div className="flex gap-2">
        <button
          type="button"
          aria-pressed={range === "7d"}
          onClick={() => setRange("7d")}
          className={`px-4 py-1.5 rounded-full text-sm font-medium transition-colors ${
            range === "7d"
              ? "bg-primary text-primary-foreground"
              : "bg-muted text-muted-foreground"
          }`}
        >
          Last 7 days
        </button>
        <button
          type="button"
          aria-pressed={range === "30d"}
          onClick={() => setRange("30d")}
          className={`px-4 py-1.5 rounded-full text-sm font-medium transition-colors ${
            range === "30d"
              ? "bg-primary text-primary-foreground"
              : "bg-muted text-muted-foreground"
          }`}
        >
          Last 30 days
        </button>
      </div>

      {/* Loading state */}
      {loading && (
        <div className="flex items-center justify-center h-32">
          <p className="text-sm text-muted-foreground">Loading analytics...</p>
        </div>
      )}

      {/* Error state */}
      {!loading && error && (
        <div className="flex items-center justify-center h-32">
          <p className="text-sm text-destructive">{error}</p>
        </div>
      )}

      {/* Charts — only render when data is available and not loading */}
      {!loading && !error && data && (
        <>
          {/* Volume chart */}
          <section>
            <h2 className="text-base font-semibold mb-3">
              Conversation Volume by Channel
            </h2>
            <ChartContainer config={volumeConfig} className="min-h-[200px] w-full">
              <BarChart accessibilityLayer data={data.volume}>
                <CartesianGrid vertical={false} />
                <XAxis
                  dataKey="date"
                  tickLine={false}
                  axisLine={false}
                  tickMargin={8}
                  tickFormatter={formatDate}
                />
                <YAxis tickLine={false} axisLine={false} tickMargin={8} />
                <ChartTooltip content={<ChartTooltipContent />} />
                <ChartLegend content={<ChartLegendContent />} />
                <Bar dataKey="chat" stackId="a" fill="var(--color-chat)" />
                <Bar dataKey="email" stackId="a" fill="var(--color-email)" />
                <Bar dataKey="voice" stackId="a" fill="var(--color-voice)" />
                <Bar dataKey="other" stackId="a" fill="var(--color-other)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ChartContainer>
          </section>

          {/* Sentiment chart */}
          <section>
            <h2 className="text-base font-semibold mb-3">Sentiment Trend</h2>
            <ChartContainer config={sentimentConfig} className="min-h-[200px] w-full">
              <BarChart accessibilityLayer data={data.sentiment}>
                <CartesianGrid vertical={false} />
                <XAxis
                  dataKey="date"
                  tickLine={false}
                  axisLine={false}
                  tickMargin={8}
                  tickFormatter={formatDate}
                />
                <YAxis tickLine={false} axisLine={false} tickMargin={8} />
                <ChartTooltip content={<ChartTooltipContent />} />
                <ChartLegend content={<ChartLegendContent />} />
                <Bar dataKey="positive" stackId="a" fill="var(--color-positive)" />
                <Bar dataKey="neutral" stackId="a" fill="var(--color-neutral)" />
                <Bar dataKey="negative" stackId="a" fill="var(--color-negative)" />
                <Bar dataKey="frustrated" stackId="a" fill="var(--color-frustrated)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ChartContainer>
          </section>
        </>
      )}
    </div>
  );
}
