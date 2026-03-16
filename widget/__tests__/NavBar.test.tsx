import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { NavBar } from "@/components/NavBar";

let mockPush: ReturnType<typeof vi.fn>;
let currentPathname = "/dashboard";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  usePathname: () => currentPathname,
}));

beforeEach(() => {
  mockPush = vi.fn();
  currentPathname = "/dashboard";
});

describe("NavBar", () => {
  it("renders 'Agent' and 'Manager' buttons", () => {
    render(<NavBar />);
    expect(screen.getByText("Agent")).toBeInTheDocument();
    expect(screen.getByText("Manager")).toBeInTheDocument();
  });

  it("clicking 'Manager' calls router.push('/dashboard/manager')", () => {
    render(<NavBar />);
    fireEvent.click(screen.getByText("Manager"));
    expect(mockPush).toHaveBeenCalledWith("/dashboard/manager");
  });

  it("clicking 'Agent' calls router.push('/dashboard')", () => {
    currentPathname = "/dashboard/manager";
    render(<NavBar />);
    fireEvent.click(screen.getByText("Agent"));
    expect(mockPush).toHaveBeenCalledWith("/dashboard");
  });

  it("when pathname is '/dashboard', Agent button has aria-selected=true", () => {
    currentPathname = "/dashboard";
    render(<NavBar />);
    const agentBtn = screen.getByText("Agent").closest("button");
    expect(agentBtn).toHaveAttribute("aria-selected", "true");
    const managerBtn = screen.getByText("Manager").closest("button");
    expect(managerBtn).toHaveAttribute("aria-selected", "false");
  });

  it("when pathname is '/dashboard/manager', Manager button has aria-selected=true", () => {
    currentPathname = "/dashboard/manager";
    render(<NavBar />);
    const managerBtn = screen.getByText("Manager").closest("button");
    expect(managerBtn).toHaveAttribute("aria-selected", "true");
    const agentBtn = screen.getByText("Agent").closest("button");
    expect(agentBtn).toHaveAttribute("aria-selected", "false");
  });

  it("renders the app title 'AI Context'", () => {
    render(<NavBar />);
    expect(screen.getByText("AI Context")).toBeInTheDocument();
  });
});
