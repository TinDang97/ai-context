# Phase 12: Manager Analytics - Research

**Researched:** 2026-03-13
**Domain:** Analytics dashboard, Recharts/shadcn charts, FastAPI PostgreSQL aggregation
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| DASH-03 | Manager analytics volume and sentiment trend views (conversation counts by channel/time, sentiment aggregate over 7d/30d) | New FastAPI `GET /api/v1/analytics` endpoint aggregating from `CustomerProfile.channel_history` JSON column and `CustomerProfile.sentiment`; new React `ManagerAnalytics` component with two Recharts charts (BarChart for volume, AreaChart/BarChart for sentiment); date range selector (7d/30d) with 30-second auto-refresh polling hook |
</phase_requirements>

---

## Summary

Phase 12 adds the manager analytics view to the existing dashboard. The `manager` view in `DashboardPage` currently renders a placeholder `"Manager analytics — Phase 12"` div. This phase replaces that placeholder with two charts: a volume chart (conversation counts by day, broken down by channel) and a sentiment trend chart (sentiment label distribution over time).

The data source is the `CustomerProfile` table in PostgreSQL, which already stores `channel_history` (a JSON array of `{channel, conversation_id, timestamp}` entries appended on each conversation) and `sentiment` (the most recent sentiment label per contact). No new database tables or migrations are needed. The `channel_history` column is used to count conversations per channel per day; `sentiment` is the latest label per profile, which approximates the sentiment distribution across the contact base for the selected time window.

The charting library is Recharts (v3) via the shadcn/ui chart primitives (`pnpm dlx shadcn@latest add chart`). The project already uses shadcn, has `components.json` configured, and the `shadcn` package is in `dependencies`. Recharts 3.x supports React 19 (already in use in this project). Charts are composable — no wrapper abstraction lock-in. The analytics data is fetched by a new polling hook `useAnalytics` at a 30-second interval, satisfying the "refreshes automatically every 30-60 seconds" success criterion without WebSocket complexity (explicitly out-of-scope per REQUIREMENTS.md).

**Primary recommendation:** Add one FastAPI endpoint `GET /api/v1/analytics?range=7d|30d` that queries `CustomerProfile` using `jsonb_array_elements` to unnest `channel_history`, groups by day and channel, and returns volume + sentiment aggregates as a single JSON payload. Add a `useAnalytics` hook in the dashboard polling this endpoint at 30 seconds. Replace the placeholder div with a `ManagerAnalytics` component containing two Recharts charts wrapped in `ChartContainer`.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Recharts | 3.8.0 (install via shadcn add chart) | Bar, Area, Line charts for React | Industry standard for React charts; React 19 compatible; shadcn integrates directly |
| shadcn chart primitives | via `pnpm dlx shadcn@latest add chart` | ChartContainer, ChartTooltip, ChartLegend | Already using shadcn in project; provides styled, accessible wrappers around Recharts; copy-owned source code |
| SQLAlchemy `func.text()` + `jsonb_array_elements` | current (already in use) | Unnest channel_history JSON for analytics query | Avoids Python-side aggregation; delegates work to PostgreSQL |
| FastAPI | current (already in use) | New analytics router | Same patterns as `conversations.py`, `assist.py` |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| aiosqlite | current (already in devDeps) | SQLite fallback for analytics tests | Test environment only; production uses asyncpg+PostgreSQL |
| fakeredis | current (already in devDeps) | Not needed for analytics (no Redis) | Not applicable to this phase |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Recharts via shadcn | Tremor | Tremor is purpose-built for dashboards but adds a full dependency tree; project already has shadcn + Tailwind; Recharts via shadcn requires only `recharts` install, no additional abstraction |
| Recharts via shadcn | Chart.js (react-chartjs-2) | Chart.js is heavier, not React-native, more complex to style with Tailwind |
| PostgreSQL `jsonb_array_elements` | Python-side aggregation (fetch all profiles, iterate) | Python-side is O(N profiles) in memory; acceptable for v1.1 self-hosted volumes but less correct; SQL approach is cleaner and more testable |
| Separate endpoints per chart type | Single `/api/v1/analytics?range=7d|30d` endpoint | Single endpoint reduces round-trips; both chart datasets can be computed in one DB query; simpler polling hook |

