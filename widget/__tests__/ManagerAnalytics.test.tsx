import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

// Mock the useAnalytics hook
vi.mock("@/hooks/useAnalytics", () => ({
  useAnalytics: vi.fn(),
}));

import { useAnalytics } from "@/hooks/useAnalytics";
import type { AnalyticsData } from "@/lib/types";

const mockData: AnalyticsData = {
  range: "7d",
  volume: [
    { date: "2024-03-01", chat: 10, email: 5, voice: 3, other: 1 },
    { date: "2024-03-02", chat: 12, email: 6, voice: 4, other: 2 },
  ],
  sentiment: [
    { date: "2024-03-01", positive: 8, neutral: 6, negative: 3, frustrated: 1 },
    { date: "2024-03-02", positive: 10, neutral: 5, negative: 2, frustrated: 1 },
  ],
};

async function renderManagerAnalytics() {
  const { ManagerAnalytics } = await import("@/components/ManagerAnalytics");
  return render(<ManagerAnalytics />);
}

beforeEach(() => {
  vi.mocked(useAnalytics).mockReturnValue({
    data: mockData,
    loading: false,
    error: null,
  });
});

describe("ManagerAnalytics", () => {
  it("renders two chart sections with correct headings", async () => {
    await renderManagerAnalytics();
    expect(screen.getByText("Conversation Volume by Channel")).toBeInTheDocument();
    expect(screen.getByText("Sentiment Trend")).toBeInTheDocument();
  });

  it("renders two range buttons and clicking Last 30 days updates aria-pressed", async () => {
    await renderManagerAnalytics();

    const btn7d = screen.getByRole("button", { name: "Last 7 days" });
    const btn30d = screen.getByRole("button", { name: "Last 30 days" });

    expect(btn7d).toBeInTheDocument();
    expect(btn30d).toBeInTheDocument();

    // Initially "Last 7 days" is active
    expect(btn7d).toHaveAttribute("aria-pressed", "true");
    expect(btn30d).toHaveAttribute("aria-pressed", "false");

    // Click "Last 30 days"
    fireEvent.click(btn30d);

    expect(btn30d).toHaveAttribute("aria-pressed", "true");
    expect(btn7d).toHaveAttribute("aria-pressed", "false");
  });

  it("shows loading indicator when loading=true", async () => {
    vi.mocked(useAnalytics).mockReturnValue({
      data: null,
      loading: true,
      error: null,
    });

    await renderManagerAnalytics();
    expect(screen.getByText(/loading/i)).toBeInTheDocument();
  });

  it("shows error message when error is set", async () => {
    vi.mocked(useAnalytics).mockReturnValue({
      data: null,
      loading: false,
      error: "HTTP 500",
    });

    await renderManagerAnalytics();
    expect(screen.getByText(/HTTP 500/)).toBeInTheDocument();
  });

  it("renders without crash when volume and sentiment are empty", async () => {
    vi.mocked(useAnalytics).mockReturnValue({
      data: { range: "7d", volume: [], sentiment: [] },
      loading: false,
      error: null,
    });

    // Should not throw
    await renderManagerAnalytics();
    expect(screen.getByText("Conversation Volume by Channel")).toBeInTheDocument();
    expect(screen.getByText("Sentiment Trend")).toBeInTheDocument();
  });
});
