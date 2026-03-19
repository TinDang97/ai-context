"use client";

import { useState } from "react";
import {
  BarChart,
  Bar,
  AreaChart,
  Area,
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
import { cn } from "@/lib/utils";
import { useAnalytics } from "@/hooks/useAnalytics";
import { useAnalyticsSummary } from "@/hooks/useAnalyticsSummary";
import { useEscalations } from "@/hooks/useEscalations";
import { TrendKpiRow } from "@/components/manager/trends/TrendKpiRow";
import { TopIssuesChart } from "@/components/manager/trends/TopIssuesChart";
import { EscalationFeed } from "@/components/manager/trends/EscalationFeed";
import { SentimentDistributionPie, ChannelBreakdownDonut } from "@/components/charts";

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

export default function TrendsPage() {
  const [range, setRange] = useState<"7d" | "30d">("7d");
  const { data: summaryData, loading: summaryLoading } = useAnalyticsSummary();
  const { data: analyticsData, loading: analyticsLoading, error: analyticsError } = useAnalytics(range);
  const { data: escalationsData, loading: escalationsLoading } = useEscalations();

  return (
    <div className="p-6 space-y-5 max-w-5xl mx-auto overflow-y-auto h-full">
      {/* KPI strip */}
      <TrendKpiRow kpi={summaryData?.kpi ?? null} loading={summaryLoading} />

      {/* Date range selector */}
      <div
        role="tablist"
        className="bg-muted rounded-lg p-0.5 inline-flex items-center gap-0.5"
      >
        {(["7d", "30d"] as const).map((r) => (
          <button
            key={r}
            role="tab"
            aria-selected={range === r}
            onClick={() => setRange(r)}
            className={cn(
              "px-4 py-1.5 rounded-md text-sm font-medium transition-all duration-150",
              range === r
                ? "bg-card text-foreground shadow-sm ring-1 ring-border"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            {r === "7d" ? "Last 7 days" : "Last 30 days"}
          </button>
        ))}
      </div>

      {analyticsLoading && (
        <div className="flex items-center justify-center h-32">
          <p className="text-sm text-muted-foreground">Loading charts...</p>
        </div>
      )}

      {!analyticsLoading && analyticsError && (
        <div className="flex items-center justify-center h-32">
          <p className="text-sm text-destructive">{analyticsError}</p>
        </div>
      )}

      {!analyticsLoading && !analyticsError && analyticsData && (
        <>
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {/* Volume chart */}
          <div className="rounded-lg border border-border bg-card p-4">
            <h3 className="text-sm font-semibold mb-3">Conversation Volume by Channel</h3>
            <ChartContainer config={volumeConfig} className="h-[220px] w-full">
              <BarChart accessibilityLayer data={analyticsData.volume}>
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
                <Bar dataKey="chat" stackId="a" fill="var(--color-chat)" isAnimationActive={false} />
                <Bar dataKey="email" stackId="a" fill="var(--color-email)" isAnimationActive={false} />
                <Bar dataKey="voice" stackId="a" fill="var(--color-voice)" isAnimationActive={false} />
                <Bar dataKey="other" stackId="a" fill="var(--color-other)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ChartContainer>
          </div>

          {/* Sentiment chart */}
          <div className="rounded-lg border border-border bg-card p-4">
            <h3 className="text-sm font-semibold mb-3">Sentiment Trend</h3>
            <ChartContainer config={sentimentConfig} className="h-[220px] w-full">
              <AreaChart accessibilityLayer data={analyticsData.sentiment}>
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
                <Area type="monotone" dataKey="positive" stackId="1" stroke="var(--color-positive)" fill="var(--color-positive)" fillOpacity={0.3} isAnimationActive={false} />
                <Area type="monotone" dataKey="neutral" stackId="1" stroke="var(--color-neutral)" fill="var(--color-neutral)" fillOpacity={0.3} isAnimationActive={false} />
                <Area type="monotone" dataKey="negative" stackId="1" stroke="var(--color-negative)" fill="var(--color-negative)" fillOpacity={0.3} isAnimationActive={false} />
                <Area type="monotone" dataKey="frustrated" stackId="1" stroke="var(--color-frustrated)" fill="var(--color-frustrated)" fillOpacity={0.4} isAnimationActive={false} />
              </AreaChart>
            </ChartContainer>
          </div>
        </div>

        {/* Distribution charts */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <SentimentDistributionPie data={analyticsData.sentiment} />
          <ChannelBreakdownDonut data={analyticsData.volume} />
        </div>
        </>
      )}

      {/* Top issues chart */}
      <TopIssuesChart
        issues={summaryData?.top_issues ?? []}
        loading={summaryLoading}
      />

      {/* Escalation feed */}
      <EscalationFeed
        escalations={escalationsData?.escalations ?? []}
        loading={escalationsLoading}
      />
    </div>
  );
}
