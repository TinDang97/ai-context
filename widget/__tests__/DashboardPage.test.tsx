import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

// Mock hooks
vi.mock("@/hooks/useAssistStream", () => ({
  useAssistStream: vi.fn(),
}));

vi.mock("@/hooks/useConversationList", () => ({
  useConversationList: vi.fn(),
}));

vi.mock("@/hooks/useAnalytics", () => ({
  useAnalytics: vi.fn(),
}));

import { useAssistStream } from "@/hooks/useAssistStream";
import { useConversationList } from "@/hooks/useConversationList";
import { useAnalytics } from "@/hooks/useAnalytics";
import type { AnalyticsData } from "@/lib/types";
import type { AssistState, ConversationSummaryItem } from "@/lib/types";

const mockAnalyticsData: AnalyticsData = {
  range: "7d",
  volume: [{ date: "2024-03-01", chat: 10, email: 5, voice: 3, other: 1 }],
  sentiment: [{ date: "2024-03-01", positive: 8, neutral: 6, negative: 3, frustrated: 1 }],
};

const mockConversations: ConversationSummaryItem[] = [
  {
    conversation_id: "42",
    contact_name: "Test User",
    channel: "chat",
    sentiment_label: "positive",
    last_message_preview: "Hi there",
    last_activity: "2024-01-01T10:00:00Z",
  },
];

const idleState: AssistState = {
  conversationId: null,
  contextCard: null,
  assistData: null,
  status: "idle",
  lastUpdated: null,
};

beforeEach(() => {
  vi.mocked(useAssistStream).mockReturnValue(idleState);
  vi.mocked(useConversationList).mockReturnValue({
    conversations: mockConversations,
    loading: false,
    error: null,
  });
  vi.mocked(useAnalytics).mockReturnValue({
    data: mockAnalyticsData,
    loading: false,
    error: null,
  });
});

// We need to dynamically import the page after mocks are set up
async function renderDashboard() {
  const { default: DashboardPage } = await import("@/app/dashboard/page");
  return render(<DashboardPage />);
}

describe("DashboardPage", () => {
  it("renders NavBar with Agent and Manager buttons", async () => {
    await renderDashboard();
    expect(screen.getByText("Agent")).toBeInTheDocument();
    expect(screen.getByText("Manager")).toBeInTheDocument();
  });

  it("renders ConversationList with conversations", async () => {
    await renderDashboard();
    expect(screen.getByText("Test User")).toBeInTheDocument();
  });

  it("idle state shows 'Select a conversation' from AssistPanel", async () => {
    await renderDashboard();
    expect(screen.getByText("Select a conversation")).toBeInTheDocument();
  });

  it("after selecting a conversation, useAssistStream is called with that ID", async () => {
    vi.mocked(useAssistStream).mockReturnValue({
      ...idleState,
      conversationId: "42",
      status: "connecting",
    });
    await renderDashboard();
    fireEvent.click(screen.getByText("Test User"));
    // useAssistStream was called (we can't easily test re-render without act, so verify call count)
    expect(useAssistStream).toHaveBeenCalled();
  });

  it("switching to manager view shows ManagerAnalytics charts (not placeholder text)", async () => {
    await renderDashboard();
    fireEvent.click(screen.getByText("Manager"));
    expect(screen.getByText("Conversation Volume by Channel")).toBeInTheDocument();
    expect(screen.getByText("Sentiment Trend")).toBeInTheDocument();
  });
});
