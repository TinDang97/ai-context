import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

// Mock Supabase client
const mockSignUp = vi.fn();

vi.mock("@/lib/supabase/client", () => ({
  createClient: () => ({
    auth: {
      signUp: mockSignUp,
    },
  }),
}));

// Mock next/navigation
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  useSearchParams: () => ({ get: () => null }),
}));

// Mock next/link
vi.mock("next/link", () => ({
  default: ({
    children,
    href,
  }: {
    children: React.ReactNode;
    href: string;
  }) => <a href={href}>{children}</a>,
}));

async function renderSignupPage() {
  const { default: SignupPage } = await import("@/app/signup/page");
  return render(<SignupPage />);
}

describe("SignupPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSignUp.mockResolvedValue({ error: null });
  });

  it("renders email input", async () => {
    await renderSignupPage();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
  });

  it("renders password input", async () => {
    await renderSignupPage();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
  });

  it("renders confirm password input", async () => {
    await renderSignupPage();
    expect(screen.getByLabelText("Confirm password")).toBeInTheDocument();
  });

  it("renders create account button", async () => {
    await renderSignupPage();
    expect(
      screen.getByRole("button", { name: /create account/i })
    ).toBeInTheDocument();
  });

  it("renders sign in link to /login", async () => {
    await renderSignupPage();
    const link = screen.getByRole("link", { name: /sign in/i });
    expect(link).toBeInTheDocument();
    expect(link).toHaveAttribute("href", "/login");
  });

  it("shows error when passwords don't match", async () => {
    await renderSignupPage();

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "test@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "password123" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "differentpassword" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(screen.getByText("Passwords do not match.")).toBeInTheDocument();
    });
  });

  it("shows error when password is too short", async () => {
    await renderSignupPage();

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "test@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "short" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "short" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(
        screen.getByText("Password must be at least 8 characters.")
      ).toBeInTheDocument();
    });
  });

  it("calls signUp on valid form submit", async () => {
    await renderSignupPage();

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "test@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "securepassword123" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "securepassword123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(mockSignUp).toHaveBeenCalledWith({
        email: "test@example.com",
        password: "securepassword123",
        options: expect.objectContaining({
          emailRedirectTo: expect.stringContaining("/auth/confirm"),
        }),
      });
    });
  });

  it("shows success message after signup", async () => {
    await renderSignupPage();

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "test@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "securepassword123" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "securepassword123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(screen.getByText("Check your email")).toBeInTheDocument();
    });
  });

  it("shows error message on signup failure", async () => {
    mockSignUp.mockResolvedValue({
      error: { message: "User already registered" },
    });

    await renderSignupPage();

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "existing@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "securepassword123" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "securepassword123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(screen.getByText("User already registered")).toBeInTheDocument();
    });
  });
});
