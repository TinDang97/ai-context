"use client";

import { AreaChart, Area, XAxis, YAxis, CartesianGrid } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
} from "@/components/ui/chart";
import type { ChartConfig } from "@/components/ui/chart";
import type { SentimentResult } from "@/lib/types";

type JourneyPoint = SentimentResult & { messageIndex: number };

interface SentimentAreaTimelineProps {
  journey: JourneyPoint[];
}

const sentimentColor: Record<SentimentResult["label"], string> = {
  positive: "var(--sentiment-positive)",
  neutral: "var(--sentiment-neutral)",
  negative: "var(--sentiment-negative)",
  frustrated: "var(--sentiment-frustrated)",
};

export function SentimentAreaTimeline({ journey }: SentimentAreaTimelineProps) {
  if (journey.length === 0) {
    return (
      <Card data-testid="sentiment-area-timeline">
        <CardHeader className="pb-2 pt-3 px-3">
          <CardTitle className="text-sm">Emotion Journey</CardTitle>
        </CardHeader>
        <CardContent className="px-3 pb-3">
          <p className="text-sm text-muted-foreground">No emotion data</p>
        </CardContent>
      </Card>
    );
  }

  const lastLabel = journey[journey.length - 1].label;
  const color = sentimentColor[lastLabel];

  const chartConfig: ChartConfig = {
    intensity: {
      label: "Intensity",
      color,
    },
  };

  const chartData = journey.map((point) => ({
    message: point.messageIndex,
    intensity: point.intensity,
  }));

  return (
    <Card data-testid="sentiment-area-timeline">
      <CardHeader className="pb-2 pt-3 px-3">
        <CardTitle className="text-sm">Emotion Journey</CardTitle>
      </CardHeader>
      <CardContent className="px-3 pb-3">
        <ChartContainer config={chartConfig} className="h-[180px] w-full">
          <AreaChart accessibilityLayer data={chartData}>
            <CartesianGrid vertical={false} />
            <XAxis
              dataKey="message"
              tickLine={false}
              axisLine={false}
              tickMargin={8}
              label={{ value: "Message", position: "insideBottom", offset: -2, fontSize: 11 }}
            />
            <YAxis
              domain={[0, 1]}
              tickLine={false}
              axisLine={false}
              tickMargin={8}
              tickCount={3}
              label={{ value: "Intensity", angle: -90, position: "insideLeft", fontSize: 11 }}
            />
            <ChartTooltip content={<ChartTooltipContent />} />
            <Area
              type="monotone"
              dataKey="intensity"
              stroke="var(--color-intensity)"
              fill="var(--color-intensity)"
              fillOpacity={0.3}
              isAnimationActive={false}
            />
          </AreaChart>
        </ChartContainer>
      </CardContent>
    </Card>
  );
}
