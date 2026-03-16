import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { SuggestedResponses } from "@/components/SuggestedResponses";
import { SuggestedResponsesV2 } from "@/components/SuggestedResponsesV2";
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
    render(<SuggestedResponses responses={mockResponses} stale={false} />);
    const firstCard = screen.getByText("I understand your concern").closest("[data-testid='response-card']");
    fireEvent.click(firstCard!);
    await waitFor(() => {
      expect(screen.getByText("Copied")).toBeInTheDocument();
    });
  });
});

describe("SuggestedResponsesV2", () => {
  beforeEach(() => {
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: vi.fn().mockResolvedValue(undefined) },
      writable: true,
      configurable: true,
    });
  });

  it("renders 3 response cards with text and tone badges", () => {
    render(<SuggestedResponsesV2 responses={mockResponses} stale={false} />);
    expect(screen.getByText("I understand your concern")).toBeInTheDocument();
    expect(screen.getByText("We can process your request")).toBeInTheDocument();
    expect(screen.getByText("Sure thing!")).toBeInTheDocument();
    expect(screen.getAllByText("empathetic").length).toBeGreaterThan(0);
    expect(screen.getAllByText("professional").length).toBeGreaterThan(0);
    expect(screen.getAllByText("casual").length).toBeGreaterThan(0);
  });

  it("clicking a card calls navigator.clipboard.writeText", async () => {
    render(<SuggestedResponsesV2 responses={mockResponses} stale={false} />);
    const firstCard = screen.getByText("I understand your concern").closest("[data-testid='response-card']");
    expect(firstCard).toBeTruthy();
    fireEvent.click(firstCard!);
    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith("I understand your concern");
    });
  });

  it("shows 'Copied' feedback after clicking a card", async () => {
    render(<SuggestedResponsesV2 responses={mockResponses} stale={false} />);
    const firstCard = screen.getByText("I understand your concern").closest("[data-testid='response-card']");
    fireEvent.click(firstCard!);
    await waitFor(() => {
      expect(screen.getByText("Copied")).toBeInTheDocument();
    });
  });

  it("empathetic tone badge has bg-violet-500/10 token class (not dark: hardcoded)", () => {
    render(<SuggestedResponsesV2 responses={mockResponses} stale={false} />);
    const badge = screen.getAllByText("empathetic")[0];
    // The badge element itself should use bg-violet-500/10 (not dark:bg-violet-500/10)
    expect(badge.className).toContain("bg-violet-500/10");
  });

  it("empathetic badge has text-violet-700 class", () => {
    render(<SuggestedResponsesV2 responses={mockResponses} stale={false} />);
    const badge = screen.getAllByText("empathetic")[0];
    expect(badge.className).toContain("text-violet-700");
  });

  it("Copied indicator uses text-green-600 (no dark:text-green-400)", () => {
    render(<SuggestedResponsesV2 responses={mockResponses} stale={false} />);
    const firstCard = screen.getByText("I understand your concern").closest("[data-testid='response-card']");
    fireEvent.click(firstCard!);
    waitFor(() => {
      const copiedEl = screen.getByText("Copied").closest("span");
      expect(copiedEl).toBeTruthy();
      expect(copiedEl!.className).toContain("text-green-600");
      expect(copiedEl!.className).not.toContain("dark:");
    });
  });

  it("applies opacity-60 to wrapper when stale=true", () => {
    const { container } = render(<SuggestedResponsesV2 responses={mockResponses} stale={true} />);
    expect((container.firstChild as HTMLElement).className).toContain("opacity-60");
  });
});