**Installation:**
```bash
# Widget (from widget/ directory)
pnpm dlx shadcn@latest add chart
# This installs recharts and generates widget/components/ui/chart.tsx
```

---

## Architecture Patterns

### Recommended Project Structure

New files:
```
fastapi/
├── routers/
│   └── analytics.py              # New: GET /api/v1/analytics?range=7d|30d
├── tests/
│   └── test_analytics_router.py  # New: unit tests for analytics endpoint

widget/
├── components/
│   └── ManagerAnalytics.tsx      # New: two-chart analytics view (volume + sentiment)
├── hooks/
│   └── useAnalytics.ts           # New: polling hook for /api/v1/analytics, 30s interval
└── lib/
    └── types.ts                  # Extend: add AnalyticsData, VolumePoint, SentimentPoint types
```

Updated files:
```
widget/
└── app/dashboard/page.tsx        # Replace placeholder div with <ManagerAnalytics />

fastapi/
└── main.py                       # Include analytics router
```

### Pattern 1: Analytics Data Model

The analytics endpoint returns a single payload with both chart datasets:

```typescript
// widget/lib/types.ts additions
export interface VolumePoint {
  date: string;          // "2026-03-07" ISO date
  chat: number;
  email: number;
  voice: number;
  other: number;
}

export interface SentimentPoint {
  date: string;          // "2026-03-07" ISO date
  positive: number;
  neutral: number;
  negative: number;
  frustrated: number;
}

export interface AnalyticsData {
  range: "7d" | "30d";
  volume: VolumePoint[];
  sentiment: SentimentPoint[];
}
```

**Backend Pydantic mirrors:**
```python
# fastapi/routers/analytics.py
from pydantic import BaseModel

class VolumePoint(BaseModel):
    date: str
    chat: int = 0
    email: int = 0
    voice: int = 0
    other: int = 0

class SentimentPoint(BaseModel):
    date: str
    positive: int = 0
    neutral: int = 0
    negative: int = 0
    frustrated: int = 0

class AnalyticsResponse(BaseModel):
    range: str
    volume: list[VolumePoint]
    sentiment: list[SentimentPoint]
```

### Pattern 2: FastAPI Analytics Endpoint with jsonb_array_elements

**What:** Query `customer_profiles.channel_history` JSON column to count conversations by day and channel. Query `customer_profiles.sentiment` + `last_seen` to aggregate sentiment distribution by day.

**Key insight:** `channel_history` stores one entry per conversation with `{channel, conversation_id, timestamp}`. The timestamp in this entry is set at upsert time (`now.isoformat()` in `profile_upsert.py`). This is the authoritative event time for analytics.

**PostgreSQL jsonb_array_elements approach:**
```python
# fastapi/routers/analytics.py
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from db.engine import async_session

@router.get("/api/v1/analytics")
async def get_analytics(range: str = "7d") -> AnalyticsResponse:
    days = 30 if range == "30d" else 7
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    cutoff_str = cutoff.isoformat()

    async with async_session() as session:
        # Volume: unnest channel_history JSON array, group by date + channel
        volume_result = await session.execute(text("""
            SELECT
                DATE(entry->>'timestamp') AS day,
                entry->>'channel' AS channel,
                COUNT(*) AS cnt
            FROM customer_profiles,
                 jsonb_array_elements(channel_history::jsonb) AS entry
            WHERE entry->>'timestamp' >= :cutoff
            GROUP BY day, channel
            ORDER BY day
        """), {"cutoff": cutoff_str})

        # Sentiment: group customer profiles by sentiment + last_seen date
        sentiment_result = await session.execute(text("""
            SELECT
                DATE(last_seen) AS day,
                sentiment,
                COUNT(*) AS cnt
            FROM customer_profiles
            WHERE last_seen >= :cutoff
              AND sentiment IS NOT NULL
            GROUP BY day, sentiment
            ORDER BY day
        """), {"cutoff": cutoff})

    return _build_analytics_response(range, days, volume_result.all(), sentiment_result.all())
```

**SQLite fallback for tests:** `jsonb_array_elements` is PostgreSQL-only. For SQLite tests, use Python-side aggregation. The conftest already uses aiosqlite. Use a feature flag or mock the query result directly in tests.

