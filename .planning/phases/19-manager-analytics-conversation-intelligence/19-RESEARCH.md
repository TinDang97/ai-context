# Phase 19: Manager Analytics + Conversation Intelligence - Research

**Researched:** 2026-03-16
**Domain:** FastAPI analytics endpoints + Next.js manager dashboard pages
**Confidence:** HIGH

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| MKPI-01 | Manager sees KPI summary strip showing today's conversation volume, frustrated count, and negative+frustrated percentage | New `GET /api/v1/analytics/summary` endpoint querying `customer_profiles` + `conversation_meta`; `TrendKpiRow` component in new manager route |
| MKPI-02 | Volume trend chart upgraded to professional quality with consistent color system, tooltips, and responsive sizing | `ManagerAnalytics` charts already use `ChartContainer`/`ChartTooltip`; add `isAnimationActive={false}`, responsive `className="h-[220px] w-full"` already present; migrate into manager route |
| MKPI-03 | Sentiment distribution chart upgraded to professional quality matching volume chart style | Same as MKPI-02 — both charts exist in `ManagerAnalytics.tsx`, need `isAnimationActive={false}` + migration to manager route |
| MKPI-04 | AI-extracted top issues leaderboard shows most common issue categories ranked by frequency | `GET /api/v1/analytics/summary` includes `top_issues` list from `GROUP BY customer_profiles.issue_category`; `TopIssuesChart` (Recharts horizontal bar) |
| MCONV-01 | Manager can click any conversation to see full AI analysis: emotion journey arc, intent, issue category, key facts, conversation summary, and message thread | New `GET /api/v1/conversations/{id}/detail` endpoint; `EmotionJourney` component already exists; `ConversationDetailPanel` page under manager route |
| MCONV-02 | Frustration escalation feed shows conversations with frustrated sentiment or escalating trend, sorted by intensity, with click-through to drill-down | New `GET /api/v1/analytics/escalations` endpoint filtering `kv_cache` for frustrated/escalating; `EscalationFeed` component; MCONV-01 must exist first as click-through target |
</phase_requirements>

---

## Summary

Phase 19 builds the manager analytics command center on top of the already-functional v1.2 backend. All required data exists in PostgreSQL — `customer_profiles`, `conversation_meta`, `conversation_buffer`, and `kv_cache` — no new AI extraction passes are needed. The phase has two tracks that must be sequenced: backend endpoints first (three new endpoints extending the analytics and conversations routers), then frontend manager pages (consuming those endpoints under the `/dashboard/manager` route structure delivered by Phase 18).

The current `ManagerAnalytics` component is a flat single-file component rendered in `dashboard/page.tsx` via a `ViewMode` toggle. Phase 18 converts this to a proper App Router route tree. Phase 19 assumes `app/dashboard/manager/layout.tsx` and `ManagerSidebar` already exist from Phase 18 and builds the page-level components on top. The key constraint is sequencing: MCONV-01 (conversation drill-down) must be fully functional before MCONV-02 (escalation feed) is built — the feed is only actionable when click-through to conversation detail exists.

The highest-risk item is the `GET /api/v1/conversations/{id}/detail` endpoint, which performs a three-table read (`conversation_buffer` + `customer_profiles` + `kv_cache`) in one response. The existing `conversations.py` router already has N+1 query problems (one SELECT per conversation for message count and last buffer message). The new detail endpoint must use explicit JOINs or batched reads and pass `EXPLAIN ANALYZE` before the frontend is built on top of it. Chart animation is the other known trap: `ManagerAnalytics.tsx` does not currently set `isAnimationActive={false}` on its `<Bar>` components — this must be added when the charts are migrated into the manager route.

**Primary recommendation:** Build backend endpoints first, validate query performance with `EXPLAIN ANALYZE` on realistic data, then build frontend pages in order: charts upgrade (MKPI-02/03), KPI strip (MKPI-01), top issues (MKPI-04), conversation detail (MCONV-01), escalation feed (MCONV-02).

---

## Standard Stack

