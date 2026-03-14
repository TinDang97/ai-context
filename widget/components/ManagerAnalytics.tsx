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
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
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
    <div className="p-6 space-y-5 max-w-5xl mx-auto">
      {/* Date range selector -- segmented control */}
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

      {loading && (
        <div className="flex items-center justify-center h-32">
          <p className="text-sm text-muted-foreground">Loading analytics...</p>
        </div>
      )}

      {!loading && error && (
        <div className="flex items-center justify-center h-32">
          <p className="text-sm text-destructive">{error}</p>
        </div>
      )}

      {!loading && !error && data && (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Conversation Volume by Channel</CardTitle>
            </CardHeader>
            <CardContent>
              <ChartContainer config={volumeConfig} className="h-[220px] w-full">
                <BarChart accessibilityLayer data={data.volume}>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="date" tickLine={false} axisLine={false} tickMargin={8} tickFormatter={formatDate} />
                  <YAxis tickLine={false} axisLine={false} tickMargin={8} />
                  <ChartTooltip content={<ChartTooltipContent />} />
                  <ChartLegend content={<ChartLegendContent />} />
                  <Bar dataKey="chat" stackId="a" fill="var(--color-chat)" />
                  <Bar dataKey="email" stackId="a" fill="var(--color-email)" />
                  <Bar dataKey="voice" stackId="a" fill="var(--color-voice)" />
                  <Bar dataKey="other" stackId="a" fill="var(--color-other)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ChartContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Sentiment Trend</CardTitle>
            </CardHeader>
            <CardContent>
              <ChartContainer config={sentimentConfig} className="h-[220px] w-full">
                <BarChart accessibilityLayer data={data.sentiment}>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="date" tickLine={false} axisLine={false} tickMargin={8} tickFormatter={formatDate} />
                  <YAxis tickLine={false} axisLine={false} tickMargin={8} />
                  <ChartTooltip content={<ChartTooltipContent />} />
                  <ChartLegend content={<ChartLegendContent />} />
                  <Bar dataKey="positive" stackId="a" fill="var(--color-positive)" />
                  <Bar dataKey="neutral" stackId="a" fill="var(--color-neutral)" />
                  <Bar dataKey="negative" stackId="a" fill="var(--color-negative)" />
                  <Bar dataKey="frustrated" stackId="a" fill="var(--color-frustrated)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ChartContainer>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