### Pattern 3: useAnalytics Hook

**What:** Polling hook at 30-second interval. Accepts `range` param. Re-fetches when range changes (immediate re-fetch, not waiting for next poll cycle).

```typescript
// widget/hooks/useAnalytics.ts
"use client";

import { useState, useEffect, useRef } from "react";
import type { AnalyticsData } from "@/lib/types";

type Range = "7d" | "30d";

interface UseAnalyticsResult {
  data: AnalyticsData | null;
  loading: boolean;
  error: string | null;
}

export function useAnalytics(range: Range = "7d"): UseAnalyticsResult {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const cancelledRef = useRef(false);

  useEffect(() => {
    cancelledRef.current = false;
    setLoading(true);

    const fetch = async () => {
      try {
        const res = await globalThis.fetch(`/api/v1/analytics?range=${range}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const json = await res.json() as AnalyticsData;
        if (!cancelledRef.current) {
          setData(json);
          setError(null);
          setLoading(false);
        }
      } catch (err) {
        if (!cancelledRef.current) {
          setError(err instanceof Error ? err.message : "Failed to fetch analytics");
          setLoading(false);
        }
      }
    };

    fetch();
    const id = setInterval(fetch, 30_000);
    return () => {
      cancelledRef.current = true;
      clearInterval(id);
    };
  }, [range]);

  return { data, loading, error };
}
```

**Note:** Use `cancelledRef` (not `cancelled` local variable) because the async fetch may complete after the cleanup runs. The ref approach is consistent with `useAssistStream`'s `cancelled` flag pattern already in the codebase.

### Pattern 4: ManagerAnalytics Component Structure

```typescript
// widget/components/ManagerAnalytics.tsx
"use client";

import { useState } from "react";
import { BarChart, Bar, XAxis, YAxis, CartesianGrid } from "recharts";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  ChartLegend,
  ChartLegendContent,
} from "@/components/ui/chart";
import { useAnalytics } from "@/hooks/useAnalytics";
import type { AnalyticsData } from "@/lib/types";

type Range = "7d" | "30d";

const volumeChartConfig = {
  chat: { label: "Chat", color: "var(--chart-1)" },
  email: { label: "Email", color: "var(--chart-2)" },
  voice: { label: "Voice", color: "var(--chart-3)" },
  other: { label: "Other", color: "var(--chart-4)" },
};

const sentimentChartConfig = {
  positive: { label: "Positive", color: "var(--chart-1)" },
  neutral: { label: "Neutral", color: "var(--chart-2)" },
  negative: { label: "Negative", color: "var(--chart-3)" },
  frustrated: { label: "Frustrated", color: "var(--chart-4)" },
};

export function ManagerAnalytics() {
  const [range, setRange] = useState<Range>("7d");
  const { data, loading, error } = useAnalytics(range);

  return (
    <div className="p-6 space-y-6">
      {/* Date range selector */}
      <div className="flex items-center gap-2">
        <button
          onClick={() => setRange("7d")}
          aria-pressed={range === "7d"}
          className={/* toggle styles */}
        >Last 7 days</button>
        <button
          onClick={() => setRange("30d")}
          aria-pressed={range === "30d"}
          className={/* toggle styles */}
        >Last 30 days</button>
      </div>

      {/* Volume chart */}
      <section>
        <h2 className="text-sm font-semibold mb-2">Conversation Volume by Channel</h2>
        <ChartContainer config={volumeChartConfig} className="min-h-[200px]">
          <BarChart data={data?.volume ?? []}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="date" tickLine={false} />
            <YAxis />
            <ChartTooltip content={<ChartTooltipContent />} />
            <ChartLegend content={<ChartLegendContent />} />
            <Bar dataKey="chat" fill="var(--color-chat)" stackId="a" />
            <Bar dataKey="email" fill="var(--color-email)" stackId="a" />
            <Bar dataKey="voice" fill="var(--color-voice)" stackId="a" />
            <Bar dataKey="other" fill="var(--color-other)" stackId="a" />
          </BarChart>
        </ChartContainer>
      </section>

      {/* Sentiment chart */}
      <section>
        <h2 className="text-sm font-semibold mb-2">Sentiment Trend</h2>
        <ChartContainer config={sentimentChartConfig} className="min-h-[200px]">
          <BarChart data={data?.sentiment ?? []}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="date" tickLine={false} />
            <YAxis />
            <ChartTooltip content={<ChartTooltipContent />} />
            <ChartLegend content={<ChartLegendContent />} />
            <Bar dataKey="positive" fill="var(--color-positive)" stackId="a" />
            <Bar dataKey="neutral" fill="var(--color-neutral)" stackId="a" />
            <Bar dataKey="negative" fill="var(--color-negative)" stackId="a" />
            <Bar dataKey="frustrated" fill="var(--color-frustrated)" stackId="a" />
          </BarChart>
        </ChartContainer>
      </section>
    </div>
  );
}
```

### Pattern 5: Wire ManagerAnalytics into DashboardPage

The Phase 11 `DashboardPage` placeholder is:
```typescript
// Replace this:
<div className="flex items-center justify-center h-full">
  <p className="text-sm text-muted-foreground">Manager analytics — Phase 12</p>