### Core (no new packages required)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| FastAPI | installed | New analytics + conversations endpoints | Existing backend framework |
| SQLAlchemy async | installed | ORM queries for new endpoints | Established project pattern |
| Next.js App Router | 16.1.6 | Manager route pages | Phase 18 delivers route structure |
| React | 19.2.3 | Page components and hooks | Existing frontend framework |
| Recharts | 2.15.4 | Volume/sentiment/top issues charts | Already used in `ManagerAnalytics.tsx` |
| shadcn/ui | CLI-managed | Card, Table, Badge components | Already installed |
| Tailwind v4 | installed | Styling with CSS variables | Existing design system |
| SWR / fetch | installed | 30s polling hooks | Existing `useAnalytics` pattern |
| Vitest | ^4.1.0 | Frontend unit tests | Existing test framework |
| pytest + pytest-asyncio | installed | Backend endpoint tests | Existing test framework |

### No New NPM Packages Needed

Phase 19 requirements are fully covered by the existing stack. The architecture research specifies `@tanstack/react-table` for conversation explorer, but Phase 19's scope (MCONV-01/MCONV-02) is a drill-down panel and an escalation feed — neither requires a data table with sort/filter/pagination. Both are simple list + detail views using standard shadcn/ui primitives.

**Explicitly excluded for Phase 19:**
- `@tanstack/react-table` — not needed until conversation explorer with full filtering (MCONV-03, deferred to v1.4)
- `@tanstack/react-virtual` — escalation feed will be bounded (top 20 by intensity); no virtualization needed
- `nuqs` — no URL-persisted filter state in Phase 19 scope

---

## Architecture Patterns

### Route Structure (Phase 18 prerequisite)

Phase 19 adds pages under the manager layout delivered by Phase 18:

```
widget/app/
└── dashboard/
    └── manager/
        ├── layout.tsx                   # Phase 18: ManagerSidebar shell
        ├── page.tsx                     # Phase 18: redirect to /manager/trends or default
        └── trends/
            ├── page.tsx                 # Phase 19: KPI strip + volume/sentiment charts + top issues
            └── conversations/
                ├── page.tsx             # Phase 19 (optional): simple list view, or just escalation feed
                └── [id]/
                    └── page.tsx         # Phase 19: MCONV-01 conversation detail
```

**Note on escalation feed placement:** MCONV-02 (escalation feed) can live on the `trends/page.tsx` as a section below the charts, or as a separate `escalations/page.tsx`. The simpler option is co-locating it on the trends page as a third section. The planner should decide — both are valid architecturally.

### Pattern 1: 30s Polling Hook (existing — extend this)

The existing `useAnalytics` hook in `widget/hooks/useAnalytics.ts` implements the canonical polling pattern:

```typescript
// Source: widget/hooks/useAnalytics.ts
const cancelledRef = useRef(false);

useEffect(() => {
  cancelledRef.current = false;
  const fetchAnalytics = async () => { /* ... */ };
  fetchAnalytics();
  const intervalId = setInterval(fetchAnalytics, POLL_INTERVAL_MS);
  return () => {
    cancelledRef.current = true;
    clearInterval(intervalId);
  };
}, [range]);
```

New hooks (`useAnalyticsSummary`, `useEscalations`) MUST follow this exact pattern. Do not create polling hooks without `cancelledRef` and `clearInterval` cleanup.

### Pattern 2: Deep Equality Guard Before setState

`useAnalytics` currently sets state on every poll response without deep equality check. This causes Recharts to re-animate on every 30s poll. The fix must be applied when migrating charts into the manager route:

```typescript
// Source: PITFALLS.md Pitfall 9 — verified pattern
const newJson = JSON.stringify(json);
if (!cancelledRef.current && newJson !== JSON.stringify(dataRef.current)) {
  dataRef.current = json;
  setData(json);
}
```

Alternatively, use a `dataRef` to track previous value by serialized comparison.

### Pattern 3: Backend — analytics.py Extension Pattern

The existing `analytics.py` router uses `async_session` directly (not a dependency injection pattern). New endpoints must follow the same structure:

```python
# Source: fastapi/routers/analytics.py
@router.get("/api/v1/analytics/summary", response_model=SummaryResponse)
async def get_analytics_summary() -> SummaryResponse:
    async with async_session() as session:
        rows = (await session.execute(text("""..."""), {...})).all()
    return _build_summary(rows)
```

