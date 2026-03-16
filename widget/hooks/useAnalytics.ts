"use client";

import { useState, useEffect, useRef } from "react";
import type { AnalyticsData } from "@/lib/types";

interface UseAnalyticsResult {
  data: AnalyticsData | null;
  loading: boolean;
  error: string | null;
}

const POLL_INTERVAL_MS = 30_000;

export function useAnalytics(range: "7d" | "30d" = "7d"): UseAnalyticsResult {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const cancelledRef = useRef(false);
  const dataRef = useRef<string | null>(null);

  useEffect(() => {
    cancelledRef.current = false;
    dataRef.current = null;

    const fetchAnalytics = async () => {
      try {
        const response = await fetch(`/api/v1/analytics?range=${range}`);
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const json = (await response.json()) as AnalyticsData;
        if (!cancelledRef.current) {
          const serialized = JSON.stringify(json);
          if (serialized !== dataRef.current) {
            dataRef.current = serialized;
            setData(json);
          }
          setError(null);
          setLoading(false);
        }
      } catch (err) {
        if (!cancelledRef.current) {
          setError(err instanceof Error ? err.message : "Failed to fetch analytics");
          setLoading(false);
          // Keep last known data on transient error
        }
      }
    };

    fetchAnalytics();
    const intervalId = setInterval(fetchAnalytics, POLL_INTERVAL_MS);

    return () => {
      cancelledRef.current = true;
      clearInterval(intervalId);
    };
  }, [range]);

  return { data, loading, error };
}
