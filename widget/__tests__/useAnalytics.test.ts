import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, waitFor, act } from "@testing-library/react";
import { useAnalytics } from "@/hooks/useAnalytics";
import type { AnalyticsData } from "@/lib/types";

const mockAnalyticsData: AnalyticsData = {
  range: "7d",
  volume: [
    { date: "2024-03-01", chat: 10, email: 5, voice: 3, other: 1 },
    { date: "2024-03-02", chat: 12, email: 6, voice: 4, other: 2 },
  ],
  sentiment: [
    { date: "2024-03-01", positive: 8, neutral: 6, negative: 3, frustrated: 1 },
    { date: "2024-03-02", positive: 10, neutral: 5, negative: 2, frustrated: 1 },
  ],
};

const mockAnalyticsData30d: AnalyticsData = {
  ...mockAnalyticsData,
  range: "30d",
};

function makeFetch(data: AnalyticsData) {
  return vi.fn().mockResolvedValue({
    ok: true,
    json: () => Promise.resolve(data),
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("useAnalytics", () => {
  it("fetches on mount and sets data with loading=false", async () => {
    globalThis.fetch = makeFetch(mockAnalyticsData);
    const { result } = renderHook(() => useAnalytics("7d"));

    expect(result.current.loading).toBe(true);
    expect(result.current.data).toBeNull();

    await waitFor(() => expect(result.current.loading).toBe(false));

    expect(result.current.data).toEqual(mockAnalyticsData);
    expect(result.current.error).toBeNull();
    expect(globalThis.fetch).toHaveBeenCalledWith("/api/v1/analytics?range=7d");
  });

  it("re-fetches immediately when range changes", async () => {
    globalThis.fetch = makeFetch(mockAnalyticsData);
    const { result, rerender } = renderHook(({ range }) => useAnalytics(range), {
      initialProps: { range: "7d" as "7d" | "30d" },
    });

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(globalThis.fetch).toHaveBeenCalledTimes(1);
    expect(globalThis.fetch).toHaveBeenCalledWith("/api/v1/analytics?range=7d");

    // Change range to 30d
    globalThis.fetch = makeFetch(mockAnalyticsData30d);
    rerender({ range: "30d" });

    await waitFor(() => {
      expect(globalThis.fetch).toHaveBeenCalledWith("/api/v1/analytics?range=30d");
    });

    await waitFor(() => expect(result.current.data?.range).toBe("30d"));
  });

  it("fires polling interval at 30s", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    globalThis.fetch = makeFetch(mockAnalyticsData);

    const { result } = renderHook(() => useAnalytics("7d"));

    // Let initial fetch complete
    await act(async () => {
      await Promise.resolve();
    });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(globalThis.fetch).toHaveBeenCalledTimes(1);

    // Advance 30 seconds — triggers interval callback
    await act(async () => {
      vi.advanceTimersByTime(30_000);
      await Promise.resolve();
    });

    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalledTimes(2));

    // Advance another 30 seconds
    await act(async () => {
      vi.advanceTimersByTime(30_000);
      await Promise.resolve();
    });

    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalledTimes(3));
  });

  it("sets error on fetch failure but keeps last known data", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    globalThis.fetch = makeFetch(mockAnalyticsData);

    const { result } = renderHook(() => useAnalytics("7d"));

    // Let initial fetch complete
    await act(async () => {
      await Promise.resolve();
    });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data).toEqual(mockAnalyticsData);

    // Replace fetch with a failing one for the next poll
    globalThis.fetch = vi.fn().mockRejectedValue(new Error("Network error"));

    await act(async () => {
      vi.advanceTimersByTime(30_000);
      await Promise.resolve();
    });

    await waitFor(() => expect(result.current.error).toBe("Network error"));

    // Data is preserved from last successful fetch
    expect(result.current.data).toEqual(mockAnalyticsData);
  });

  it("sets error on non-ok HTTP response", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    globalThis.fetch = makeFetch(mockAnalyticsData);

    const { result } = renderHook(() => useAnalytics("7d"));

    await act(async () => {
      await Promise.resolve();
    });
    await waitFor(() => expect(result.current.loading).toBe(false));

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
      json: () => Promise.resolve({}),
    });

    await act(async () => {
      vi.advanceTimersByTime(30_000);
      await Promise.resolve();
    });

    await waitFor(() => expect(result.current.error).toBe("HTTP 500"));
  });

  it("unmount clears interval — no setState after unmount", async () => {
    let resolveFetch!: () => void;
    const fetchPromise = new Promise<void>((resolve) => {
      resolveFetch = resolve;
    });

    globalThis.fetch = vi.fn().mockReturnValueOnce(
      fetchPromise.then(() => ({
        ok: true,
        json: () => Promise.resolve(mockAnalyticsData),
      }))
    );

    const { result, unmount } = renderHook(() => useAnalytics("7d"));

    // Immediately unmount before fetch resolves
    unmount();

    // Resolve after unmount — should not update state or throw
    await act(async () => {
      resolveFetch();
      await Promise.resolve();
    });

    // State remains at initial values since unmount suppresses updates
    expect(result.current.data).toBeNull();
    expect(result.current.loading).toBe(true);
  });
});