### Pattern 4: Three-Table Read for Conversation Detail

The `GET /api/v1/conversations/{id}/detail` endpoint reads from three tables in one request. Must NOT use N+1 queries (the current `list_conversations` endpoint does 3 queries per conversation in a Python loop — this is the anti-pattern to avoid):

```python
# Source: fastapi/routers/conversations.py — this is the anti-pattern to NOT copy
for meta in meta_rows:
    count_result = await session.execute(...)  # N+1
    last_buf_result = await session.execute(...)  # N+1
```

For the detail endpoint, use explicit separate queries with single SELECTs (not a loop):

```python
# Correct pattern for detail endpoint
messages = (await session.execute(
    select(ConversationBuffer)
    .where(ConversationBuffer.conversation_id == conversation_id)
    .order_by(ConversationBuffer.id.asc())
)).scalars().all()

meta = await session.get(ConversationMeta, conversation_id)

profile_result = await session.execute(
    select(CustomerProfile)
    .where(CustomerProfile.chatwoot_contact_id == meta.contact_id)
)
profile = profile_result.scalar_one_or_none()

kv_result = await session.execute(
    select(KvCache.value).where(KvCache.key == f"assist:card:{conversation_id}")
)
assist_raw = kv_result.scalar_one_or_none()
```

This is 4 queries total for a detail page — acceptable for a manager drill-down (not a hot list path).

### Pattern 5: Recharts Chart with No Re-Animation

```typescript
// Source: PITFALLS.md Pitfall 9, ARCHITECTURE.md Pattern notes
<Bar
  dataKey="chat"
  stackId="a"
  fill="var(--color-chat)"
  isAnimationActive={false}   // REQUIRED on all Bar/Line/Area in polling contexts
/>
```

Add `isAnimationActive={false}` to every `<Bar>` in `ManagerAnalytics` charts when migrating. This is not optional — without it charts animate from zero every 30 seconds.

### Pattern 6: Analytics Summary SQL

The KPI strip (MKPI-01) requires a single endpoint returning today's stats. The query must stay under 200ms:

```sql
-- Source: ARCHITECTURE.md analytics/summary endpoint design
SELECT
    COUNT(*)                                          AS total_today,
    COUNT(*) FILTER (WHERE sentiment = 'frustrated')  AS frustrated_count,
    COUNT(*) FILTER (WHERE sentiment IN ('negative','frustrated')) AS neg_or_frustrated
FROM customer_profiles
WHERE DATE(last_seen) = CURRENT_DATE;
```

If `last_seen` does not have an index, this is a full table scan. Check with `EXPLAIN ANALYZE`. Add index if needed:

```sql
CREATE INDEX CONCURRENTLY idx_customer_profiles_last_seen_date
ON customer_profiles (DATE(last_seen));
```

### Pattern 7: Top Issues SQL

The top issues leaderboard (MKPI-04) is a `GROUP BY` aggregate. Keep it simple:

```sql
-- Source: ARCHITECTURE.md v_top_issues view definition
SELECT
    issue_category,
    COUNT(*) AS frequency
FROM customer_profiles
WHERE issue_category IS NOT NULL
  AND last_seen >= NOW() - INTERVAL '30 days'
GROUP BY issue_category
ORDER BY frequency DESC
LIMIT 10;
```

### Pattern 8: Escalations Endpoint SQL

The escalation feed (MCONV-02) reads from `kv_cache` to find frustrated/escalating conversations:

```sql
-- Source: ARCHITECTURE.md escalations endpoint design
SELECT
    cm.conversation_id,
    cm.name AS contact_name,
    cm.channel,
    kv.value AS assist_card
FROM conversation_meta cm
JOIN kv_cache kv
    ON kv.key = 'assist:card:' || cm.conversation_id
WHERE
    (kv.value::jsonb -> 'sentiment' ->> 'label' = 'frustrated'
     OR kv.value::jsonb -> 'sentiment' ->> 'trend' = 'escalating')
    AND (kv.expires_at IS NULL OR kv.expires_at > NOW())
ORDER BY
    (kv.value::jsonb -> 'sentiment' ->> 'intensity')::float DESC
LIMIT 20;
```

