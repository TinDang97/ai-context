"use client";

import { useState, useEffect, useRef } from "react";
import type { EscalationsData } from "@/lib/types";

interface UseEscalationsResult {
  data: EscalationsData | null;
  loading: boolean;
  error: string | null;
}

const POLL_INTERVAL_MS = 30_000;

export function useEscalations(): UseEscalationsResult {
  const [data, setData] = useState<EscalationsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const cancelledRef = useRef(false);
  const dataRef = useRef<string | null>(null);

  useEffect(() => {
    cancelledRef.current = false;

    const fetchEscalations = async () => {
      try {
        const response = await fetch("/api/v1/analytics/escalations");
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const json = (await response.json()) as EscalationsData;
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
          setError(
            err instanceof Error ? err.message : "Failed to fetch escalations"
          );
          setLoading(false);
          // Keep last known data on transient error
        }
      }
    };

    fetchEscalations();
    const intervalId = setInterval(fetchEscalations, POLL_INTERVAL_MS);

    return () => {
      cancelledRef.current = true;
      clearInterval(intervalId);
    };
  }, []);

  return { data, loading, error };
}
