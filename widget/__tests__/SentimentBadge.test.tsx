import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { SentimentBadge } from "@/components/SentimentBadge";
import { SentimentBadgeV2 } from "@/components/SentimentBadgeV2";
import type { SentimentResult } from "@/lib/types";

const mockPositive: SentimentResult = { label: "positive", intensity: 0.8, trend: "improving" };
const mockNeutral: SentimentResult = { label: "neutral", intensity: 0.5, trend: "stable" };
const mockFrustrated: SentimentResult = { label: "frustrated", intensity: 0.3, trend: "escalating" };

describe("SentimentBadge (original)", () => {
  it("renders label and trend icon with data-testid", () => {
    render(<SentimentBadge sentiment={mockPositive} stale={false} />);
    expect(screen.getByTestId("sentiment-badge")).toBeInTheDocument();
    expect(screen.getByText("positive")).toBeInTheDocument();
  });
});

describe("SentimentBadgeV2", () => {
  it("renders data-testid=sentiment-badge", () => {
    render(<SentimentBadgeV2 sentiment={mockPositive} stale={false} />);
    expect(screen.getByTestId("sentiment-badge")).toBeInTheDocument();
  });

  it("renders sentiment label", () => {
    render(<SentimentBadgeV2 sentiment={mockPositive} stale={false} />);
    expect(screen.getByText("positive")).toBeInTheDocument();
  });

  it("renders intensity as percentage text (80% for intensity=0.8)", () => {
    render(<SentimentBadgeV2 sentiment={mockPositive} stale={false} />);
    expect(screen.getByText("80%")).toBeInTheDocument();
  });

  it("renders intensity as percentage text (50% for intensity=0.5)", () => {
    render(<SentimentBadgeV2 sentiment={mockNeutral} stale={false} />);
    expect(screen.getByText("50%")).toBeInTheDocument();
  });

  it("renders intensity as percentage text (30% for intensity=0.3)", () => {
    render(<SentimentBadgeV2 sentiment={mockFrustrated} stale={false} />);
    expect(screen.getByText("30%")).toBeInTheDocument();
  });

  it("intensity bar fill has frustrated token class for intensity > 0.7", () => {
    render(<SentimentBadgeV2 sentiment={mockPositive} stale={false} />);
    const fill = document.querySelector("[data-testid='intensity-fill']");
    expect(fill).toBeTruthy();
    expect(fill!.className).toContain("bg-sentiment-frustrated/70");
  });

  it("intensity bar fill has priority-medium token class for intensity 0.4-0.7", () => {
    render(<SentimentBadgeV2 sentiment={mockNeutral} stale={false} />);
    const fill = document.querySelector("[data-testid='intensity-fill']");
    expect(fill).toBeTruthy();
    expect(fill!.className).toContain("bg-priority-medium/70");
  });

  it("intensity bar fill has muted color class for intensity < 0.4", () => {
    render(<SentimentBadgeV2 sentiment={mockFrustrated} stale={false} />);
    const fill = document.querySelector("[data-testid='intensity-fill']");
    expect(fill).toBeTruthy();
    expect(fill!.className).toContain("bg-muted-foreground/40");
  });

  it("intensity bar fill width matches intensity percentage", () => {
    render(<SentimentBadgeV2 sentiment={mockPositive} stale={false} />);
    const fill = document.querySelector("[data-testid='intensity-fill']") as HTMLElement;
    expect(fill).toBeTruthy();
    expect(fill.style.width).toBe("80%");
  });

  it("applies opacity-60 when stale=true", () => {
    render(<SentimentBadgeV2 sentiment={mockPositive} stale={true} />);
    const badge = screen.getByTestId("sentiment-badge");
    expect(badge.className).toContain("opacity-60");
  });

  it("does not use dark: hardcoded classes for positive label", () => {
    render(<SentimentBadgeV2 sentiment={mockPositive} stale={false} />);
    const badge = screen.getByTestId("sentiment-badge");
    expect(badge.innerHTML).not.toContain("dark:");
  });
});
