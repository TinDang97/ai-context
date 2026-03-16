"use client";

import { useState, useEffect, useRef } from "react";
import type { ConversationDetail } from "@/lib/types";

interface UseConversationDetailResult {
  data: ConversationDetail | null;
  loading: boolean;
  error: string | null;
}

export function useConversationDetail(
  conversationId: string
): UseConversationDetailResult {
  const [data, setData] = useState<ConversationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!conversationId) return;

    // Cancel any in-flight request from previous render
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;

    setLoading(true);
    setError(null);

    const fetchDetail = async () => {
      try {
        const response = await fetch(
          `/api/v1/conversations/${conversationId}/detail`,
          { signal: controller.signal }
        );
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const json = (await response.json()) as ConversationDetail;
        if (!controller.signal.aborted) {
          setData(json);
          setError(null);
          setLoading(false);
        }
      } catch (err) {
        if (err instanceof Error && err.name === "AbortError") {
          // Request was intentionally cancelled — no state update
          return;
        }
        setError(
          err instanceof Error
            ? err.message
            : "Failed to fetch conversation detail"
        );
        setLoading(false);
      }
    };

    fetchDetail();

    return () => {
      controller.abort();
    };
  }, [conversationId]);

  return { data, loading, error };
}
