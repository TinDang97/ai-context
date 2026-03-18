import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { ConnectionStatus } from "@/components/ConnectionStatus";
import type { AssistStatus } from "@/lib/types";

describe("ConnectionStatus", () => {
  it("renders 'Idle' text when status is idle", () => {
    render(<ConnectionStatus status="idle" />);
    expect(screen.getByText("Idle")).toBeInTheDocument();
  });

  it("renders 'Connecting' text when status is connecting", () => {
    render(<ConnectionStatus status="connecting" />);
    expect(screen.getByText("Connecting")).toBeInTheDocument();
  });

  it("renders 'Live' text when status is live", () => {
    render(<ConnectionStatus status="live" />);
    expect(screen.getByText("Live")).toBeInTheDocument();
  });

  it("renders 'Stale' text when status is stale", () => {
    render(<ConnectionStatus status="stale" />);
    expect(screen.getByText("Stale")).toBeInTheDocument();
  });

  it("renders 'Degraded' text when status is degraded", () => {
    render(<ConnectionStatus status="degraded" />);
    expect(screen.getByText("Degraded")).toBeInTheDocument();
  });

  it("renders a dot element for the idle state", () => {
    const { container } = render(<ConnectionStatus status="idle" />);
    const dot = container.querySelector(".rounded-full");
    expect(dot).toBeTruthy();
  });

  it("renders a pulsing dot for the connecting state", () => {
    const { container } = render(<ConnectionStatus status="connecting" />);
    const dot = container.querySelector(".animate-pulse");
    expect(dot).toBeTruthy();
  });

  it("renders a sentiment-positive dot for the live state", () => {
    const { container } = render(<ConnectionStatus status="live" />);
    const dot = container.querySelector(".bg-sentiment-positive");
    expect(dot).toBeTruthy();
  });

  it("renders a priority-medium dot for the stale state", () => {
    const { container } = render(<ConnectionStatus status="stale" />);
    const dot = container.querySelector(".bg-priority-medium");
    expect(dot).toBeTruthy();
  });

  it("renders a destructive dot for the degraded state", () => {
    const { container } = render(<ConnectionStatus status="degraded" />);
    const dot = container.querySelector(".bg-destructive");
    expect(dot).toBeTruthy();
  });

  it("accepts all valid AssistStatus values without error", () => {
    const statuses: AssistStatus[] = ["idle", "connecting", "live", "stale", "degraded"];
    statuses.forEach((status) => {
      const { unmount } = render(<ConnectionStatus status={status} />);
      unmount();
    });
  });
});
