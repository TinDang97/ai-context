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
import type { VolumePoint } from "@/lib/types";

interface ChannelBreakdownDonutProps {
  data: VolumePoint[];
}

const channelConfig: ChartConfig = {
  chat: {
    label: "Chat",
    color: "var(--chart-1)",
  },
  email: {
    label: "Email",
    color: "var(--chart-2)",
  },
  voice: {
    label: "Voice",
    color: "var(--chart-3)",
  },
  other: {
    label: "Other",
    color: "var(--chart-4)",
  },
};

const CHANNEL_KEYS = ["chat", "email", "voice", "other"] as const;

export function ChannelBreakdownDonut({ data }: ChannelBreakdownDonutProps) {
  const totals = CHANNEL_KEYS.reduce(
    (acc, key) => {
      acc[key] = data.reduce((sum, point) => sum + (point[key] ?? 0), 0);
      return acc;
    },
    {} as Record<(typeof CHANNEL_KEYS)[number], number>
  );

  const totalSum = CHANNEL_KEYS.reduce((sum, key) => sum + totals[key], 0);

  const isEmpty = totalSum === 0;

  const chartData = CHANNEL_KEYS.map((key) => ({
    name: key,
    value: totals[key],
  }));

  return (
    <div
      data-testid="channel-breakdown-donut"
      className="rounded-lg border border-border bg-card p-4"
    >
      <h3 className="text-sm font-semibold mb-3">Channel Breakdown</h3>
      {isEmpty ? (
        <p className="text-sm text-muted-foreground">No channel data</p>
      ) : (
        <ChartContainer config={channelConfig} className="h-[220px] w-full">
          <PieChart accessibilityLayer>
            <Pie
              data={chartData}
              dataKey="value"
              nameKey="name"
              innerRadius="50%"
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