This uses JSONB path extraction on `kv_cache.value`. Must run `EXPLAIN ANALYZE` — the join on `kv_cache` by string key pattern is a primary key lookup, not a scan, so it should be fast.

### Recommended File Structure for Phase 19

```
fastapi/routers/
├── analytics.py              # MODIFIED: add /summary + /escalations endpoints
└── conversations.py          # MODIFIED: add /{id}/detail endpoint

widget/app/dashboard/manager/
└── trends/
    ├── page.tsx              # NEW: KPI strip + charts + top issues + escalation feed
    └── conversations/
        └── [id]/
            └── page.tsx      # NEW: conversation detail drill-down

widget/hooks/
├── useAnalyticsSummary.ts    # NEW: polls /api/v1/analytics/summary every 30s
├── useEscalations.ts         # NEW: polls /api/v1/analytics/escalations every 30s
└── useConversationDetail.ts  # NEW: fetches /api/v1/conversations/{id}/detail on demand

widget/components/manager/
├── trends/
│   ├── TrendKpiRow.tsx       # NEW: KPI strip (today's volume, frustrated, %)
│   ├── TopIssuesChart.tsx    # NEW: horizontal bar chart of issue categories
│   └── EscalationFeed.tsx    # NEW: sorted list of frustrated/escalating conversations
└── conversations/
    └── ConversationDetailPanel.tsx  # NEW: full AI analysis view
```

### Anti-Patterns to Avoid

- **N+1 queries in conversation detail:** Use separate single-statement queries, not a Python loop. See `conversations.py` current implementation as the anti-pattern to avoid.
- **Recharts animation on polling charts:** `isAnimationActive` is absent from current `ManagerAnalytics.tsx`. It must be added.
- **Modifying `ManagerAnalytics.tsx` in-place:** The architecture research mandates parallel `-v2` variants for SSE-rendering components. `ManagerAnalytics.tsx` does not render SSE output, so direct migration into the new route is acceptable. However, do not modify `AssistPanel.tsx` or any SSE-rendering component as part of this phase.
- **Missing `cancelledRef` in new polling hooks:** Every `useEffect` with `setInterval` must have `cancelledRef.current = true` in cleanup.
- **Passing full JSON to `pg_notify`:** Phase 19 adds no SSE channels, so this pitfall is not directly applicable. If any notification mechanism is added, use INSERT-before-NOTIFY.
- **KPI query without date index:** `DATE(last_seen) = CURRENT_DATE` expression cannot use a standard index on `last_seen`. Use a functional index or rewrite as `last_seen >= date_trunc('day', now()) AND last_seen < date_trunc('day', now()) + interval '1 day'` to use the existing `last_seen` column with a range index.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Horizontal bar chart for top issues | Custom SVG bar chart | Recharts `BarChart` with `layout="vertical"` | Already installed, consistent with existing charts |
| Sentiment arc visualization | New arc SVG | `EmotionJourney` component | Already built in `widget/components/EmotionJourney.tsx` |
| Conversation summary display | Custom bullets component | `ConversationSummary` component | Already built, reuse in detail panel |
| Deep equality for poll state | Custom recursive equality | `JSON.stringify` comparison | Sufficient for flat analytics payloads |
| KPI stat cards | Custom card layout | shadcn/ui `Card` + `CardHeader` + `CardContent` | Already installed, used in `ManagerAnalytics.tsx` |

---

## Common Pitfalls

### Pitfall 1: Recharts Re-Animation on Every 30s Poll

**What goes wrong:** Charts animate from zero every 30 seconds because `useAnalytics` creates a new array reference on every fetch, even when data is unchanged. Recharts detects the new reference and re-triggers animation.

**Why it happens:** `ManagerAnalytics.tsx` currently has no `isAnimationActive={false}` on `<Bar>` components. The `useAnalytics` hook has no deep equality guard before `setData`.

