import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { DegradedBanner } from "@/components/DegradedBanner";
import type { AssistStatus } from "@/lib/types";

describe("DegradedBanner", () => {
  it("shows 'AI assist temporarily unavailable' when status is 'stale'", () => {
    render(<DegradedBanner status="stale" />);
    expect(screen.getByText("AI assist temporarily unavailable")).toBeInTheDocument();
  });

  it("shows 'AI assist temporarily unavailable' when status is 'degraded'", () => {
    render(<DegradedBanner status="degraded" />);
    expect(screen.getByText("AI assist temporarily unavailable")).toBeInTheDocument();
  });

  it("shows 'AI assist is starting up' when status is 'connecting'", () => {
    render(<DegradedBanner status="connecting" />);
    expect(screen.getByText("AI assist is starting up")).toBeInTheDocument();
  });

  it("is not rendered when status is 'live'", () => {
    const { container } = render(<DegradedBanner status="live" />);
    expect(container.firstChild).toBeNull();
  });

  it("is not rendered when status is 'idle'", () => {
    const { container } = render(<DegradedBanner status={"idle" as AssistStatus} />);
    expect(container.firstChild).toBeNull();
  });
});
