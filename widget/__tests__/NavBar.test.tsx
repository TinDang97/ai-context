import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { NavBar } from "@/components/NavBar";

describe("NavBar", () => {
  it("renders 'Agent' and 'Manager' toggle buttons", () => {
    render(<NavBar view="agent" onViewChange={vi.fn()} />);
    expect(screen.getByText("Agent")).toBeInTheDocument();
    expect(screen.getByText("Manager")).toBeInTheDocument();
  });

  it("clicking 'Manager' calls onViewChange('manager')", () => {
    const onViewChange = vi.fn();
    render(<NavBar view="agent" onViewChange={onViewChange} />);
    fireEvent.click(screen.getByText("Manager"));
    expect(onViewChange).toHaveBeenCalledWith("manager");
  });

  it("clicking 'Agent' calls onViewChange('agent')", () => {
    const onViewChange = vi.fn();
    render(<NavBar view="manager" onViewChange={onViewChange} />);
    fireEvent.click(screen.getByText("Agent"));
    expect(onViewChange).toHaveBeenCalledWith("agent");
  });

  it("active view button has aria-pressed=true", () => {
    render(<NavBar view="agent" onViewChange={vi.fn()} />);
    const agentBtn = screen.getByText("Agent").closest("button");
    expect(agentBtn).toHaveAttribute("aria-pressed", "true");
    const managerBtn = screen.getByText("Manager").closest("button");
    expect(managerBtn).toHaveAttribute("aria-pressed", "false");
  });

  it("renders the app title", () => {
    render(<NavBar view="agent" onViewChange={vi.fn()} />);
    expect(screen.getByText("AI Context Dashboard")).toBeInTheDocument();
  });
});
