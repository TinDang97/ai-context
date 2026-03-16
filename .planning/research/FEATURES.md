# Feature Research

**Domain:** Customer support command center — manager oversight + agent workspace (v1.3 UI/UX Redesign)
**Researched:** 2026-03-16
**Confidence:** HIGH (existing codebase analysis + Zendesk/Intercom official docs + competitive research)

---

## Context: What Already Exists (Do Not Rebuild)

The v1.1/v1.2 dashboard ships these working features. v1.3 upgrades them, not replaces them:

**Agent workspace (functional, needs visual polish):**
- Conversation list sidebar with sentiment label, channel, last message preview
- SSE-powered assist panel: ContextCard, SentimentBadge, SuggestedResponses, NextBestActions, ConversationSummary
- EmotionJourney component (built, unused in current layout)
- DegradedBanner + stale indicator
- SkeletonPanel loading state

**Manager analytics (functional, needs expansion):**
- Volume-by-channel stacked bar chart (7d/30d)
- Sentiment-by-day stacked bar chart (7d/30d)
- Range toggle (segmented control)

**Navigation:**
- Role-based agent/manager toggle in NavBar

**Available data (no new AI passes needed):**
- `customer_profiles`: name, sentiment, intent, issue_category, key_facts[], channel_history[], conversation_count, first/last_seen
- `conversation_meta`: conversation_id, contact_id, channel, name, email, created_at
- `conversation_buffer`: per-message content + timestamps (full conversation history)
- `kv_cache` (key `assist:card:{conv_id}`): full AssistResponse — sentiment (label + intensity 0–1 + trend), suggested_responses (text + tone + confidence), next_best_actions (action + reason + priority), conversation_summary[]
- `failed_extractions`: extraction errors by conversation

---

## Feature Landscape

### Table Stakes — Manager Perspective