</div>

// With:
<ManagerAnalytics />
```

Import: `import { ManagerAnalytics } from "@/components/ManagerAnalytics";`

### Anti-Patterns to Avoid

- **Building a custom SVG chart:** Recharts handles responsive SVG, tooltips, and accessibility. Do not hand-roll.
- **Polling at 5-second interval for analytics:** The conversation list polls at 5s (real-time agent needs). Analytics is aggregated manager data — 30s interval is specified in success criteria and is explicitly sufficient per REQUIREMENTS.md Out of Scope table.
- **Using `KEYS` or full-table Python aggregation:** Use PostgreSQL SQL for aggregation. Fetch raw profiles and aggregate in Python only as a test fallback.
- **Using `jsonb_array_elements` in SQLite tests:** SQLite does not support `jsonb_array_elements`. Tests must mock the DB query or use a seeded test database with Python-side assertions.
- **Storing analytics in Redis:** Analytics data lives in PostgreSQL `customer_profiles`. Redis is for active conversation buffers and SSE pub/sub. Do not add analytics keys to Redis.
- **Separate endpoints for volume and sentiment:** One endpoint, one fetch, one polling interval. The frontend needs both datasets to render the page.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Chart SVG rendering | Custom SVG charts | Recharts via shadcn `ChartContainer` | Handles responsive layout, tooltips, legends, accessibility, color variables |
| Chart styling/theming | Custom CSS variables for chart colors | shadcn chart primitives CSS var system (`--chart-1` through `--chart-5`) | Already wired to Tailwind CSS variables in `globals.css` |
| Date range state with re-fetch | Custom state/effect combination | `useAnalytics(range)` hook — range as hook parameter triggers `useEffect` re-run | Clean, testable, consistent with `useConversationList` and `useAssistStream` patterns |
| SQL date grouping | Python datetime parsing + dict accumulation | PostgreSQL `DATE(entry->>'timestamp')` with `GROUP BY` | Single SQL round-trip; correct timezone handling; tested at DB layer |

**Key insight:** The shadcn chart component model (copy-owned, composable, Tailwind-styled) is exactly right for this project's existing stack. The only new dependency is `recharts` itself.

---

## Common Pitfalls

### Pitfall 1: jsonb_array_elements Incompatible with SQLite Test Environment
**What goes wrong:** The analytics endpoint uses `jsonb_array_elements` which is PostgreSQL-only. In tests the DB is SQLite (aiosqlite). The test throws `OperationalError: no such function: jsonb_array_elements`.
**Why it happens:** `conftest.py` uses `aiosqlite:///./test.db` (SQLite). The analytics SQL uses a PostgreSQL-specific function.
**How to avoid:** In `test_analytics_router.py`, use `app.dependency_overrides` to inject a mock analytics function, or seed test data in SQLite and implement a SQLite-compatible fallback query path (e.g., use a feature-flagged `select *` + Python aggregation in test mode). The cleanest approach: mock the `async_session` yield to return a mock that returns pre-built result rows.
**Warning signs:** `OperationalError` or `no such function` in test output.

