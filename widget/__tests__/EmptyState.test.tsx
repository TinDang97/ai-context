import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { EmptyState } from "@/components/EmptyState";
import { MessageCircle } from "lucide-react";

describe("EmptyState", () => {
  it("renders the title text", () => {
    render(
      <EmptyState
        icon={MessageCircle}
        title="No active conversations"
        description="Conversations will appear here when customers reach out"
      />
    );
    expect(screen.getByText("No active conversations")).toBeInTheDocument();
  });

  it("renders the description text", () => {
    render(
      <EmptyState
        icon={MessageCircle}
        title="No active conversations"
        description="Conversations will appear here when customers reach out"
      />
    );
    expect(
      screen.getByText("Conversations will appear here when customers reach out")
    ).toBeInTheDocument();
  });

  it("renders the icon component", () => {
    const { container } = render(
      <EmptyState
        icon={MessageCircle}
        title="No items"
        description="Nothing here yet"
      />
    );
    // lucide icons render as SVG elements
    const svg = container.querySelector("svg");
    expect(svg).toBeTruthy();
  });

  it("renders with a centered layout", () => {
    const { container } = render(
      <EmptyState
        icon={MessageCircle}
        title="No items"
        description="Nothing here yet"
      />
    );
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.className).toContain("text-center");
  });

  it("renders with custom title and description", () => {
    render(
      <EmptyState
        icon={MessageCircle}
        title="Custom Title"
        description="Custom description text"
      />
    );
    expect(screen.getByText("Custom Title")).toBeInTheDocument();
    expect(screen.getByText("Custom description text")).toBeInTheDocument();
  });
});