Features a manager cannot lead effectively without. Missing any = dashboard unusable for oversight.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| KPI summary strip (today's volume, frustrated count, negative+frustrated %) | Zendesk Explore and Intercom both lead with headline numbers; managers check these first thing before anything else | LOW | Computable from existing `customer_profiles` + `conversation_meta`. Requires new `/api/v1/analytics/summary` endpoint |
| Live conversation queue with per-row sentiment indicators | Manager must see which conversations are critical without opening each one. Zendesk live dashboard, Intercom table view, Sprinklr supervisor console all require this | LOW | Data exists: `conversation_meta` + `kv_cache`. Upgrade ConversationItem to show colored sentiment chip + channel badge |
| Conversation explorer with filter by channel + sentiment | Without filtering, the list is unusable beyond ~20 conversations. Intercom inbox search and filter, Zendesk queue filter are both table stakes | MEDIUM | Extend `GET /api/v1/conversations` to accept `?channel=&sentiment=&limit=`. Add filter bar UI component above conversation list |
| Volume trend chart (polished) | Already exists. Must be visually upgraded: proper color system, tooltip, responsive sizing. Zendesk/Intercom ship polished charts — a basic-looking chart undermines manager confidence | LOW | Recharts BarChart exists in ManagerAnalytics.tsx. Visual upgrade only — no backend change |
| Sentiment distribution chart (polished) | Already exists. Same requirement: visual upgrade to professional quality | LOW | Same as above. Consider stacked area chart instead of bar for trend readability |
| Date range selector (7d/30d) | Standard in every analytics tool. Already exists as segmented control | LOW | Exists — no change required |
| Conversation drill-down: click a conversation, see full AI analysis | Managers audit quality, coach agents, and understand escalations by reviewing specific conversations. Without drill-down, the list is a report with no action | MEDIUM | New page/modal: GET `/api/v1/conversations/{id}` (new endpoint). Show: emotion journey arc, AI-extracted intent + issue category, key facts, conversation summary, suggested responses quality, message thread |
| Per-conversation: sentiment arc over time | Understand how sentiment evolved — did the agent recover the situation or lose it? This is a coaching tool | LOW | EmotionJourney component already built. Wire into conversation drill-down view |
| Per-conversation: AI-extracted topics, intent, issue category | Manager needs to know what the conversation was about in 3 seconds, not by reading the transcript | LOW | Data exists: `customer_profiles.intent` + `issue_category` + `key_facts`. Render in drill-down view |
| Empty states with guidance for all views | Empty states without guidance feel broken. Zendesk and Intercom both have polished empty states | LOW | Current empty states are plain text. Upgrade to descriptive empty state with icon + explanation |

### Table Stakes — Agent Perspective

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Visual polish matching Modern SaaS aesthetic | Agents spend 8+ hours/day in this tool. A utilitarian UI causes fatigue. Linear/Vercel-style: clean typography hierarchy, consistent 4pt spacing grid, purposeful color only for signal | MEDIUM | Audit all components against a defined design token system. Fix inconsistent padding, font sizes, border radii. No layout restructuring — visual layer only |
| Prominent sentiment indicator with intensity bar | Agent needs customer mood assessment in under 1 second. Current SentimentBadge shows label only. Intensity (0–1) and trend (escalating/stable/improving) are in the data | LOW | Upgrade SentimentBadge: add intensity progress bar + trend direction arrow. Data already in `kv_cache` |
| Suggested responses with copy-to-clipboard | Currently rendered as text with no copy action — agents cannot use it without manually selecting text. This is a basic usability failure | LOW | Add copy button to each SuggestedResponse item. Browser Clipboard API |
| Next best actions with priority-based visual treatment | High-priority actions must visually pop. Current rendering is a flat list with no visual hierarchy. Priority is in the data | LOW | Upgrade NextBestActions: high = red/orange dot + bold, medium = amber dot, low = muted. Data has `priority: high/medium/low` |
| Tone labels on suggested responses | Three suggested responses already have `tone: empathetic/professional/casual`. Showing tone helps agents pick the right one for context | LOW | Add tone chip above each response in SuggestedResponses component |
| Connection status indicator (persistent, non-intrusive) | Agents must know if assist is live, stale, or degraded at a glance. Current DegradedBanner only shows when degraded — there is no "live" confirmation | LOW | Integrate a persistent status chip in AssistPanel header: green dot "Live", amber "Stale", red "Degraded". Powered by existing AssistStatus type |
| Loading skeleton states (complete coverage) | Prevents layout shift on initial load. SkeletonPanel exists but coverage may be incomplete | LOW | Audit all async components. Ensure every loading state has proper skeleton rather than spinner or blank space |

### Differentiators — Manager Command Center

Features that go beyond what Zendesk Explore or Intercom Reports offer. Unique to this platform because Gemini auto-extracts structured data (intent, issue_category, key_facts, sentiment intensity) that Zendesk/Intercom require manual tagging for.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| AI-extracted top issues leaderboard | Surface the most common `issue_category` values automatically. Zendesk requires manual tag taxonomy setup. Intercom requires AI tagging add-on. This platform delivers it automatically via Gemini extraction — zero configuration | MEDIUM | GROUP BY `customer_profiles.issue_category` ordered by count. New analytics endpoint or extend existing. Horizontal ranked bar chart or ranked list card |
| Frustration escalation feed | Real-time list of conversations with sentiment=frustrated or trend=escalating, sorted by intensity descending. Managers can intervene proactively. Zendesk live dashboard shows queue depth but not AI sentiment escalation | MEDIUM | Filter `kv_cache` entries for frustrated + escalating. 30s poll (matches existing analytics pattern). Clickable rows link to conversation drill-down |
| Sentiment intensity by channel | Not just positive/negative counts — show average sentiment intensity (0.0–1.0) per channel. Richer signal: "voice calls average 0.7 frustration intensity vs chat at 0.3" is actionable | MEDIUM | `kv_cache` stores `sentiment.intensity` per conversation. Aggregate by channel. New analytics endpoint |
| Customer tier distribution with sentiment correlation | VIP / Returning / New breakdown with associated sentiment. "Are VIP customers satisfied?" is a management question neither Zendesk nor Intercom answer out of the box without custom reports | LOW | Derive from `customer_profiles.conversation_count` (proxy for tier: 1 = New, 2–4 = Returning, 5+ = VIP) + sentiment. Extend existing analytics endpoint or compute client-side |
| Tone-matched response confidence display | Three suggested responses already have confidence scores (0–1). Displaying confidence helps agents assess AI quality per conversation. No competitor exposes per-response AI confidence in the agent UI | LOW | Add confidence bar or percentage to each response card. Data already in `suggested_responses[].confidence` |
| Sentiment trend chip in conversation list | Each conversation row shows trend direction (improving/stable/escalating) — not just current label. Helps agents triage before opening. Intercom shows open/snoozed/assigned but not AI trend | LOW | `kv_cache` contains `sentiment.trend`. Add trend arrow icon (up/flat/down) to ConversationItem |

### Anti-Features

Explicitly NOT building in v1.3. Document why to prevent scope creep.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Real-time agent status / availability board | Supervisors want to see who is online and idle | Requires agent auth system (explicitly deferred to future milestone) + presence signaling infrastructure (no agent identity in current data model — `conversation_meta` has no assignee_agent_id) | Add to future milestone backlog. Document as v1.4 prerequisite: agent identity system |
| CSAT / customer satisfaction surveys | Standard in Zendesk/Intercom; managers expect it | No post-conversation survey infrastructure exists. Requires outbound email, survey data model, response collection pipeline. Entirely separate product feature | Document as separate milestone: CSAT collection system |
| SLA breach alerts and timers | Managers want conversations approaching SLA to surface | No SLA configuration system exists. Would require SLA policy model, per-channel rules, timer infrastructure. Out of project scope | SLA system is a product milestone, not a UI feature |
| Customizable widget layout (drag-and-drop) | Modern SaaS trend per industry research | High complexity (Jira/Linear-style layout system). Zero value until core data is proven valuable. Would consume entire milestone budget for one UX feature | Fixed layout for v1.3. Modular layout as future v2 consideration when user demand is confirmed |
| Export to CSV/PDF reports | Stakeholder reporting needs | No auth system means export security is unclear. Adds scope without changing core value for self-hosted operator. Power users can query Postgres directly | Document Postgres query patterns for self-hosted operators |
| Per-agent performance metrics (reply time, CSAT, volume) | Managers want productivity data | No agent identity in data model. `conversation_meta` stores contact_id but no assignee_agent_id. This requires a data model migration and agent identity milestone first | Future milestone: add agent_id to ConversationMeta, build agent performance views |
| Push notification / alerting system (email, Slack, webhook) | Managers want proactive alerts for escalations without watching the dashboard | Requires notification delivery infrastructure entirely outside current stack | Build escalation feed as pull (dashboard view) in v1.3. Push notifications are a separate infrastructure milestone |
| Custom date range picker (beyond 7d/30d) | Analysts want arbitrary date ranges | Adds complexity (calendar picker, validation, performance on large ranges) for minimal incremental value over 30d | 7d/30d covers 95% of operational monitoring needs. Custom range as future enhancement |

---

## Feature Dependencies

```
[Manager KPI Strip]
    └──requires──> [new: GET /api/v1/analytics/summary endpoint]
                       (scalar today-stats: total conversations, frustrated count, avg sentiment)

[Conversation Explorer with Filters]
    └──requires──> [extend: GET /api/v1/conversations?channel=&sentiment= params]
    └──enhances──> [Conversation Drill-Down View] (click-through target)

[Conversation Drill-Down View]
    └──requires──> [new: GET /api/v1/conversations/{id} endpoint]
                       (messages from conversation_buffer + profile from customer_profiles + assist from kv_cache)
    └──requires──> [EmotionJourney component] (exists — wire in)
    └──requires──> [ConversationSummary component] (exists — reuse)
    └──uses──> [per-conversation: intent + issue_category + key_facts from customer_profiles]

[Frustration Escalation Feed]
    └──requires──> [new: GET /api/v1/analytics/escalations endpoint]
                       (kv_cache filter: sentiment.label=frustrated OR sentiment.trend=escalating)
    └──requires──> [Conversation Drill-Down View] (click-through must exist to be actionable)

[AI Top Issues Leaderboard]
    └──requires──> [extend analytics endpoint OR new: GET /api/v1/analytics/issues]
                       (GROUP BY customer_profiles.issue_category ORDER BY count DESC)
    └──independent of──> Conversation Drill-Down View (standalone manager screen)

[Sentiment Intensity by Channel]
    └──requires──> [new: GET /api/v1/analytics/channel-intensity endpoint]
    └──enhances──> [Sentiment Distribution Chart] (adds depth signal)

[Agent Visual Polish]
    └──independent of──> all data features (pure CSS/design token work)
    └──unblocks──> all agent component upgrades (consistent base to build on)
    └──should be completed FIRST in agent phase (design foundation)

[Sentiment Badge Upgrade (intensity + trend)]
    └──requires──> [Agent Visual Polish] (design tokens must exist)
    └──data available──> kv_cache sentiment.intensity + sentiment.trend (no new backend work)

[Copy-to-clipboard on Suggested Responses]
    └──requires──> [Agent Visual Polish] (button styling)
    └──independent of──> all other features (pure frontend, Browser Clipboard API)

[Tone Labels on Suggested Responses]
    └──requires──> [Agent Visual Polish]
    └──data available──> suggested_responses[].tone (no new backend work)

[Sentiment Trend Chip in ConversationItem]
    └──requires──> [Agent Visual Polish]
    └──data available──> kv_cache sentiment.trend (no new backend work)

[Priority Treatment on Next Best Actions]
    └──requires──> [Agent Visual Polish]
    └──data available──> next_best_actions[].priority (no new backend work)
```

### Dependency Notes

- **All agent component upgrades depend on visual polish first.** Define the design token system (colors, spacing, typography) before upgrading individual components, or components will be inconsistent.
- **Conversation drill-down gates the escalation feed.** An escalation feed with no click-through to context is actionless — managers would see alarming numbers with no way to intervene.
- **Three new backend endpoints needed for manager screens:** `/api/v1/analytics/summary`, `/api/v1/analytics/escalations`, extend `/api/v1/conversations` with filters. Plus new `/api/v1/conversations/{id}` detail endpoint.
- **AI top issues and sentiment intensity are independent.** Neither depends on drill-down. They can ship in parallel with or after drill-down.
- **No new AI passes required for any v1.3 feature.** All data is already in PostgreSQL from existing Gemini extraction pipeline. v1.3 is purely frontend + query work.

---

## MVP Definition for v1.3

### Launch With (v1.3 core)

Minimum set that delivers the stated milestone goal: professional Modern SaaS command center for managers and polished workspace for agents.

**Manager command center (4 screens):**
- [ ] KPI summary strip — total conversations today, frustrated count, negative+frustrated % — a manager can assess team health in 5 seconds
- [ ] Volume + sentiment charts (visual upgrade) — professional polish, consistent color system, responsive
- [ ] Conversation explorer with channel + sentiment filter — replaces raw unfiltered list
- [ ] Conversation drill-down view — click any conversation, see full AI analysis (emotion journey, intent, topics, summary)
- [ ] Frustration escalation feed — actionable list sorted by intensity, links to drill-down

**Agent workspace (visual + interaction upgrade):**
- [ ] Design token system applied across all components — consistent spacing, typography, color
- [ ] Sentiment badge with intensity bar + trend arrow
- [ ] Suggested responses with tone labels + copy-to-clipboard
- [ ] Next best actions with priority-based visual treatment
- [ ] Conversation list rows with sentiment trend chip
- [ ] Persistent connection status chip in assist panel header

### Add After Validation (v1.3.x)

Features to add once core manager screens and agent polish are stable and in use.

- [ ] AI top issues leaderboard — confirm manager screens are being used before adding more analytics depth
- [ ] Sentiment intensity by channel — after basic charts confirmed valuable
- [ ] Customer tier distribution chart — low complexity, add when bandwidth available

### Future Consideration (v2+)

- [ ] Conversation resolution tracking (week-over-week issue category comparison) — requires comparison endpoint
- [ ] Key facts frequency / tag cloud — requires text aggregation pipeline
- [ ] Per-agent performance metrics — requires agent identity in data model (separate milestone)
- [ ] CSAT collection system — entirely separate milestone
- [ ] Customizable dashboard layout — after core data value proven, separate milestone

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Agent visual polish (design token system) | HIGH | LOW | P1 — foundation for all other agent work |
| KPI summary strip | HIGH | LOW | P1 |
| Conversation drill-down view | HIGH | MEDIUM | P1 |
| Copy-to-clipboard on suggestions | HIGH | LOW | P1 — basic usability |
| Sentiment badge upgrade (intensity + trend) | HIGH | LOW | P1 |
| Conversation list filters | HIGH | MEDIUM | P1 |
| Volume + sentiment charts (visual upgrade) | MEDIUM | LOW | P1 |
| Frustration escalation feed | HIGH | MEDIUM | P1 |
| Suggested responses: tone labels | MEDIUM | LOW | P1 — data already available |
| Next best actions: priority treatment | MEDIUM | LOW | P1 — data already available |
| Sentiment trend chip in conversation list | MEDIUM | LOW | P2 |
| Persistent connection status chip | MEDIUM | LOW | P2 |
| AI top issues leaderboard | HIGH | MEDIUM | P2 |
| Sentiment intensity by channel | MEDIUM | MEDIUM | P3 |
| Customer tier distribution chart | LOW | LOW | P3 |

---

## Competitor Feature Analysis

| Feature | Zendesk Explore | Intercom Reports | This Platform (v1.3 target) |
|---------|-----------------|-----------------|---------------------------|
| Live conversation queue with sentiment | Agent status + ticket queue; no AI sentiment | Inbox table view with assignee/status; no sentiment | Conversation list with AI sentiment label + trend chip |
| Manager KPI summary | Yes — Analytics Home Screen (enterprise plan) | Yes — inbox overview panel | Yes — KPI strip with today stats |
| Volume trend charts | Yes — polished, flexible date range | Yes — conversation volume by channel | Yes — visual upgrade of existing charts |
| Conversation drill-down with AI analysis | Ticket thread + agent notes only | Conversation thread + Fin AI summary | YES — emotion journey + Gemini intent + issue_category + key_facts + suggested responses |
| Automatic issue categorization | No — requires manual tag taxonomy | Partial — AI tagging on higher plans | YES — fully automatic via Gemini, zero configuration |
| Sentiment intensity scoring | No — not available | No — binary positive/negative only | YES — 0.0–1.0 intensity + escalating/stable/improving trend |
| Escalation feed sorted by intensity | Queue wait time only; no AI intensity | Escalation routing; no intensity ranking | YES — frustrated + escalating sorted by intensity |
| Per-response tone + confidence display | No | No | YES — tone (empathetic/professional/casual) + confidence (0–1) per suggestion |
| Agent status / availability board | Yes — Pro/Enterprise only | Yes | No — requires future agent identity milestone |
| CSAT scores | Yes | Yes | No — requires future CSAT collection milestone |
| SLA breach alerts | Yes | Yes | No — requires future SLA system milestone |
| Custom date range | Yes — flexible date builder | Yes — 7d/30d/custom | 7d/30d only for v1.3 |

**Key competitive position:** This platform cannot match Zendesk/Intercom on agent management features (CSAT, SLA, availability boards) because those require agent identity infrastructure. It surpasses them on AI conversation intelligence: automatic issue extraction, sentiment intensity, per-response tone/confidence, and emotion journey are unavailable in Zendesk/Intercom without expensive third-party integrations.

---

## Sources

- Existing codebase (authoritative): `widget/components/`, `widget/lib/types.ts`, `fastapi/routers/analytics.py`, `fastapi/routers/conversations.py`, `fastapi/db/models.py` — HIGH confidence
- Zendesk Explore live dashboard overview: https://support.zendesk.com/hc/en-us/articles/4408843771546 — HIGH confidence (official docs)
- Zendesk live agent status and activities: https://support.zendesk.com/hc/en-us/articles/4422485166746 — HIGH confidence (official docs)
- Zendesk live performance data by channel: https://support.zendesk.com/hc/en-us/articles/7431948845082 — HIGH confidence (official docs)
- Intercom Inbox overview: https://www.intercom.com/help/en/articles/6258745-the-inbox-explained — HIGH confidence (official docs)
- Intercom inbox search and filter: https://www.intercom.com/help/en/articles/6516006-inbox-search-and-filter — HIGH confidence (official docs)
- Intercom team inbox performance reporting: https://www.intercom.com/help/en/articles/8657805-team-inbox-performance-reporting — HIGH confidence (official docs)
- Sprinklr unified monitoring dashboard (supervisor console patterns): https://www.sprinklr.com/help/articles/reporting-analytics/unified-monitoring-dashboard/ — MEDIUM confidence (vendor product docs)
- Linear UI redesign (design philosophy reference): https://linear.app/now/how-we-redesigned-the-linear-ui — MEDIUM confidence (official Linear engineering blog)
- SaaS dashboard design anatomy 2026: https://www.saasframe.io/blog/the-anatomy-of-high-performance-saas-dashboard-design-2026-trends-patterns — LOW confidence (industry blog, corroborated by higher-confidence sources)
- Modern SaaS dashboard design trends: https://uitop.design/blog/design/top-dashboard-design-trends/ — LOW confidence (industry blog)

---

*Feature research for: AI Context v1.3 — Modern SaaS UI/UX Redesign (manager command center + agent workspace polish)*
*Researched: 2026-03-16*
