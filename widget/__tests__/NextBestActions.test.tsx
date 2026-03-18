import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { NextBestActionsV2 } from "@/components/NextBestActionsV2";
import type { NextBestAction } from "@/lib/types";

const mockActions: NextBestAction[] = [
  { action: "Escalate to billing team", reason: "Complex billing issue", priority: "high" },
  { action: "Send refund confirmation", reason: "Customer requested refund", priority: "medium" },
  { action: "Log feedback", reason: "Minor improvement request", priority: "low" },
];

describe("NextBestActionsV2", () => {
  it("renders all action texts", () => {
    render(<NextBestActionsV2 actions={mockActions} stale={false} />);
    expect(screen.getByText("Escalate to billing team")).toBeInTheDocument();
    expect(screen.getByText("Send refund confirmation")).toBeInTheDocument();
    expect(screen.getByText("Log feedback")).toBeInTheDocument();
  });

  it("renders reason texts", () => {
    render(<NextBestActionsV2 actions={mockActions} stale={false} />);
    expect(screen.getByText("Complex billing issue")).toBeInTheDocument();
    expect(screen.getByText("Customer requested refund")).toBeInTheDocument();
    expect(screen.getByText("Minor improvement request")).toBeInTheDocument();
  });

  it("high-priority card has border-l-priority-high class", () => {
    render(<NextBestActionsV2 actions={mockActions} stale={false} />);
    const highCard = document.querySelector("[data-priority='high']");
    expect(highCard).toBeTruthy();
    expect(highCard!.className).toContain("border-l-priority-high");
  });

  it("high-priority card has bg-priority-high/5 class", () => {
    render(<NextBestActionsV2 actions={mockActions} stale={false} />);
    const highCard = document.querySelector("[data-priority='high']");
    expect(highCard).toBeTruthy();
    expect(highCard!.className).toContain("bg-priority-high/5");
  });

  it("high-priority action text uses font-semibold", () => {
    render(<NextBestActionsV2 actions={mockActions} stale={false} />);
    const actionText = screen.getByText("Escalate to billing team");
    expect(actionText.className).toContain("font-semibold");
  });

  it("medium-priority card has border-l-priority-medium class", () => {
    render(<NextBestActionsV2 actions={mockActions} stale={false} />);
    const medCard = document.querySelector("[data-priority='medium']");
    expect(medCard).toBeTruthy();
    expect(medCard!.className).toContain("border-l-priority-medium");
  });

  it("low-priority card has opacity-70 class", () => {
    render(<NextBestActionsV2 actions={mockActions} stale={false} />);
    const lowCard = document.querySelector("[data-priority='low']");
    expect(lowCard).toBeTruthy();
    expect(lowCard!.className).toContain("opacity-70");
  });

  it("applies opacity-60 to wrapper when stale=true", () => {
    const { container } = render(<NextBestActionsV2 actions={mockActions} stale={true} />);
    expect(container.firstChild).toBeTruthy();
    expect((container.firstChild as HTMLElement).className).toContain("opacity-60");
  });

  it("renders priority badges with semantic token classes (no dark: in badge classes)", () => {
    const { container } = render(<NextBestActionsV2 actions={[mockActions[0]]} stale={false} />);
    expect(container.innerHTML).not.toContain("dark:bg-");
  });
});