**How to avoid:** (1) Add `isAnimationActive={false}` to every `<Bar>` in polling chart components. (2) Add `JSON.stringify` deep equality guard in polling hooks before calling `setData`. Both must be done during the migration, not as a follow-up.

**Warning signs:** Charts animate every 30 seconds in the manager view.

### Pitfall 2: N+1 Queries in Conversation Detail

**What goes wrong:** The current `list_conversations` in `conversations.py` does 3 queries per conversation in a Python loop. If the same pattern is copied into the detail endpoint, it runs N queries for N messages.

**Why it happens:** Easy to copy the existing loop pattern without noticing it's N+1.

**How to avoid:** For the detail endpoint, use a single `SELECT ... ORDER BY id ASC` for all messages from `conversation_buffer`. Then one query for `ConversationMeta`, one for `CustomerProfile`, one for `KvCache`. Total: 4 queries. Never loop over messages to fetch related data.

**Warning signs:** Detail endpoint takes >500ms. SQL query log shows >5 queries for one detail request.

### Pitfall 3: Analytics KPI Query Without Date Index

**What goes wrong:** `DATE(last_seen) = CURRENT_DATE` prevents index use on the `last_seen` column. Full table scan on `customer_profiles` for every KPI strip load.

**Why it happens:** The functional expression `DATE(column)` is opaque to the query planner — it cannot match a B-tree index on the raw column value.

**How to avoid:** Use range comparison: `last_seen >= date_trunc('day', now()) AND last_seen < date_trunc('day', now()) + interval '1 day'`. This lets the planner use an index on `last_seen` if one exists. Run `EXPLAIN ANALYZE` before shipping the endpoint.

**Warning signs:** `EXPLAIN ANALYZE` shows `Seq Scan on customer_profiles` with cost >100 rows for the KPI query.

### Pitfall 4: MCONV-02 Built Before MCONV-01

**What goes wrong:** The escalation feed (MCONV-02) lists frustrated conversations but cannot link to detail because the detail route doesn't exist yet. The feed is useless without click-through — it shows alarming numbers with no action path.

**Why it happens:** Temptation to build the "simpler" list before the more complex detail page.

**How to avoid:** Complete MCONV-01 (conversation detail route + API endpoint) before building MCONV-02. The escalation feed rows must link to `/dashboard/manager/trends/conversations/{id}` which requires the detail page to exist.

### Pitfall 5: Percentage Calculation Bug in KPI Strip

**What goes wrong:** If no conversations exist today, `(negative + frustrated) / total` divides by zero. Or the percentage is computed client-side from rounded integers rather than from raw counts, introducing rounding error.

**Why it happens:** Edge cases missed in API design — the backend returns `negative_or_frustrated_pct` as a pre-computed float rather than returning raw counts for the client to compute.

**How to avoid:** Return raw counts (`total_today`, `frustrated_count`, `negative_or_frustrated_count`) from the API. Compute the percentage client-side: `total > 0 ? ((negOrFrustrated / total) * 100).toFixed(1) + '%' : '—'`. Guard zero-division in the component.

---

## Code Examples

### Backend: analytics/summary Endpoint Shape

```python
# Source: ARCHITECTURE.md analytics/summary design + codebase pattern
class KpiSummaryItem(BaseModel):
    total_today: int
    frustrated_count: int
    negative_or_frustrated_count: int

class SummaryResponse(BaseModel):
    kpi: KpiSummaryItem
    top_issues: list[TopIssueItem]  # [{issue_category, frequency}]

class TopIssueItem(BaseModel):
    issue_category: str
    frequency: int

@router.get("/api/v1/analytics/summary", response_model=SummaryResponse)
async def get_analytics_summary() -> SummaryResponse:
    async with async_session() as session:
        kpi_rows = (await session.execute(text("""
            SELECT
                COUNT(*) AS total_today,
                COUNT(*) FILTER (WHERE sentiment = 'frustrated') AS frustrated_count,
                COUNT(*) FILTER (WHERE sentiment IN ('negative','frustrated')) AS neg_or_frustrated
            FROM customer_profiles
            WHERE last_seen >= date_trunc('day', now())
              AND last_seen < date_trunc('day', now()) + interval '1 day'
        """))).all()
        issues_rows = (await session.execute(text("""
            SELECT issue_category, COUNT(*) AS frequency
            FROM customer_profiles
            WHERE issue_category IS NOT NULL
              AND last_seen >= NOW() - INTERVAL '30 days'
            GROUP BY issue_category
            ORDER BY frequency DESC
            LIMIT 10
        """))).all()
    return _build_summary(kpi_rows, issues_rows)
```

