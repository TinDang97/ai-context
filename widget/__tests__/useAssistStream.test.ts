import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useAssistStream } from "@/hooks/useAssistStream";
import type { AssistResponse, ContextCardResponse } from "@/lib/types";

// Mock EventSource
class MockEventSource {
  static instances: MockEventSource[] = [];
  url: string;
  listeners: Map<string, EventListener[]> = new Map();
  closeCalled = false;

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
  }

  addEventListener(type: string, listener: EventListener) {
    if (!this.listeners.has(type)) {
      this.listeners.set(type, []);
    }
    this.listeners.get(type)!.push(listener);
  }

  removeEventListener(type: string, listener: EventListener) {
    const listeners = this.listeners.get(type) || [];
    const idx = listeners.indexOf(listener);
    if (idx > -1) listeners.splice(idx, 1);
  }

  dispatchEvent(type: string, data?: string) {
    const listeners = this.listeners.get(type) || [];
    const event = { data, type } as MessageEvent;
    listeners.forEach((l) => l(event));
  }

  close() {
    this.closeCalled = true;
  }

  static reset() {
    MockEventSource.instances = [];
  }
}

const mockContextCard: ContextCardResponse = {
  name: "Jane Doe",
  channel_history: [{ channel: "email", conversation_id: 42, timestamp: "2024-01-01T00:00:00Z" }],
  inferred_tier: "VIP",
  past_issue_summary: "Previous refund request",
};

const mockAssistResponse: AssistResponse = {
  sentiment: { label: "neutral", intensity: 0.5, trend: "stable" },
  suggested_responses: [
    { text: "Response 1", tone: "empathetic", confidence: 0.9 },
    { text: "Response 2", tone: "professional", confidence: 0.85 },
    { text: "Response 3", tone: "casual", confidence: 0.8 },
  ],
  next_best_actions: [{ action: "Check order", reason: "Customer asked", priority: "high" }],
  conversation_summary: ["Issue about billing", "Customer is VIP", "Needs refund"],
};

const mockAppContextEvent = (conversationId: number) => ({
  event: "appContext",
  data: {
    conversation: { id: conversationId },
    contact: { id: 1, name: "Jane Doe" },
    currentAgent: { id: 1 },
  },
});

