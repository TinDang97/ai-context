"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { KpiSummary } from "@/lib/types";

interface TrendKpiRowProps {
  kpi: KpiSummary | null;
  loading: boolean;
}

function KpiSkeleton() {
  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="h-4 w-32 rounded bg-muted animate-pulse" />
      </CardHeader>
      <CardContent>
        <div className="h-8 w-16 rounded bg-muted animate-pulse" />
      </CardContent>
    </Card>
  );
}

export function TrendKpiRow({ kpi, loading }: TrendKpiRowProps) {
  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        <KpiSkeleton />
        <KpiSkeleton />
        <KpiSkeleton />
      </div>
    );
  }

  const negFrustratedPct =
    kpi && kpi.total_today > 0
      ? ((kpi.negative_or_frustrated_count / kpi.total_today) * 100).toFixed(
          1
        ) + "%"
      : "---";

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-medium text-muted-foreground">
            Conversations Today
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="tabular-nums text-3xl font-bold">
            {kpi?.total_today ?? 0}
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-medium text-muted-foreground">
            Frustrated
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="tabular-nums text-3xl font-bold text-destructive">
            {kpi?.frustrated_count ?? 0}
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-medium text-muted-foreground">
            Negative + Frustrated %
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="tabular-nums text-3xl font-bold">{negFrustratedPct}</p>
        </CardContent>
      </Card>
    </div>
  );
}
