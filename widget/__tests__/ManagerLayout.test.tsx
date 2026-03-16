import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

// Mock next/navigation
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/dashboard/manager",
}));

// Mock useAnalytics (used by ManagerAnalytics)
vi.mock("@/hooks/useAnalytics", () => ({
  useAnalytics: vi.fn(() => ({
    data: {
      range: "7d",
      volume: [{ date: "2024-03-01", chat: 10, email: 5, voice: 3, other: 1 }],
      sentiment: [
        {
          date: "2024-03-01",
          positive: 8,
          neutral: 6,
          negative: 3,
          frustrated: 1,
        },
      ],
    },
    loading: false,
    error: null,
  })),
}));

// Mock shadcn sidebar to avoid browser API issues (cookies, ResizeObserver)
vi.mock("@/components/ui/sidebar", () => ({
  SidebarProvider: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="sidebar-provider">{children}</div>
  ),
  Sidebar: ({ children }: { children: React.ReactNode }) => (
    <nav data-testid="sidebar">{children}</nav>
  ),
  SidebarContent: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
  SidebarHeader: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
  SidebarMenu: ({ children }: { children: React.ReactNode }) => (
    <ul>{children}</ul>
  ),
  SidebarMenuItem: ({ children }: { children: React.ReactNode }) => (
    <li>{children}</li>
  ),
  SidebarMenuButton: ({
    children,
    render: renderProp,
  }: {
    children?: React.ReactNode;
    render?: React.ReactNode;
    isActive?: boolean;
  }) => <div>{renderProp ?? children}</div>,
}));

describe("ManagerLayout", () => {
  it("renders ManagerSidebar with 'Manager' header and 'Overview' link", async () => {
    const { default: ManagerLayout } = await import(
      "@/app/dashboard/manager/layout"
    );
    render(
      <ManagerLayout>
        <div>test children</div>
      </ManagerLayout>
    );
    expect(screen.getByText("Manager")).toBeInTheDocument();
    expect(screen.getByText("Overview")).toBeInTheDocument();
  });

  it("renders children content", async () => {
    const { default: ManagerLayout } = await import(
      "@/app/dashboard/manager/layout"
    );
    render(
      <ManagerLayout>
        <div>test children</div>
      </ManagerLayout>
    );
    expect(screen.getByText("test children")).toBeInTheDocument();
  });
});

describe("ManagerPage", () => {
  it("renders ManagerAnalytics placeholder content", async () => {
    const { default: ManagerPage } = await import(
      "@/app/dashboard/manager/page"
    );
    render(<ManagerPage />);
    expect(
      screen.getByText("Conversation Volume by Channel")
    ).toBeInTheDocument();
  });
});
