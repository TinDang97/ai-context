import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import React from "react";

vi.mock("recharts", async () => {
  const actual = await vi.importActual<typeof import("recharts")>("recharts");
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div data-testid="responsive-container" style={{ width: 400, height: 300 }}>{children}</div>
    ),
  };
});

import { SentimentAreaTimeline, SentimentDistributionPie, ChannelBreakdownDonut } from "@/components/charts";
import type { SentimentPoint, VolumePoint } from "@/lib/types";

const mockSentimentData: SentimentPoint[] = [
  { date: "2024-03-01", positive: 8, neutral: 6, negative: 3, frustrated: 1 },
  { date: "2024-03-02", positive: 10, neutral: 5, negative: 2, frustrated: 1 },
];

const mockVolumeData: VolumePoint[] = [
  { date: "2024-03-01", chat: 10, email: 5, voice: 3, other: 1 },
  { date: "2024-03-02", chat: 12, email: 6, voice: 4, other: 2 },
];

const mockJourney = [
  { label: "neutral" as const, intensity: 0.3, trend: "stable" as const, messageIndex: 1 },
  { label: "negative" as const, intensity: 0.6, trend: "escalating" as const, messageIndex: 2 },
  { label: "frustrated" as const, intensity: 0.8, trend: "escalating" as const, messageIndex: 3 },
];

describe("SentimentAreaTimeline", () => {
  it("renders card with 'Emotion Journey' title when journey has data", () => {
    render(<SentimentAreaTimeline journey={mockJourney} />);
    expect(screen.getByText("Emotion Journey")).toBeInTheDocument();
  });

  it("shows 'No emotion data' when journey is empty", () => {
    render(<SentimentAreaTimeline journey={[]} />);
    expect(screen.getByText("No emotion data")).toBeInTheDocument();
  });

  it("renders with data-testid='sentiment-area-timeline'", () => {
    render(<SentimentAreaTimeline journey={mockJourney} />);
    expect(screen.getByTestId("sentiment-area-timeline")).toBeInTheDocument();
  });

  it("renders testid even when empty", () => {
    render(<SentimentAreaTimeline journey={[]} />);
    expect(screen.getByTestId("sentiment-area-timeline")).toBeInTheDocument();
  });
});

describe("SentimentDistributionPie", () => {
  it("renders with 'Sentiment Distribution' title when data has values", () => {
    render(<SentimentDistributionPie data={mockSentimentData} />);
    expect(screen.getByText("Sentiment Distribution")).toBeInTheDocument();
  });

  it("shows 'No sentiment data' when data is empty array", () => {
    render(<SentimentDistributionPie data={[]} />);
    expect(screen.getByText("No sentiment data")).toBeInTheDocument();
  });

  it("shows 'No sentiment data' when all values are zero", () => {
    const zeroed: SentimentPoint[] = [
      { date: "2024-03-01", positive: 0, neutral: 0, negative: 0, frustrated: 0 },
    ];
    render(<SentimentDistributionPie data={zeroed} />);
    expect(screen.getByText("No sentiment data")).toBeInTheDocument();
  });

  it("renders with data-testid='sentiment-distribution-pie'", () => {
    render(<SentimentDistributionPie data={mockSentimentData} />);
    expect(screen.getByTestId("sentiment-distribution-pie")).toBeInTheDocument();
  });
});

describe("ChannelBreakdownDonut", () => {
  it("renders with 'Channel Breakdown' title when data has values", () => {
    render(<ChannelBreakdownDonut data={mockVolumeData} />);
    expect(screen.getByText("Channel Breakdown")).toBeInTheDocument();
  });

  it("shows 'No channel data' when data is empty array", () => {
    render(<ChannelBreakdownDonut data={[]} />);
    expect(screen.getByText("No channel data")).toBeInTheDocument();
  });

  it("shows 'No channel data' when all values are zero", () => {
    const zeroed: VolumePoint[] = [
      { date: "2024-03-01", chat: 0, email: 0, voice: 0, other: 0 },
    ];
    render(<ChannelBreakdownDonut data={zeroed} />);
    expect(screen.getByText("No channel data")).toBeInTheDocument();
  });

  it("renders with data-testid='channel-breakdown-donut'", () => {
    render(<ChannelBreakdownDonut data={mockVolumeData} />);
    expect(screen.getByTestId("channel-breakdown-donut")).toBeInTheDocument();
  });
});
