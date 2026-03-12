import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { SuggestedResponses } from "@/components/SuggestedResponses";
import type { SuggestedResponse } from "@/lib/types";

const mockResponses: [SuggestedResponse, SuggestedResponse, SuggestedResponse] = [
  { text: "I understand your concern", tone: "empathetic", confidence: 0.9 },
  { text: "We can process your request", tone: "professional", confidence: 0.85 },
  { text: "Sure thing!", tone: "casual", confidence: 0.8 },
];

describe("SuggestedResponses", () => {
  beforeEach(() => {
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: vi.fn().mockResolvedValue(undefined) },
      writable: true,
      configurable: true,
    });
  });

  it("renders 3 response cards with text and tone badge", () => {
    render(<SuggestedResponses responses={mockResponses} stale={false} />);
    expect(screen.getByText("I understand your concern")).toBeInTheDocument();
    expect(screen.getByText("We can process your request")).toBeInTheDocument();
    expect(screen.getByText("Sure thing!")).toBeInTheDocument();
    expect(screen.getByText("empathetic")).toBeInTheDocument();
    expect(screen.getByText("professional")).toBeInTheDocument();
    expect(screen.getByText("casual")).toBeInTheDocument();
  });

  it("clicking a card calls navigator.clipboard.writeText with the response text", async () => {
    render(<SuggestedResponses responses={mockResponses} stale={false} />);
    const firstCard = screen.getByText("I understand your concern").closest("[data-testid='response-card']");
    expect(firstCard).toBeTruthy();
    fireEvent.click(firstCard!);
    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith("I understand your concern");
    });
  });

  it("shows 'Copied!' feedback after clicking a card", async () => {
    vi.useFakeTimers();
    render(<SuggestedResponses responses={mockResponses} stale={false} />);
    const firstCard = screen.getByText("I understand your concern").closest("[data-testid='response-card']");
    fireEvent.click(firstCard!);
    await waitFor(() => {
      expect(screen.getByText("Copied!")).toBeInTheDocument();
    });
    vi.useRealTimers();
  });
});