### Pitfall 2: channel_history JSON Column Type in SQLite
**What goes wrong:** `channel_history` is declared as `JSON` in SQLAlchemy. In PostgreSQL it stores `jsonb`. In SQLite it stores as TEXT. The `jsonb_array_elements` cast `channel_history::jsonb` works in PostgreSQL but fails in SQLite.
**Why it happens:** Same root cause as Pitfall 1 — test DB is SQLite.
**How to avoid:** Same mitigation: mock the session in tests rather than executing real SQL.
**Warning signs:** `OperationalError` on `::jsonb` cast in test output.

### Pitfall 3: Empty Analytics Data on Fresh Deploy
**What goes wrong:** Analytics endpoint returns empty arrays for volume and sentiment because no conversations have been processed yet.
**Why it happens:** `customer_profiles` is empty on a fresh install; `channel_history` entries are only written when conversations are ingested and extracted.
**How to avoid:** Frontend must handle `data.volume === []` and `data.sentiment === []` gracefully. Show a "No data for this period" empty state message rather than a broken chart. `ChartContainer` with an empty `data=[]` renders a blank area — this is acceptable for v1.1.
**Warning signs:** White blank chart area with no labels; user confusion about whether the chart loaded.

### Pitfall 4: Recharts React 19 Peer Dependency Conflict
**What goes wrong:** `pnpm add recharts` may warn about peer dependency conflicts with `react-is` when using React 19.
**Why it happens:** Recharts v3 resolved the React 19 issue but may still have `react-is` as a peer dep that needs matching. Earlier in 2025 a manual override was needed.
**How to avoid:** Install via `pnpm dlx shadcn@latest add chart` which handles the install. If peer dep warnings appear, add to `package.json`:
```json
"pnpm": {
  "overrides": {
    "react-is": "^19.0.0"
  }
}
```
**Warning signs:** `pnpm` peer dependency warnings during install; runtime error about `react-is` version mismatch.

