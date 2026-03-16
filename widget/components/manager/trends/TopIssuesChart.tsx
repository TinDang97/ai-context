"use client";

import { Bar, BarChart, XAxis, YAxis, CartesianGrid } from "recharts";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
} from "@/components/ui/chart";
import type { ChartConfig } from "@/components/ui/chart";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { TopIssue } from "@/lib/types";

interface TopIssuesChartProps {
  issues: TopIssue[];
  loading: boolean;
}

const topIssuesConfig: ChartConfig = {
  frequency: { label: "Frequency", color: "var(--chart-1)" },
};

export function TopIssuesChart({ issues, loading }: TopIssuesChartProps) {
  if (loading) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Top Issues</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {[1, 2, 3, 4, 5].map((i) => (
              <div key={i} className="flex items-center gap-3">
                <div className="h-4 w-24 rounded bg-muted animate-pulse" />
                <div
                  className="h-4 rounded bg-muted animate-pulse"
                  style={{ width: `${(6 - i) * 15}%` }}
                />
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    );
  }

  if (issues.length === 0) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Top Issues</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">
            No issue data available.
          </p>
        </CardContent>
      </Card>
    );
  }

  const chartHeight = Math.max(issues.length * 48, 120);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Top Issues</CardTitle>
      </CardHeader>
      <CardContent>
        <ChartContainer
          config={topIssuesConfig}
          style={{ height: `${chartHeight}px` }}
          className="w-full"
        >
          <BarChart
            accessibilityLayer
            data={issues}
            layout="vertical"
            margin={{ left: 0, right: 16, top: 4, bottom: 4 }}
          >
            <CartesianGrid horizontal={false} />
            <XAxis type="number" tickLine={false} axisLine={false} tickMargin={8} />
            <YAxis
              type="category"
              dataKey="issue_category"
              tickLine={false}
              axisLine={false}
              tickMargin={8}
              width={100}
            />
            <ChartTooltip content={<ChartTooltipContent />} />
            <Bar
              dataKey="frequency"
              fill="var(--color-frequency)"
              radius={[0, 4, 4, 0]}
              isAnimationActive={false}
            />
          </BarChart>
        </ChartContainer>
      </CardContent>
    </Card>
  );
}
