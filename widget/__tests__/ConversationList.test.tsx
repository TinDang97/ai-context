import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ConversationList } from "@/components/ConversationList";
import type { ConversationSummaryItem } from "@/lib/types";

// Mock the hook
vi.mock("@/hooks/useConversationList", () => ({
  useConversationList: vi.fn(),
}));

import { useConversationList } from "@/hooks/useConversationList";

const mockConversations: ConversationSummaryItem[] = [
  {
    conversation_id: "1",
    contact_name: "Alice Smith",
    channel: "chat",
    sentiment_label: "positive",
    sentiment_trend: null,
    last_message_preview: "Hello, I need help",
    last_activity: "2024-01-01T10:00:00Z",
  },
  {
    conversation_id: "2",
    contact_name: "Bob Jones",
    channel: "email",
    sentiment_label: "negative",
    sentiment_trend: "escalating",
    last_message_preview: "This is unacceptable",
    last_activity: "2024-01-01T09:00:00Z",
  },
];

beforeEach(() => {
  vi.mocked(useConversationList).mockReturnValue({
    conversations: mockConversations,
    loading: false,
    error: null,
  });
});

describe("ConversationList", () => {
  it("renders 'No active conversations' when list is empty", () => {
    vi.mocked(useConversationList).mockReturnValue({
      conversations: [],
      loading: false,
      error: null,
    });
    render(<ConversationList selectedId={null} onSelect={vi.fn()} />);
    expect(screen.getByText("No active conversations")).toBeInTheDocument();
  });

  it("renders guidance text in empty state", () => {
    vi.mocked(useConversationList).mockReturnValue({
      conversations: [],
      loading: false,
      error: null,
    });
    render(<ConversationList selectedId={null} onSelect={vi.fn()} />);
    expect(
      screen.getByText("Conversations will appear here when customers reach out")
    ).toBeInTheDocument();
  });

  it("renders ConversationItem for each conversation in the list", () => {
    render(<ConversationList selectedId={null} onSelect={vi.fn()} />);
    expect(screen.getByText("Alice Smith")).toBeInTheDocument();
    expect(screen.getByText("Bob Jones")).toBeInTheDocument();
  });

  it("clicking an item calls onSelect with that conversation_id", () => {
    const onSelect = vi.fn();
    render(<ConversationList selectedId={null} onSelect={onSelect} />);
    fireEvent.click(screen.getByText("Alice Smith"));
    expect(onSelect).toHaveBeenCalledWith("1");
  });

  it("selected item has aria-selected or distinct class", () => {
    render(<ConversationList selectedId="1" onSelect={vi.fn()} />);
    const items = screen.getAllByRole("option");
    const selectedItem = items.find((el) =>
      el.getAttribute("aria-selected") === "true"
    );
    expect(selectedItem).toBeTruthy();
  });

  it("renders skeleton rows during loading instead of a spinner", () => {
    vi.mocked(useConversationList).mockReturnValue({
      conversations: [],
      loading: true,
      error: null,
    });
    const { container } = render(<ConversationList selectedId={null} onSelect={vi.fn()} />);
    // Skeleton uses animate-pulse class
    const skeletons = container.querySelectorAll(".animate-pulse");
    expect(skeletons.length).toBeGreaterThan(0);
  });

  it("does not render a spinner when loading", () => {
    vi.mocked(useConversationList).mockReturnValue({
      conversations: [],
      loading: true,
      error: null,
    });
    const { container } = render(<ConversationList selectedId={null} onSelect={vi.fn()} />);
    const spinner = container.querySelector(".animate-spin");
    expect(spinner).toBeNull();
  });
});