### Pitfall 5: Sentiment Query Approximates Rather Than Exact-Period Sentiment
**What goes wrong:** The sentiment query groups by `last_seen` date, but `last_seen` is the timestamp of the most recent conversation extraction for that contact — not the timestamp when the sentiment label was set. For contacts with multiple conversations in the window, only one sentiment value exists per contact (the latest extraction's sentiment).
**Why it happens:** The `CustomerProfile` model stores only the most recent `sentiment` per contact. There is no per-conversation sentiment history table.
**How to avoid:** Document this as an approximation in the UI ("Sentiment distribution of active contacts"). For v1.1 single-tenant this is acceptable — the manager's goal is to see the overall sentiment trend, not per-conversation sentiment. ANALYTICS-01 (sentiment heatmap) is deferred to v2.
**Warning signs:** Manager reports sentiment data "looks wrong" — explain the approximation in a tooltip.

### Pitfall 6: Chart Date Labels Without Formatting
**What goes wrong:** Recharts renders raw ISO date strings like `"2026-03-07T00:00:00"` on the XAxis instead of readable labels like `"Mar 7"`.
**Why it happens:** SQLite/PostgreSQL `DATE()` may return a full datetime string depending on the backend. The frontend renders the raw string.
**How to avoid:** Normalize date strings to `"YYYY-MM-DD"` in the endpoint. Add an `XAxis tickFormatter` on the chart: `tickFormatter={(v) => new Date(v).toLocaleDateString("en-US", { month: "short", day: "numeric" })}`.
**Warning signs:** X-axis shows long ISO strings or overlapping labels.

---

## Code Examples

Verified patterns from existing codebase and official sources:

### FastAPI Analytics Endpoint (volume aggregation)
```python
# Source: SQLAlchemy 2.0 async session pattern (existing db/engine.py) + PostgreSQL jsonb_array_elements
# fastapi/routers/analytics.py

from datetime import datetime, timedelta, timezone
from collections import defaultdict
from fastapi import APIRouter
from sqlalchemy import text
from db.engine import async_session
from pydantic import BaseModel

router = APIRouter(tags=["analytics"])

class VolumePoint(BaseModel):
    date: str
    chat: int = 0
    email: int = 0
    voice: int = 0
    other: int = 0

class SentimentPoint(BaseModel):
    date: str
    positive: int = 0
    neutral: int = 0
    negative: int = 0
    frustrated: int = 0

class AnalyticsResponse(BaseModel):
    range: str
    volume: list[VolumePoint]
    sentiment: list[SentimentPoint]

@router.get("/api/v1/analytics", response_model=AnalyticsResponse)
async def get_analytics(range: str = "7d") -> AnalyticsResponse:
    days = 30 if range == "30d" else 7
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    async with async_session() as session:
        volume_rows = (await session.execute(text("""
            SELECT
                DATE(entry->>'timestamp') AS day,
                entry->>'channel' AS channel,
                COUNT(*) AS cnt
            FROM customer_profiles,
                 jsonb_array_elements(channel_history::jsonb) AS entry
            WHERE entry->>'timestamp' >= :cutoff
            GROUP BY day, channel
            ORDER BY day
        """), {"cutoff": cutoff.isoformat()})).all()

        sentiment_rows = (await session.execute(text("""
            SELECT
                DATE(last_seen) AS day,
                sentiment,
                COUNT(*) AS cnt
            FROM customer_profiles
            WHERE last_seen >= :cutoff
              AND sentiment IS NOT NULL
            GROUP BY day, sentiment
            ORDER BY day
        """), {"cutoff": cutoff})).all()

    return _build_response(range, days, cutoff, volume_rows, sentiment_rows)


def _build_response(
    range_str: str,
    days: int,
    cutoff: datetime,
    volume_rows: list,
    sentiment_rows: list,
) -> AnalyticsResponse:
    """Build day-indexed analytics response with zero-fill for missing days."""
    # Generate all dates in range for zero-fill
    from datetime import date, timedelta as td
    all_dates = [
        (cutoff.date() + td(days=i)).isoformat()
        for i in range(days + 1)
    ]

    # Aggregate volume
    vol: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for day, channel, cnt in volume_rows:
        day_str = day.isoformat() if hasattr(day, "isoformat") else str(day)
        # Normalize channel to known keys
        key = _normalize_channel(channel)
        vol[day_str][key] += int(cnt)

    volume = [
        VolumePoint(
            date=d,
            chat=vol[d].get("chat", 0),
            email=vol[d].get("email", 0),
            voice=vol[d].get("voice", 0),
            other=vol[d].get("other", 0),
        )
        for d in all_dates
    ]

    # Aggregate sentiment
    sent: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for day, label, cnt in sentiment_rows:
        day_str = day.isoformat() if hasattr(day, "isoformat") else str(day)
        if label:
            sent[day_str][label] += int(cnt)

    sentiment = [
        SentimentPoint(
            date=d,
            positive=sent[d].get("positive", 0),
            neutral=sent[d].get("neutral", 0),
            negative=sent[d].get("negative", 0),
            frustrated=sent[d].get("frustrated", 0),
        )
        for d in all_dates
    ]

    return AnalyticsResponse(range=range_str, volume=volume, sentiment=sentiment)


def _normalize_channel(channel: str) -> str:
    """Map raw channel strings to chart-friendly keys."""
    c = (channel or "").lower()
    if "email" in c:
        return "email"
    if "voice" in c or "audio" in c:
        return "voice"
    if "chat" in c or "web" in c or "api" in c:
        return "chat"
    return "other"
```

### shadcn Chart Installation
```bash
# Source: https://ui.shadcn.com/docs/components/chart
# Run from widget/ directory
pnpm dlx shadcn@latest add chart
# Generates: widget/components/ui/chart.tsx
# Installs: recharts (latest)
```

### Recharts BarChart with ChartContainer
```typescript
// Source: https://ui.shadcn.com/charts/bar (official shadcn chart docs)
import { BarChart, Bar, XAxis, YAxis, CartesianGrid } from "recharts";
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  ChartLegend,
  ChartLegendContent,
} from "@/components/ui/chart";

const config = {
  chat: { label: "Chat", color: "var(--chart-1)" },
  email: { label: "Email", color: "var(--chart-2)" },
};

// ChartContainer requires min-h class for responsive sizing
<ChartContainer config={config} className="min-h-[200px] w-full">
  <BarChart data={data} accessibilityLayer>
    <CartesianGrid vertical={false} />
    <XAxis dataKey="date" tickLine={false} />
    <YAxis />
    <ChartTooltip content={<ChartTooltipContent />} />
    <ChartLegend content={<ChartLegendContent />} />
    <Bar dataKey="chat" fill="var(--color-chat)" stackId="a" />
    <Bar dataKey="email" fill="var(--color-email)" stackId="a" />
  </BarChart>
</ChartContainer>
```

### Session Injection for Analytics Tests
```python
# Source: existing conftest.py pattern from fastapi/tests/conftest.py
# Mock the async_session to avoid jsonb_array_elements SQLite incompatibility

from unittest.mock import AsyncMock, MagicMock, patch

async def test_get_analytics_7d(client):
    mock_volume = [(date(2026, 3, 7), "chat", 3)]
    mock_sentiment = [(date(2026, 3, 7), "positive", 2)]

    with patch("routers.analytics.async_session") as mock_session_cls:
        mock_session = AsyncMock()
        mock_session_cls.return_value.__aenter__.return_value = mock_session
        mock_session.execute.side_effect = [
            MagicMock(all=lambda: mock_volume),
            MagicMock(all=lambda: mock_sentiment),
        ]
        response = await client.get("/api/v1/analytics?range=7d")

    assert response.status_code == 200
    body = response.json()
    assert body["range"] == "7d"
    assert len(body["volume"]) == 8  # 7 days + today
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Manager view = placeholder div | Manager analytics with two Recharts charts | Phase 12 | DASH-03 requirement fulfilled |
| No analytics endpoint | `GET /api/v1/analytics?range=7d\|30d` | Phase 12 | Single endpoint for both chart datasets |
| recharts not in project | recharts via `pnpm dlx shadcn@latest add chart` | Phase 12 | New frontend dependency; no new Python dependencies |

**Deprecated/outdated:**
- The Phase 11 placeholder div `"Manager analytics — Phase 12"` — replaced by `<ManagerAnalytics />` in this phase.

---

## Open Questions

1. **SQLite `jsonb_array_elements` incompatibility in tests**
   - What we know: The analytics SQL uses `jsonb_array_elements(channel_history::jsonb)` which is PostgreSQL-only. All existing FastAPI tests use SQLite via aiosqlite.
   - What's unclear: Whether to patch `async_session` at the module level in analytics tests or to add a SQLite fallback code path.
   - Recommendation: Patch `async_session` in analytics tests using `unittest.mock.patch`. This is a well-established pattern in the test suite. Do NOT add a runtime SQLite fallback — that would be dead code in production.

2. **channel_history stores raw Chatwoot channel strings**
   - What we know: `buffer_message_task` passes `channel` directly from the webhook payload (e.g., `"Channel::Email"`, `"Channel::WebWidget"`, `"api"`). `_normalize_channel()` in the analytics endpoint maps these to chart-friendly keys.
   - What's unclear: The full set of channel strings that appear in production. The mapping `chat/web/api → chat`, `email → email`, `voice/audio → voice` covers known cases.
   - Recommendation: Add a catch-all `other` bucket. The plan should include a task to verify the channel string mapping handles the `Channel::` prefix Chatwoot format.

3. **Recharts React 19 peer dependency install behavior**
   - What we know: Recharts 3.8.0 supports React 19 (confirmed via npm search). A `react-is` override may be needed depending on pnpm resolution.
   - What's unclear: Whether `pnpm dlx shadcn@latest add chart` handles the override automatically or leaves a peer dep warning.
   - Recommendation: The plan should include a verification step to confirm `pnpm install` completes without errors after adding chart. If peer dep warning appears, add `pnpm.overrides["react-is"]` to `package.json`.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework — FastAPI | pytest + pytest-asyncio + httpx + unittest.mock |
| Framework — Next.js | vitest 4 + @testing-library/react + jsdom |
| Config file — FastAPI | `fastapi/pyproject.toml` (existing `[tool.pytest.ini_options]`) |
| Config file — Next.js | `widget/vitest.config.mts` (existing) |
| Quick run — FastAPI | `cd fastapi && uv run pytest tests/test_analytics_router.py -x` |
| Quick run — Next.js | `cd widget && pnpm test` |
| Full suite — FastAPI | `cd fastapi && uv run pytest` |
| Full suite — Next.js | `cd widget && pnpm test` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DASH-03 | GET /api/v1/analytics?range=7d returns AnalyticsResponse with volume + sentiment arrays | unit | `cd fastapi && uv run pytest tests/test_analytics_router.py -x` | Wave 0 |
| DASH-03 | GET /api/v1/analytics?range=30d returns 31-element arrays (0-filled) | unit | `cd fastapi && uv run pytest tests/test_analytics_router.py -x` | Wave 0 |
| DASH-03 | ManagerAnalytics renders two ChartContainer elements with range buttons | unit | `cd widget && pnpm test` | Wave 0 |
| DASH-03 | Clicking "Last 30 days" triggers re-fetch with range=30d | unit | `cd widget && pnpm test` | Wave 0 |
| DASH-03 | useAnalytics hook polls at 30s interval | unit (timer mock) | `cd widget && pnpm test` | Wave 0 |
| DASH-03 | DashboardPage manager view renders ManagerAnalytics | unit | `cd widget && pnpm test` | partial (DashboardPage.test.tsx exists, needs new assertion) |

### Sampling Rate
- **Per task commit:** `cd widget && pnpm test` and `cd fastapi && uv run pytest tests/test_analytics_router.py -x -q`
- **Per wave merge:** Full suite green in both widget and fastapi
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `fastapi/tests/test_analytics_router.py` — covers DASH-03 (analytics endpoint, both range values, zero-fill, empty data)
- [ ] `widget/__tests__/ManagerAnalytics.test.tsx` — covers DASH-03 (chart render, range toggle, empty state)
- [ ] `widget/__tests__/useAnalytics.test.ts` — covers DASH-03 (polling interval, range change re-fetch, error handling)
- [ ] `widget/components/ui/chart.tsx` — generated by `pnpm dlx shadcn@latest add chart` (Wave 0 setup step)
- [ ] `widget/__tests__/DashboardPage.test.tsx` — extend existing test to assert `<ManagerAnalytics />` renders in manager view (file exists, needs one new test case)

---

## Sources

### Primary (HIGH confidence)
- Direct codebase inspection — `fastapi/db/models.py` (CustomerProfile schema: `sentiment`, `channel_history` JSON, `last_seen` datetime)
- Direct codebase inspection — `fastapi/services/profile_upsert.py` (channel_history entry format: `{channel, conversation_id, timestamp}`)
- Direct codebase inspection — `fastapi/db/engine.py` (async_session factory, asyncpg for production)
- Direct codebase inspection — `fastapi/tests/conftest.py` (SQLite test environment, fakeredis pattern)
- Direct codebase inspection — `widget/package.json` (React 19.2.3, no recharts currently)
- Direct codebase inspection — `widget/components.json` (shadcn configured, style: base-nova, css variables enabled)
- Direct codebase inspection — `widget/components/ui/` (card.tsx, badge.tsx, button.tsx — shadcn already generating components)
- Direct codebase inspection — `widget/app/dashboard/page.tsx` (Phase 12 placeholder div location confirmed)
- Direct codebase inspection — `widget/hooks/useConversationList.ts` (polling hook pattern to follow for useAnalytics)
- Official shadcn/ui chart docs — https://ui.shadcn.com/docs/components/chart (ChartContainer, ChartTooltip, installation)

### Secondary (MEDIUM confidence)
- WebSearch verified: Recharts 3.8.0 is the latest version as of 2026-03 and supports React 19
- WebSearch verified: shadcn chart primitives are built on recharts; `pnpm dlx shadcn@latest add chart` is the standard install
- WebSearch verified: `jsonb_array_elements` is the standard PostgreSQL approach for unnesting JSON arrays for analytics

### Tertiary (LOW confidence)
- None

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — recharts/shadcn chart confirmed as the right choice for this project's existing stack; versions verified
- Architecture: HIGH — data model fully inspected (CustomerProfile, channel_history JSON schema, upsert logic); all patterns extend existing codebase conventions
- Pitfalls: HIGH — SQLite/jsonb incompatibility is a concrete, verified concern given the test setup; other pitfalls from codebase reading
- Open questions: MEDIUM — channel string normalization and pnpm peer dep behavior are minor unknowns; both have clear resolution paths

**Research date:** 2026-03-13
**Valid until:** 2026-04-13 (stable stack; recharts and shadcn are mature; no fast-moving dependencies added)
