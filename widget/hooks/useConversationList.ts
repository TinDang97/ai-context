"use client";

import { useState, useEffect } from "react";
import type { ConversationSummaryItem } from "@/lib/types";

interface UseConversationListResult {
  conversations: ConversationSummaryItem[];
  loading: boolean;
  error: string | null;
}

export function useConversationList(): UseConversationListResult {
  const [conversations, setConversations] = useState<ConversationSummaryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    const fetchConversations = async () => {
      try {
        const response = await fetch("/api/v1/conversations");
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const data = (await response.json()) as ConversationSummaryItem[];
        if (!cancelled) {
          setConversations(data);
          setError(null);
          setLoading(false);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to fetch conversations");
          setLoading(false);
          // Keep last known conversations on error
        }
      }
    };

    fetchConversations();
    const intervalId = setInterval(fetchConversations, 5000);

    return () => {
      cancelled = true;
      clearInterval(intervalId);
    };
  }, []);

  return { conversations, loading, error };
}