### Backend: conversations/{id}/detail Endpoint Shape

```python
# Source: ARCHITECTURE.md conversations/{id}/detail design
class ConversationDetailResponse(BaseModel):
    conversation_id: str
    contact: ContactInfo      # {name, email, tier}
    channel: str
    started_at: str
    message_count: int
    messages: list[MessageItem]       # [{role, content, timestamp}]
    analysis: ConversationAnalysis    # {final_sentiment, sentiment_arc, summary, issue_category}

@router.get("/{conversation_id}/detail", response_model=ConversationDetailResponse)
async def get_conversation_detail(
    conversation_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> ConversationDetailResponse:
    # 4 queries, never a loop
    messages_result = await session.execute(
        select(ConversationBuffer)
        .where(ConversationBuffer.conversation_id == conversation_id)
        .order_by(ConversationBuffer.id.asc())
    )
    ...
```

### Frontend: TrendKpiRow Component

```typescript
// Source: FEATURES.md KPI strip design, ARCHITECTURE.md TrendKpiRow component
interface KpiProps {
  totalToday: number;
  frustratedCount: number;
  negOrFrustratedCount: number;
}

function KpiStat({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <Card>
      <CardContent className="pt-4">
        <p className="text-sm text-muted-foreground">{label}</p>
        <p className={cn("text-2xl font-semibold tabular-nums", highlight && "text-destructive")}>
          {value}
        </p>
      </CardContent>
    </Card>
  );
}
```

### Frontend: useAnalyticsSummary Hook

```typescript
// Source: widget/hooks/useAnalytics.ts — extend this pattern exactly
const POLL_INTERVAL_MS = 30_000;

export function useAnalyticsSummary() {
  const [data, setData] = useState<SummaryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const cancelledRef = useRef(false);
  const dataRef = useRef<string | null>(null);   // for deep equality guard

  useEffect(() => {
    cancelledRef.current = false;
    const fetchSummary = async () => {
      try {
        const response = await fetch("/api/v1/analytics/summary");
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const json = await response.json() as SummaryData;
        const serialized = JSON.stringify(json);
        if (!cancelledRef.current && serialized !== dataRef.current) {
          dataRef.current = serialized;
          setData(json);
          setError(null);
          setLoading(false);
        }
      } catch (err) {
        if (!cancelledRef.current) {
          setError(err instanceof Error ? err.message : "Failed to fetch summary");
          setLoading(false);
        }
      }
    };
    fetchSummary();
    const intervalId = setInterval(fetchSummary, POLL_INTERVAL_MS);
    return () => { cancelledRef.current = true; clearInterval(intervalId); };
  }, []);

  return { data, loading, error };
}
```

### Frontend: EmotionJourney Reuse in Detail Panel

```typescript
// Source: widget/components/EmotionJourney.tsx — already built, wire in
// EmotionJourney expects: journey: Array<SentimentResult & { messageIndex: number }>
// The detail API returns: analysis.sentiment_arc as string[]
// Adapter needed: map string[] to SentimentResult[] with messageIndex

const journey = analysis.sentiment_arc.map((label, idx) => ({
  label: label as SentimentResult["label"],
  intensity: 0.5,    // placeholder — not per-message in arc representation
  trend: "stable" as const,
  messageIndex: idx + 1,
}));

<EmotionJourney journey={journey} />
```

---

## State of the Art

