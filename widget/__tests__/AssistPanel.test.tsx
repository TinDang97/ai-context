import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { AssistPanel } from "@/components/AssistPanel";
import type { AssistState, ContextCardResponse, AssistResponse } from "@/lib/types";

const mockContextCard: ContextCardResponse = {
  name: "Jane Doe",
  channel_history: [{ channel: "email", conversation_id: 42, timestamp: "2024-01-01T00:00:00Z" }],
  inferred_tier: "VIP",
  past_issue_summary: "Previous refund request",
};

const mockAssistData: AssistResponse = {
  sentiment: { label: "positive", intensity: 0.8, trend: "stable" },
  suggested_responses: [
    { text: "Response 1", tone: "empathetic", confidence: 0.9 },
    { text: "Response 2", tone: "professional", confidence: 0.85 },
    { text: "Response 3", tone: "casual", confidence: 0.8 },
  ],
  next_best_actions: [
    { action: "Check order", reason: "Customer asked", priority: "high" },
  ],
  conversation_summary: ["Issue about billing", "Customer is VIP", "Needs refund"],
};

const idleState: AssistState = {
  conversationId: null,
  contextCard: null,
  assistData: null,
  status: "idle",
  lastUpdated: null,
};

const connectingState: AssistState = {
  conversationId: "42",
  contextCard: null,
  assistData: null,
  status: "connecting",
  lastUpdated: null,
};

const liveState: AssistState = {
  conversationId: "42",
  contextCard: mockContextCard,
  assistData: mockAssistData,
  status: "live",
  lastUpdated: Date.now(),
};

const staleState: AssistState = {
  conversationId: "42",
  contextCard: mockContextCard,
  assistData: mockAssistData,
  status: "stale",
  lastUpdated: Date.now(),
};

const degradedState: AssistState = {
  conversationId: "42",
  contextCard: null,
  assistData: null,
  status: "degraded",
  lastUpdated: null,
};

describe("AssistPanel", () => {
  it("renders ContextCard when contextCard is present", () => {
    render(<AssistPanel state={liveState} />);
    expect(screen.getByText("Jane Doe")).toBeInTheDocument();
  });

  it("renders SkeletonPanel when status is 'connecting' and no assistData", () => {
    render(<AssistPanel state={connectingState} />);
    expect(screen.getByTestId("skeleton-panel")).toBeInTheDocument();
  });

  it("renders SuggestedResponses, NextBestActions, ConversationSummary when assistData is present", () => {
    render(<AssistPanel state={liveState} />);
    expect(screen.getByText("Response 1")).toBeInTheDocument();
    expect(screen.getByText("Check order")).toBeInTheDocument();
    expect(screen.getByText("Issue about billing")).toBeInTheDocument();
  });

  it("renders ConnectionStatus 'Stale' chip when status is 'stale' (no DegradedBanner)", () => {
    render(<AssistPanel state={staleState} />);
    expect(screen.getByText("Stale")).toBeInTheDocument();
  });

  it("renders DegradedBanner AND ConnectionStatus 'Degraded' chip when status is 'degraded'", () => {
    render(<AssistPanel state={degradedState} />);
    expect(screen.getByText("Degraded")).toBeInTheDocument();
    expect(screen.getByText("Generating AI assist analysis...")).toBeInTheDocument();
  });

  it("renders SentimentBadge when assistData.sentiment is present", () => {
    render(<AssistPanel state={liveState} />);
    expect(screen.getByTestId("sentiment-badge")).toBeInTheDocument();
  });

  it("all sections have stale styling when status is 'stale'", () => {
    const { container } = render(<AssistPanel state={staleState} />);
    // stale state passes stale=true to children which applies opacity-60
    expect(container.querySelector(".opacity-60")).toBeTruthy();
  });

  it("shows idle EmptyState with title and guidance text when status is 'idle'", () => {
    render(<AssistPanel state={idleState} />);
    expect(screen.getByText("Select a conversation")).toBeInTheDocument();
    expect(screen.getByText("Choose a conversation from the list to see AI-powered insights and suggestions")).toBeInTheDocument();
  });

  it("renders ConnectionStatus 'Live' chip when status is 'live'", () => {
    render(<AssistPanel state={liveState} />);
    expect(screen.getByText("Live")).toBeInTheDocument();
  });

  it("renders ConnectionStatus 'Connecting' chip in header when status is 'connecting'", () => {
    render(<AssistPanel state={connectingState} />);
    expect(screen.getByText("Connecting")).toBeInTheDocument();
  });

  it("renders ConnectionStatus 'Idle' chip in header when status is 'idle'", () => {
    render(<AssistPanel state={idleState} />);
    expect(screen.getByText("Idle")).toBeInTheDocument();
  });

  it("renders persistent header with 'AI Assist' label for all states", () => {
    const states = [idleState, connectingState, liveState, staleState, degradedState];
    for (const state of states) {
      const { unmount } = render(<AssistPanel state={state} />);
      expect(screen.getByText("AI Assist")).toBeInTheDocument();
      unmount();
    }
  });
});

describe("Refresh button", () => {
  it("shows refresh button when onRefresh provided and status is live", () => {
    render(
      <AssistPanel
        state={liveState}
        onRefresh={vi.fn().mockResolvedValue(undefined)}
      />
    );
    expect(screen.getByTitle("Refresh assist analysis")).toBeInTheDocument();
  });

  it("shows refresh button when onRefresh provided and status is stale", () => {
    render(
      <AssistPanel
        state={staleState}
        onRefresh={vi.fn().mockResolvedValue(undefined)}
      />
    );
    expect(screen.getByTitle("Refresh assist analysis")).toBeInTheDocument();
  });

  it("shows refresh button when onRefresh provided and status is degraded", () => {
    render(
      <AssistPanel
        state={degradedState}
        onRefresh={vi.fn().mockResolvedValue(undefined)}
      />
    );
    expect(screen.getByTitle("Refresh assist analysis")).toBeInTheDocument();
  });

  it("hides refresh button when status is idle", () => {
    render(
      <AssistPanel
        state={idleState}
        onRefresh={vi.fn().mockResolvedValue(undefined)}
      />
    );
    expect(screen.queryByTitle("Refresh assist analysis")).toBeNull();
  });

  it("hides refresh button when status is connecting", () => {
    render(
      <AssistPanel
        state={connectingState}
        onRefresh={vi.fn().mockResolvedValue(undefined)}
      />
    );
    expect(screen.queryByTitle("Refresh assist analysis")).toBeNull();
  });

  it("hides refresh button when onRefresh not provided", () => {
    render(<AssistPanel state={liveState} />);
    expect(screen.queryByTitle("Refresh assist analysis")).toBeNull();
  });

  it("calls onRefresh when refresh button clicked", () => {
    const mockRefresh = vi.fn().mockResolvedValue(undefined);
    render(<AssistPanel state={liveState} onRefresh={mockRefresh} />);
    fireEvent.click(screen.getByTitle("Refresh assist analysis"));
    expect(mockRefresh).toHaveBeenCalledTimes(1);
  });
});