describe("useAssistStream", () => {
  let messageListeners: Array<(event: MessageEvent) => void> = [];

  beforeEach(() => {
    MockEventSource.reset();
    messageListeners = [];

    // Mock window.parent.postMessage
    vi.stubGlobal("parent", { postMessage: vi.fn() });

    // Mock window.addEventListener to capture message listeners
    const originalAddEventListener = window.addEventListener.bind(window);
    vi.spyOn(window, "addEventListener").mockImplementation((type, listener, ...args) => {
      if (type === "message") {
        messageListeners.push(listener as (event: MessageEvent) => void);
      }
      return originalAddEventListener(type, listener as EventListener, ...args);
    });

    // Mock fetch
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: () => Promise.resolve(mockContextCard),
      })
    );

    // Mock EventSource
    vi.stubGlobal("EventSource", MockEventSource);

    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  function simulateAppContext(conversationId: number) {
    const event = {
      data: mockAppContextEvent(conversationId),
    } as unknown as MessageEvent;
    messageListeners.forEach((l) => l(event));
  }

  it("sends fetch-info postMessage to parent on mount", () => {
    renderHook(() => useAssistStream());
    expect(window.parent.postMessage).toHaveBeenCalledWith(
      "chatwoot-dashboard-app:fetch-info",
      "*"
    );
  });

  it("transitions to connecting when appContext message received with conversation id", async () => {
    const { result } = renderHook(() => useAssistStream());

    expect(result.current.status).toBe("idle");

    await act(async () => {
      simulateAppContext(42);
    });

    expect(result.current.conversationId).toBe("42");
    expect(result.current.status).toBe("connecting");
  });

  it("fetches context card from REST endpoint on conversation id change", async () => {
    const { result } = renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    await act(async () => {
      await Promise.resolve();
    });

    expect(fetch).toHaveBeenCalledWith("/api/v1/assist/42/context");
    expect(result.current.contextCard).toEqual(mockContextCard);
  });

  it("opens EventSource to SSE endpoint after context card loads", async () => {
    renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    await act(async () => {
      await Promise.resolve();
    });

    expect(MockEventSource.instances.length).toBe(1);
    expect(MockEventSource.instances[0].url).toBe("/api/v1/assist/42/stream");
  });

  it("updates assistData and sets status to live on assist_update event", async () => {
    const { result } = renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    await act(async () => {
      await Promise.resolve();
    });

    const es = MockEventSource.instances[0];

    await act(async () => {
      es.dispatchEvent("assist_update", JSON.stringify(mockAssistResponse));
    });

    expect(result.current.assistData).toEqual(mockAssistResponse);
    expect(result.current.status).toBe("live");
  });

  it("transitions to stale (not degraded) on SSE error after receiving data", async () => {
    const { result } = renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    await act(async () => {
      await Promise.resolve();
    });

    const es = MockEventSource.instances[0];

    // First get data
    await act(async () => {
      es.dispatchEvent("assist_update", JSON.stringify(mockAssistResponse));
    });

    expect(result.current.status).toBe("live");

    // Then SSE error
    await act(async () => {
      es.dispatchEvent("error");
    });

    expect(result.current.status).toBe("stale");
    expect(result.current.assistData).toEqual(mockAssistResponse); // data preserved
  });

  it("transitions to degraded after 10s timeout with no data and SSE error", async () => {
    const { result } = renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    await act(async () => {
      await Promise.resolve();
    });

    // No assist_update received yet, trigger SSE error
    const es = MockEventSource.instances[0];

    await act(async () => {
      es.dispatchEvent("error");
    });

    // Should be connecting still or transitioning - advance 10 seconds
    await act(async () => {
      vi.advanceTimersByTime(10000);
    });

    expect(result.current.status).toBe("degraded");
  });

  it("transitions back to live from stale on successful assist_update", async () => {
    const { result } = renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    await act(async () => {
      await Promise.resolve();
    });

    const es = MockEventSource.instances[0];

    // Get data, then error (stale)
    await act(async () => {
      es.dispatchEvent("assist_update", JSON.stringify(mockAssistResponse));
    });
    await act(async () => {
      es.dispatchEvent("error");
    });

    expect(result.current.status).toBe("stale");

    // New data arrives
    await act(async () => {
      es.dispatchEvent("assist_update", JSON.stringify(mockAssistResponse));
    });

    expect(result.current.status).toBe("live");
  });

  it("closes previous EventSource and opens new one on conversation switch", async () => {
    renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    await act(async () => {
      await Promise.resolve();
    });

    const firstEs = MockEventSource.instances[0];
    expect(firstEs.url).toBe("/api/v1/assist/42/stream");

    // Switch to new conversation
    await act(async () => {
      simulateAppContext(99);
    });

    await act(async () => {
      await Promise.resolve();
    });

    expect(firstEs.closeCalled).toBe(true);
    expect(MockEventSource.instances.length).toBe(2);
    expect(MockEventSource.instances[1].url).toBe("/api/v1/assist/99/stream");
  });

  it("calls es.close() on close event from SSE", async () => {
    renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    await act(async () => {
      await Promise.resolve();
    });

    const es = MockEventSource.instances[0];

    await act(async () => {
      es.dispatchEvent("close");
    });

    expect(es.closeCalled).toBe(true);
  });

  it("auto-triggers POST /refresh after 10s timeout with no data", async () => {
    const { result: _result } = renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    // Let context card fetch settle
    await act(async () => {
      await Promise.resolve();
    });

    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    const callsAfterSetup = fetchMock.mock.calls.length;

    await act(async () => {
      vi.advanceTimersByTime(10000);
    });

    const refreshCalls = fetchMock.mock.calls
      .slice(callsAfterSetup)
      .filter(
        (call: unknown[]) =>
          typeof call[0] === "string" && call[0].includes("/refresh")
      );

    expect(refreshCalls.length).toBe(1);
    expect(refreshCalls[0][1]).toMatchObject({ method: "POST" });
  });

  it("refresh() calls POST /refresh for active conversation", async () => {
    const { result } = renderHook(() => useAssistStream());

    await act(async () => {
      simulateAppContext(42);
    });

    await act(async () => {
      await Promise.resolve();
    });

    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    const callsBefore = fetchMock.mock.calls.length;

    await act(async () => {
      await result.current.refresh();
    });

    const postCalls = fetchMock.mock.calls
      .slice(callsBefore)
      .filter((call: unknown[]) => (call[1] as RequestInit)?.method === "POST");

    expect(postCalls.length).toBe(1);
    expect(postCalls[0][0]).toBe("/api/v1/assist/42/refresh");
  });

  it("refresh() does nothing when no conversationId", async () => {
    const { result } = renderHook(() => useAssistStream());

    // Do NOT call simulateAppContext — conversationId stays null

    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    const callsBefore = fetchMock.mock.calls.length;

    await act(async () => {
      await result.current.refresh();
    });

    expect(fetchMock.mock.calls.length).toBe(callsBefore);
  });
});
