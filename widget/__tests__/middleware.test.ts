/**
 * Tests for widget/middleware.ts — @supabase/ssr route protection.
 *
 * Mocks @supabase/ssr createServerClient and next/server to verify:
 * - Passthrough when Supabase env vars are not configured
 * - Redirect to /login for unauthenticated protected routes
 * - Passthrough for unauthenticated public routes
 * - Redirect to /dashboard for authenticated users on auth pages
 * - Correct use of getUser() not getSession()
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

// ---------------------------------------------------------------------------
// Hoisted mock functions — must be initialized before vi.mock factories run
// ---------------------------------------------------------------------------
const { mockGetUser, mockRedirect, mockNextResponse } = vi.hoisted(() => {
  return {
    mockGetUser: vi.fn(),
    mockRedirect: vi.fn(),
    mockNextResponse: vi.fn(),
  };
});

vi.mock("@supabase/ssr", () => ({
  createServerClient: vi.fn(() => ({
    auth: {
      getUser: mockGetUser,
    },
  })),
}));

vi.mock("next/server", () => ({
  NextResponse: {
    next: mockNextResponse,
    redirect: mockRedirect,
  },
}));

// ---------------------------------------------------------------------------
// Import after mocks are set up
// ---------------------------------------------------------------------------
import { middleware } from "../middleware";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function fakeResponse(label: string) {
  return { _label: label, cookies: { set: vi.fn() } };
}

function makeRequest(pathname: string, baseUrl = "http://localhost:3000"): any {
  const url = new URL(pathname, baseUrl);
  return {
    nextUrl: { pathname },
    url: url.toString(),
    cookies: {
      getAll: () => [],
      set: vi.fn(),
    },
  };
}

// ---------------------------------------------------------------------------
// Test setup
// ---------------------------------------------------------------------------

beforeEach(() => {
  mockGetUser.mockReset();
  mockRedirect.mockReset();
  mockNextResponse.mockReset();
  // Default: NextResponse.next returns a passthrough response
  mockNextResponse.mockReturnValue(fakeResponse("next"));
  // Default: user is null (unauthenticated)
  mockGetUser.mockResolvedValue({ data: { user: null } });
});

afterEach(() => {
  vi.unstubAllEnvs();
});

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("middleware", () => {
  describe("Supabase not configured", () => {
    it("returns NextResponse.next passthrough when NEXT_PUBLIC_SUPABASE_URL is empty", async () => {
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "");
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "");

      const request = makeRequest("/dashboard");
      await middleware(request);

      expect(mockRedirect).not.toHaveBeenCalled();
      expect(mockNextResponse).toHaveBeenCalledTimes(1);
    });

    it("returns NextResponse.next passthrough when only NEXT_PUBLIC_SUPABASE_ANON_KEY is empty", async () => {
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://example.com");
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "");

      const request = makeRequest("/dashboard");
      await middleware(request);

      expect(mockRedirect).not.toHaveBeenCalled();
    });
  });

  describe("Unauthenticated user (user = null)", () => {
    beforeEach(() => {
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://example.supabase.co");
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "test-anon-key");
      mockGetUser.mockResolvedValue({ data: { user: null } });
    });

    it("redirects /dashboard to /login with ?next= parameter", async () => {
      const redirectResponse = fakeResponse("redirect");
      mockRedirect.mockReturnValue(redirectResponse);

      const request = makeRequest("/dashboard");
      const result = await middleware(request);

      expect(mockRedirect).toHaveBeenCalledTimes(1);
      const redirectUrl: URL = mockRedirect.mock.calls[0][0];
      expect(redirectUrl.pathname).toBe("/login");
      expect(redirectUrl.searchParams.get("next")).toBe("/dashboard");
      expect(result).toBe(redirectResponse);
    });

    it("redirects /dashboard/manager to /login with correct ?next=", async () => {
      mockRedirect.mockReturnValue(fakeResponse("redirect"));

      const request = makeRequest("/dashboard/manager");
      await middleware(request);

      const redirectUrl: URL = mockRedirect.mock.calls[0][0];
      expect(redirectUrl.pathname).toBe("/login");
      expect(redirectUrl.searchParams.get("next")).toBe("/dashboard/manager");
    });

    it("redirects /manager/analytics to /login", async () => {
      mockRedirect.mockReturnValue(fakeResponse("redirect"));

      const request = makeRequest("/manager/analytics");
      await middleware(request);

      const redirectUrl: URL = mockRedirect.mock.calls[0][0];
      expect(redirectUrl.pathname).toBe("/login");
      expect(redirectUrl.searchParams.get("next")).toBe("/manager/analytics");
    });

    it("allows /login without redirect (passthrough)", async () => {
      const request = makeRequest("/login");
      await middleware(request);

      expect(mockRedirect).not.toHaveBeenCalled();
    });

    it("allows /signup without redirect (passthrough)", async () => {
      const request = makeRequest("/signup");
      await middleware(request);

      expect(mockRedirect).not.toHaveBeenCalled();
    });

    it("allows /forgot-password without redirect (passthrough)", async () => {
      const request = makeRequest("/forgot-password");
      await middleware(request);

      expect(mockRedirect).not.toHaveBeenCalled();
    });

    it("allows public root route without redirect", async () => {
      const request = makeRequest("/");
      await middleware(request);

      expect(mockRedirect).not.toHaveBeenCalled();
    });
  });

  describe("Authenticated user (user exists)", () => {
    const mockUser = { id: "user-123", email: "test@example.com" };

    beforeEach(() => {
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://example.supabase.co");
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "test-anon-key");
      mockGetUser.mockResolvedValue({ data: { user: mockUser } });
    });

    it("allows /dashboard access without redirect", async () => {
      const request = makeRequest("/dashboard");
      await middleware(request);

      expect(mockRedirect).not.toHaveBeenCalled();
    });

    it("redirects /login to /dashboard for authenticated users", async () => {
      const redirectResponse = fakeResponse("redirect-to-dashboard");
      mockRedirect.mockReturnValue(redirectResponse);

      const request = makeRequest("/login");
      const result = await middleware(request);

      expect(mockRedirect).toHaveBeenCalledTimes(1);
      const redirectUrl: URL = mockRedirect.mock.calls[0][0];
      expect(redirectUrl.pathname).toBe("/dashboard");
      expect(result).toBe(redirectResponse);
    });

    it("redirects /signup to /dashboard for authenticated users", async () => {
      mockRedirect.mockReturnValue(fakeResponse("redirect"));

      const request = makeRequest("/signup");
      await middleware(request);

      const redirectUrl: URL = mockRedirect.mock.calls[0][0];
      expect(redirectUrl.pathname).toBe("/dashboard");
    });

    it("redirects /forgot-password to /dashboard for authenticated users", async () => {
      mockRedirect.mockReturnValue(fakeResponse("redirect"));

      const request = makeRequest("/forgot-password");
      await middleware(request);

      const redirectUrl: URL = mockRedirect.mock.calls[0][0];
      expect(redirectUrl.pathname).toBe("/dashboard");
    });

    it("allows non-auth non-protected routes without redirect", async () => {
      const request = makeRequest("/api/some-endpoint");
      await middleware(request);

      expect(mockRedirect).not.toHaveBeenCalled();
    });
  });

  describe("getUser() not getSession() contract", () => {
    it("calls getUser exactly once and never calls getSession", async () => {
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://example.supabase.co");
      vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "test-anon-key");
      mockGetUser.mockResolvedValue({ data: { user: null } });

      const request = makeRequest("/login");
      await middleware(request);

      expect(mockGetUser).toHaveBeenCalledTimes(1);
    });
  });
});