| Old Approach | Current Approach | Phase 19 Change | Impact |
|--------------|------------------|-----------------|--------|
| `ManagerAnalytics` flat component with toggle | Phase 18 delivers `manager/layout.tsx` route | Migrate chart components into `manager/trends/page.tsx` | Clean route isolation, no state leakage |
| No KPI strip | — | Add `GET /api/v1/analytics/summary` + `TrendKpiRow` | MKPI-01 delivered |
| Charts animate on every 30s poll | Recharts default `isAnimationActive=true` | Add `isAnimationActive={false}` on all polling chart `<Bar>` | MKPI-02/03 professional quality |
| No top issues view | — | Add `top_issues` in summary endpoint + `TopIssuesChart` | MKPI-04 delivered |
| No per-conversation detail | — | Add `GET /api/v1/conversations/{id}/detail` + detail page | MCONV-01 delivered |
| No escalation feed | — | Add `GET /api/v1/analytics/escalations` + `EscalationFeed` | MCONV-02 delivered |

---

## Open Questions

1. **Escalation feed placement on page**
   - What we know: MCONV-02 can live on the trends page or as a separate route
   - What's unclear: Whether the planner wants it co-located with charts or on its own page
   - Recommendation: Co-locate on `trends/page.tsx` as a third section below the charts — simpler, avoids an extra route, manager gets all analytics context on one page

2. **Sentiment arc data shape from detail endpoint**
   - What we know: `kv_cache` stores `assist:card:{conv_id}` which has `sentiment.label`, `sentiment.intensity`, `sentiment.trend` (per AssistResponse, not per message)
   - What's unclear: The "emotion journey arc" for MCONV-01 implies per-message sentiment history, but the current data model only stores the latest AssistResponse, not one per message
   - Recommendation: The `sentiment_arc` in the detail response should be derived from `conversation_buffer` messages by returning the final AssistResponse sentiment + a note that per-message arc requires conversation history replay. The `EmotionJourney` component can render a simplified arc from available data. The planner should decide whether to show a single current sentiment state or build a per-message history query.

3. **`last_seen` index coverage for KPI query**
   - What we know: `customer_profiles` has no documented index on `last_seen` in `models.py`
   - What's unclear: Whether the existing query patterns have already prompted index creation via migration
   - Recommendation: Run `EXPLAIN ANALYZE` on the KPI query during Wave 0 or task 1. If Seq Scan appears, add a migration with `CREATE INDEX CONCURRENTLY idx_customer_profiles_last_seen ON customer_profiles (last_seen)` before shipping.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Backend framework | pytest + pytest-asyncio (installed) |
| Frontend framework | Vitest ^4.1.0 (installed) |
| Backend config | `fastapi/pytest.ini` or inline pyproject |
| Frontend config | `widget/vitest.config.*` |
| Backend quick run | `cd fastapi && uv run pytest tests/test_analytics_router.py tests/test_conversations_router.py -x` |
| Backend full suite | `cd fastapi && uv run pytest -x` |
| Frontend quick run | `cd widget && pnpm test -- --run` |
| Frontend full suite | `cd widget && pnpm test` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| MKPI-01 | `GET /api/v1/analytics/summary` returns `total_today`, `frustrated_count`, `negative_or_frustrated_count` | unit | `uv run pytest tests/test_analytics_router.py::test_summary_returns_kpi_fields -x` | ❌ Wave 0 |
| MKPI-01 | KPI strip renders three stat cards with correct labels | unit | `pnpm test -- --run TrendKpiRow` | ❌ Wave 0 |
| MKPI-02 | Volume chart `<Bar>` components have `isAnimationActive={false}` | unit | `pnpm test -- --run ManagerAnalytics` | ❌ Wave 0 |
| MKPI-03 | Sentiment chart `<Bar>` components have `isAnimationActive={false}` | unit | `pnpm test -- --run ManagerAnalytics` | ❌ Wave 0 |
| MKPI-04 | Summary endpoint returns `top_issues` list with `issue_category` + `frequency` fields | unit | `uv run pytest tests/test_analytics_router.py::test_summary_includes_top_issues -x` | ❌ Wave 0 |
| MKPI-04 | `TopIssuesChart` renders horizontal bar chart with correct data keys | unit | `pnpm test -- --run TopIssuesChart` | ❌ Wave 0 |
| MCONV-01 | `GET /api/v1/conversations/{id}/detail` returns messages, analysis, contact fields | unit | `uv run pytest tests/test_conversations_router.py::test_conversation_detail_returns_all_fields -x` | ❌ Wave 0 |
| MCONV-01 | Detail page renders `EmotionJourney`, `ConversationSummary`, issue category, message thread | unit | `pnpm test -- --run ConversationDetailPanel` | ❌ Wave 0 |
| MCONV-02 | `GET /api/v1/analytics/escalations` returns conversations with frustrated or escalating sentiment sorted by intensity | unit | `uv run pytest tests/test_analytics_router.py::test_escalations_returns_sorted_by_intensity -x` | ❌ Wave 0 |
| MCONV-02 | `EscalationFeed` renders conversation rows with sentiment badge and click-through link | unit | `pnpm test -- --run EscalationFeed` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** `cd fastapi && uv run pytest tests/test_analytics_router.py tests/test_conversations_router.py -x` + `cd widget && pnpm test -- --run`
- **Per wave merge:** Full suite — `cd fastapi && uv run pytest -x` + `cd widget && pnpm test`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `fastapi/tests/test_analytics_router.py` — add `test_summary_*` and `test_escalations_*` test functions (file exists, needs new tests)
- [ ] `fastapi/tests/test_conversations_router.py` — add `test_conversation_detail_*` test functions (file exists, needs new tests)
- [ ] `widget/components/manager/trends/TrendKpiRow.test.tsx` — covers MKPI-01
- [ ] `widget/components/manager/trends/TopIssuesChart.test.tsx` — covers MKPI-04
- [ ] `widget/components/manager/conversations/ConversationDetailPanel.test.tsx` — covers MCONV-01
- [ ] `widget/components/manager/trends/EscalationFeed.test.tsx` — covers MCONV-02

