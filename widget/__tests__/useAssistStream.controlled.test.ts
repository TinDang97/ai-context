import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useAssistStream } from "@/hooks/useAssistStream";
import type { AssistResponse } from "@/lib/types";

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

describe("useAssistStream — controlled conversationId prop", () => {
  beforeEach(() => {
    MockEventSource.reset();

    vi.stubGlobal("parent", { postMessage: vi.fn() });

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: () => Promise.resolve({}),
      })
    );

    vi.stubGlobal("EventSource", MockEventSource);

    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("does NOT register postMessage listener when conversationId prop is provided", () => {
    const addEventListenerSpy = vi.spyOn(window, "addEventListener");

    renderHook(() => useAssistStream("conv-123"));

    const messageListenerCalls = addEventListenerSpy.mock.calls.filter(
      ([type]) => type === "message"
    );
    expect(messageListenerCalls.length).toBe(0);
  });

  it("does NOT send fetch-info postMessage when conversationId prop is provided", () => {
    renderHook(() => useAssistStream("conv-123"));

    expect(window.parent.postMessage).not.toHaveBeenCalled();
  });

  it("dispatches SET_CONVERSATION with string conversationId prop immediately", async () => {
    const { result } = renderHook(() => useAssistStream("conv-123"));

    await act(async () => {
      await Promise.resolve();
    });

    expect(result.current.conversationId).toBe("conv-123");
    expect(result.current.status).toBe("connecting");
  });

  it("dispatches RESET when conversationId prop is null", async () => {
    const { result } = renderHook(() => useAssistStream(null));

    await act(async () => {
      await Promise.resolve();
    });

    expect(result.current.conversationId).toBeNull();
    expect(result.current.status).toBe("idle");
  });

  it("resets and reconnects when switching from conv-A to conv-B", async () => {
    let currentId: string | null = "conv-A";
    const { result, rerender } = renderHook(() => useAssistStream(currentId));

    await act(async () => {
      await Promise.resolve();
    });

    expect(result.current.conversationId).toBe("conv-A");
    expect(result.current.status).toBe("connecting");

    // Simulate SSE data arriving for conv-A
    await act(async () => {
      MockEventSource.instances[0].dispatchEvent("assist_update", JSON.stringify(mockAssistResponse));
    });

    expect(result.current.status).toBe("live");

    // Switch conversation
    currentId = "conv-B";
    rerender();

    await act(async () => {
      await Promise.resolve();
    });

    // Previous SSE should be closed
    expect(MockEventSource.instances[0].closeCalled).toBe(true);

    // New SSE opened for conv-B
    expect(MockEventSource.instances.length).toBe(2);
    expect(MockEventSource.instances[1].url).toBe("/api/v1/assist/conv-B/stream");

    // State reset to connecting for new conversation
    expect(result.current.conversationId).toBe("conv-B");
    expect(result.current.status).toBe("connecting");
  });

  it("conversationId in AssistState is typed string | null (string value check)", async () => {
    const { result } = renderHook(() => useAssistStream("conv-456"));

    await act(async () => {
      await Promise.resolve();
    });

    expect(typeof result.current.conversationId).toBe("string");
    expect(result.current.conversationId).toBe("conv-456");
  });

  it("still works with no prop (uncontrolled postMessage mode)", async () => {
    const addEventListenerSpy = vi.spyOn(window, "addEventListener");

    renderHook(() => useAssistStream());

    const messageListenerCalls = addEventListenerSpy.mock.calls.filter(
      ([type]) => type === "message"
    );
    expect(messageListenerCalls.length).toBeGreaterThan(0);
    expect(window.parent.postMessage).toHaveBeenCalledWith(
      "chatwoot-dashboard-app:fetch-info",
      "*"
    );
  });
});
