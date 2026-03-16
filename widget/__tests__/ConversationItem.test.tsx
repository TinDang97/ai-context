import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { ConversationItem } from "@/components/ConversationItem";
import { ConversationItemV2 } from "@/components/ConversationItemV2";
import type { ConversationSummaryItem } from "@/lib/types";

const baseItem: ConversationSummaryItem = {
  conversation_id: "conv-001",
  contact_name: "Alice Smith",
  channel: "chat",
  sentiment_label: "positive",
  last_message_preview: "Hello, I need help",
  last_activity: "2026-03-16T10:00:00Z",
  sentiment_trend: null,
};

describe("ConversationItem (original)", () => {
  it("renders contact name", () => {
    const item = { ...baseItem } as any;
    delete item.sentiment_trend;
    render(<ConversationItem item={item} selected={false} onClick={vi.fn()} />);
    expect(screen.getByText("Alice Smith")).toBeInTheDocument();
  });
});

describe("ConversationItemV2", () => {
  it("renders contact name", () => {
    render(<ConversationItemV2 item={baseItem} selected={false} onClick={vi.fn()} />);
    expect(screen.getByText("Alice Smith")).toBeInTheDocument();
  });

  it("renders message preview", () => {
    render(<ConversationItemV2 item={baseItem} selected={false} onClick={vi.fn()} />);
    expect(screen.getByText("Hello, I need help")).toBeInTheDocument();
  });

  it("renders TrendingUp icon (data-testid=trend-escalating) when sentiment_trend=escalating", () => {
    const item = { ...baseItem, sentiment_trend: "escalating" as const };
    render(<ConversationItemV2 item={item} selected={false} onClick={vi.fn()} />);
    expect(screen.getByTestId("trend-escalating")).toBeInTheDocument();
  });

  it("renders Minus icon (data-testid=trend-stable) when sentiment_trend=stable", () => {
    const item = { ...baseItem, sentiment_trend: "stable" as const };
    render(<ConversationItemV2 item={item} selected={false} onClick={vi.fn()} />);
    expect(screen.getByTestId("trend-stable")).toBeInTheDocument();
  });

  it("renders TrendingDown icon (data-testid=trend-improving) when sentiment_trend=improving", () => {
    const item = { ...baseItem, sentiment_trend: "improving" as const };
    render(<ConversationItemV2 item={item} selected={false} onClick={vi.fn()} />);
    expect(screen.getByTestId("trend-improving")).toBeInTheDocument();
  });

  it("renders no trend chip when sentiment_trend=null", () => {
    render(<ConversationItemV2 item={baseItem} selected={false} onClick={vi.fn()} />);
    expect(screen.queryByTestId("trend-escalating")).toBeNull();
    expect(screen.queryByTestId("trend-stable")).toBeNull();
    expect(screen.queryByTestId("trend-improving")).toBeNull();
  });

  it("calls onClick when clicked", () => {
    const onClick = vi.fn();
    render(<ConversationItemV2 item={baseItem} selected={false} onClick={onClick} />);
    screen.getByText("Alice Smith").closest("button")!.click();
    expect(onClick).toHaveBeenCalledOnce();
  });

  it("applies aria-selected=true when selected=true", () => {
    render(<ConversationItemV2 item={baseItem} selected={true} onClick={vi.fn()} />);
    const btn = screen.getByRole("option");
    expect(btn.getAttribute("aria-selected")).toBe("true");
  });
});