---

## Sources

### Primary (HIGH confidence)

- Direct codebase inspection: `fastapi/routers/analytics.py`, `fastapi/routers/conversations.py`, `fastapi/db/models.py`, `fastapi/services/pg_notify.py`, `fastapi/routers/assist.py`, `fastapi/tasks/ingest.py`, `fastapi/main.py`
- Direct codebase inspection: `widget/components/ManagerAnalytics.tsx`, `widget/components/EmotionJourney.tsx`, `widget/hooks/useAnalytics.ts`, `widget/hooks/useAssistStream.ts`, `widget/lib/types.ts`, `widget/app/dashboard/page.tsx`, `widget/package.json`
- `.planning/research/ARCHITECTURE.md` — endpoint designs, SQL schemas, data flows (HIGH confidence, sourced from codebase analysis)
- `.planning/research/PITFALLS.md` — Pitfall 2 (JSONB analytics), Pitfall 3 (hook cleanup), Pitfall 7 (N+1), Pitfall 9 (Recharts animation)
- `.planning/research/FEATURES.md` — feature dependency graph confirming MCONV-01 gates MCONV-02
- `.planning/REQUIREMENTS.md` — MKPI-01..04, MCONV-01..02 requirement text
- `.planning/STATE.md` — Phase 19 sequencing note: "MCONV-01 must be implemented before MCONV-02"

### Secondary (MEDIUM confidence)

- Recharts `isAnimationActive` prop: https://recharts.github.io/en-US/guide/performance/ (documented)
- PostgreSQL functional index for date expression queries: standard PostgreSQL documentation pattern

### Tertiary (LOW confidence)

- None — all findings are grounded in direct codebase inspection or previously verified research documents.

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries verified from installed packages in `widget/package.json` and `fastapi/` imports
- Architecture: HIGH — all endpoint designs sourced from direct codebase inspection + ARCHITECTURE.md which was sourced from same
- SQL queries: HIGH — verified against actual model definitions in `models.py`; EXPLAIN ANALYZE validation required during implementation
- Pitfalls: HIGH — PITFALLS.md sourced from codebase analysis; Recharts animation pitfall confirmed by source inspection of `ManagerAnalytics.tsx` (no `isAnimationActive` present)
- Test infrastructure: HIGH — both pytest and Vitest confirmed installed; test files verified to exist in `fastapi/tests/`

**Research date:** 2026-03-16
**Valid until:** 2026-04-16 (30 days — stable stack, no fast-moving dependencies)
