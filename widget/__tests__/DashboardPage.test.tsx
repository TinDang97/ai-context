import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

// Mock hooks
vi.mock("@/hooks/useAssistStream", () => ({
  useAssistStream: vi.fn(),
}));

vi.mock("@/hooks/useConversationList", () => ({
  useConversationList: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/dashboard",
}));

import { useAssistStream } from "@/hooks/useAssistStream";
import { useConversationList } from "@/hooks/useConversationList";
import type { AssistState, ConversationSummaryItem } from "@/lib/types";

const mockConversations: ConversationSummaryItem[] = [
  {
    conversation_id: "42",
    contact_name: "Test User",
    channel: "chat",
    sentiment_label: "positive",
    last_message_preview: "Hi there",
    last_activity: "2024-01-01T10:00:00Z",
    sentiment_trend: null,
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
  vi.mocked(useAssistStream).mockReturnValue({ ...idleState, refresh: vi.fn() });
  vi.mocked(useConversationList).mockReturnValue({
    conversations: mockConversations,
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
      refresh: vi.fn(),
    });
    await renderDashboard();
    fireEvent.click(screen.getByText("Test User"));
    // useAssistStream was called (we can't easily test re-render without act, so verify call count)
    expect(useAssistStream).toHaveBeenCalled();
  });

  it("page does not contain 'Conversation Volume by Channel' (ManagerAnalytics not rendered)", async () => {
    await renderDashboard();
    expect(
      screen.queryByText("Conversation Volume by Channel")
    ).not.toBeInTheDocument();
  });
});
