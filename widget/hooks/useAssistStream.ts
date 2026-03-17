"use client";

import { useEffect, useReducer, useRef } from "react";
import type {
  AssistState,
  AssistAction,
  AssistResponse,
  ContextCardResponse,
} from "@/lib/types";

const initialState: AssistState = {
  conversationId: null,
  contextCard: null,
  assistData: null,
  status: "idle",
  lastUpdated: null,
};

function assistReducer(state: AssistState, action: AssistAction): AssistState {
  switch (action.type) {
    case "SET_CONVERSATION":
      return {
        ...initialState,
        conversationId: action.payload,
        status: "connecting",
      };

    case "SET_CONTEXT_CARD":
      return {
        ...state,
        contextCard: action.payload,
      };

    case "ASSIST_UPDATE":
      return {
        ...state,
        assistData: action.payload,
        status: "live",
        lastUpdated: Date.now(),
      };

    case "ASSIST_ERROR":
      return {
        ...state,
        status: "degraded",
        lastUpdated: Date.now(),
      };

    case "SSE_ERROR":
      // If we have data already, go stale. Otherwise stay connecting (handled by STARTUP_TIMEOUT)
      if (state.assistData !== null) {
        return {
          ...state,
          status: "stale",
          lastUpdated: state.lastUpdated,
        };
      }
      // No data yet — stay in current state; STARTUP_TIMEOUT will handle degraded
      return state;

    case "STARTUP_TIMEOUT":
      // Only degrade if we never received data and still not live
      if (state.status !== "live" && state.assistData === null) {
        return {
          ...state,
          status: "degraded",
        };
      }
      return state;

    case "SSE_CLOSED":
      return {
        ...state,
        status: state.assistData !== null ? "stale" : "degraded",
      };

    case "RESET":
      return initialState;

    default:
      return state;
  }
}

export interface UseAssistStreamReturn extends AssistState {
  refresh: () => Promise<void>;
}

export function useAssistStream(conversationId?: string | null): UseAssistStreamReturn {
  const [state, dispatch] = useReducer(assistReducer, initialState);
  const conversationIdRef = useRef<string | null>(null);

  // Effect 1 (uncontrolled/postMessage mode): only active when no conversationId prop
  useEffect(() => {
    if (conversationId !== undefined) return;

    const handleMessage = (event: MessageEvent) => {
      const eventData =
        typeof event.data === "string" ? JSON.parse(event.data) : event.data;
      if (!eventData || eventData.event !== "appContext") return;
      const { conversation } = eventData.data ?? {};
      if (!conversation?.id) return;
      const newId = String(conversation.id);
      if (newId !== conversationIdRef.current) {
        conversationIdRef.current = newId;
        dispatch({ type: "SET_CONVERSATION", payload: newId });
      }
    };

    window.addEventListener("message", handleMessage);
    window.parent.postMessage("chatwoot-dashboard-app:fetch-info", "*");

    return () => {
      window.removeEventListener("message", handleMessage);
    };
  }, [conversationId]);

  // Effect 2 (controlled prop mode): fires when conversationId prop is explicitly provided
  useEffect(() => {
    if (conversationId === undefined) return;

    if (conversationId === null) {
      dispatch({ type: "RESET" });
      return;
    }

    dispatch({ type: "SET_CONVERSATION", payload: conversationId });
  }, [conversationId]);

  // Effect 3: When conversationId changes — fetch context card, open EventSource, start 10s timeout
  useEffect(() => {
    const currentConversationId = state.conversationId;
    if (currentConversationId === null) return;

    let es: EventSource | null = null;
    let timeoutId: ReturnType<typeof setTimeout> | null = null;
    let cancelled = false;

    // Fetch context card
    const fetchContext = async () => {
      try {
        const response = await fetch(`/api/v1/assist/${currentConversationId}/context`);
        if (!response.ok) return;
        const data = (await response.json()) as ContextCardResponse;
        if (!cancelled) {
          dispatch({ type: "SET_CONTEXT_CARD", payload: data });
        }
      } catch {
        // Silently ignore fetch errors; degraded state handled by SSE
      }
    };

    fetchContext();

    // Open EventSource for SSE stream
    es = new EventSource(`/api/v1/assist/${currentConversationId}/stream`);

    es.addEventListener("assist_update", (event: Event) => {
      if (cancelled) return;
      const msgEvent = event as MessageEvent;
      const parsed = JSON.parse(msgEvent.data);
      // Guard against error payloads sent on the wrong channel (edge case)
      if (parsed.type === "error") {
        dispatch({ type: "ASSIST_ERROR", payload: parsed.message || "Assist temporarily unavailable" });
        es?.close();
        return;
      }
      const data = parsed as AssistResponse;
      dispatch({ type: "ASSIST_UPDATE", payload: data });
    });

    es.addEventListener("assist_error", (event: Event) => {
      if (cancelled) return;
      const msgEvent = event as MessageEvent;
      const data = JSON.parse(msgEvent.data);
      dispatch({ type: "ASSIST_ERROR", payload: data.message || "Assist temporarily unavailable" });
      es?.close();
    });

    es.addEventListener("error", () => {
      if (cancelled) return;
      // Close EventSource to stop auto-reconnect loop; degraded state via STARTUP_TIMEOUT
      es?.close();
      dispatch({ type: "SSE_ERROR" });
    });

    es.addEventListener("close", () => {
      if (cancelled) return;
      es?.close();
      dispatch({ type: "SSE_CLOSED" });
    });

    // 10s startup timeout — if no data received, auto-trigger refresh then degrade
    timeoutId = setTimeout(() => {
      if (!cancelled) {
        // Auto-trigger a fresh analysis for conversations with no cached data
        fetch(`/api/v1/assist/${currentConversationId}/refresh`, { method: "POST" }).catch(() => {});
        dispatch({ type: "STARTUP_TIMEOUT" });
      }
    }, 10000);

    return () => {
      cancelled = true;
      es?.close();
      if (timeoutId !== null) {
        clearTimeout(timeoutId);
      }
    };
  }, [state.conversationId]);

  const refresh = async () => {
    const id = state.conversationId;
    if (!id) return;
    try {
      await fetch(`/api/v1/assist/${id}/refresh`, { method: "POST" });
    } catch {
      // SSE will surface any errors
    }
  };

  return { ...state, refresh };
}
