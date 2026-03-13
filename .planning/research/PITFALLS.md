# Pitfalls Research

**Domain:** AI Customer Intelligence / Agent Assist Platform (Langflow + Chatwoot + Gemini + Claude)
**Researched:** 2026-03-08
**Confidence:** MEDIUM-HIGH (stack-specific findings verified against official docs and GitHub issues; some multi-LLM pipeline findings are MEDIUM from WebSearch)

---

## Critical Pitfalls

### Pitfall 1: Langflow Defaults to SQLite — Silent Data Loss Under Load

**What goes wrong:**
Langflow ships with SQLite as the default database. In multi-instance or horizontally-scaled deployments, concurrent writes cause IO errors. Under Docker Compose restarts without a named volume, flows and global variables are silently destroyed. This has been documented in production incidents (GitHub issue #5340) and caused a near-miss in Langflow 1.7.0 where an upgrade path change made all persisted state unreachable (issue later patched in 1.7.1).

**Why it happens:**
The default configuration is designed for local development. Teams copy it to production without reading the deployment prerequisites. The failure is non-obvious: Langflow starts fine, but concurrent requests cause race conditions on the file lock.

**How to avoid:**
- Set `LANGFLOW_DATABASE_URL=postgresql://...` before the first run; never run production on SQLite
- Use a named Docker volume or persistent Kubernetes PVC for file storage (POSIX-compliant)
- Pin Langflow to a tested version and read the release notes for database migration warnings before every upgrade
- Use Alembic's dry-run migration check (`LANGFLOW_ALEMBIC_DRY_RUN=true`) before upgrading

**Warning signs:**
- IO errors in Langflow logs containing "database is locked"
- Flows disappearing after container restarts
- Missing flows after upgrading Langflow version (especially 1.6.x → 1.7.x path)

**Phase to address:**
Phase 1 (Infrastructure Setup) — PostgreSQL must be the database from day one. Retrofitting after flows are stored in SQLite requires manual export/import with risk of data loss.

---

### Pitfall 2: Langflow Exposed to Unauthenticated RCE by Default

**What goes wrong:**
CVE-2025-3248 (CVSS 9.8) allowed unauthenticated remote code execution via `/api/v1/validate/code` on all Langflow versions before 1.3.0. CVE-2025-34291 (CVSS 9.4) enabled account takeover via a CSRF-like vector on unpatched instances. Both were actively exploited in the wild (CISA KEV, Trend Micro confirmed botnet deployment through Langflow instances). For a self-hosted deployment handling customer conversation data, compromise means full data exfiltration.

**Why it happens:**
Langflow authentication is disabled by default in older versions (before 1.6.0 enforcement). Teams expose the UI on an internal network assuming "it's internal, so it's safe," not realizing the API endpoints are the attack surface.

**How to avoid:**
- Run Langflow >= 1.6.0 (authentication enforced by default)
- Never expose Langflow API or UI to the public internet — place behind a reverse proxy (Nginx/Traefik) with network policy
- Use Kubernetes NetworkPolicy or Docker network segmentation to restrict access to Langflow to only the services that call it
- Disable the `/api/v1/validate/code` endpoint at the reverse proxy level if not needed
- Rotate all API keys and secrets after any version upgrade

**Warning signs:**
- Langflow UI accessible from outside the internal Docker/K8s network
- Running Langflow version < 1.6.0
- Absence of authentication middleware in server logs

**Phase to address:**
Phase 1 (Infrastructure Setup) — network segmentation and auth must be designed before any flow is deployed. Security retrofitting on self-hosted platforms is high-risk.

---

### Pitfall 3: Chatwoot Webhooks Deliver Duplicate Events — No Built-In Idempotency

**What goes wrong:**
Chatwoot has a confirmed bug (GitHub issue #11901, #13144) where `message_created` events are fired multiple times for the same message, especially when messages are sent in rapid succession or when Macros trigger multiple outgoing messages. Users report receiving the same webhook payload 2-3 times. If the Langflow pipeline processes each event naively, the same message triggers multiple LLM calls, multiplying API costs and producing duplicate context card updates in the agent UI.

**Why it happens:**
Chatwoot's webhook system operates on at-least-once delivery semantics (standard for webhooks). The UI does not expose a deduplication mechanism, leaving consumers to implement idempotency themselves.

**How to avoid:**
- Build an idempotency layer at the webhook receiver: store a set of processed `{conversation_id, message_id, event_type}` tuples in Redis with a TTL of 5 minutes
- Reject events with timestamps older than 5 minutes (replay protection using `X-Chatwoot-Timestamp`)
- Verify `X-Chatwoot-Signature` (HMAC-SHA256) on every request — do not process unsigned webhooks
- Design Langflow flows to be idempotent: processing the same input twice must produce the same output without side effects

**Warning signs:**
- LLM API costs higher than expected relative to conversation volume
- Duplicate context card entries appearing in the agent widget for the same message
- Redis queue showing the same `message_id` enqueued multiple times

**Phase to address:**
Phase 2 (Webhook Ingestion) — the idempotency layer must be part of the initial webhook receiver design, not bolted on after observing duplicates in production.

---

### Pitfall 4: Stale Context Delivered to Agents During Long or Multi-Transfer Conversations

**What goes wrong:**
Context cards generated at conversation start become stale as the conversation progresses. An agent receiving a transferred conversation gets the context state from 20 minutes ago, including sentiment scores and suggested actions that no longer reflect what the customer said in the last 10 turns. Worse: if the context pipeline has latency, the agent sees an "updating..." state or no context card at all for the first 30-60 seconds of a conversation.

**Why it happens:**
Teams build context generation as a one-shot pipeline triggered on conversation open, not as an incremental update loop. Real-time assist requires the pipeline to re-run on every significant message, which requires a different architecture (event-driven updates, not batch).

**How to avoid:**
- Trigger context re-generation on every `message_created` event, not just `conversation_created`
- Use a diff-based update strategy: only update fields that changed (sentiment, latest intent) rather than rewriting the full context card
- Cache the last context card per conversation in Redis; serve the cached version immediately while a new pipeline run completes in the background
- Set a maximum staleness threshold (e.g., 60 seconds) and display a visual indicator in the agent widget if context is older than the threshold

**Warning signs:**
- Agent widget showing static context while the conversation is actively progressing
- Context card sentiment score not matching the tone of recent messages
- Agents reporting that suggestions are about topics already resolved in the conversation

**Phase to address:**
Phase 3 (Real-Time Assist Pipeline) — the event-driven update architecture must be designed from the start. Retrofitting incremental updates onto a batch pipeline requires a full rewrite of the Langflow flow triggering logic.

---

### Pitfall 5: LLM Token Cost Explosion from Context Window Bloat

**What goes wrong:**
Multi-turn conversation context is resent to the LLM API on every pipeline invocation. For a 200-turn conversation, the input token count grows proportionally, meaning the 200th invocation costs 20x more than the 10th. In a dual-LLM architecture (Gemini for extraction, Claude for agent assist), both pipelines accumulate context independently, doubling the cost amplification. At 10,000 conversations/day with average conversation length of 30 messages, unoptimized context management can produce API bills of 5-10x what was estimated.

**Why it happens:**
Development testing uses short conversations (5-10 messages). Context management is not a concern at that scale. Production conversations are longer and concurrent, which was not load-tested before launch.

**How to avoid:**
- Implement a sliding context window: pass only the last N messages (recommended: 8-12) plus a compressed summary of earlier turns
- Use Gemini's context caching API (prefix caching) for static parts of the prompt (system prompt, customer profile template) — cached tokens cost ~10x less
- Use Claude's prompt caching for the agent assist system prompt and stable customer profile sections
- Route simple intent classification and entity extraction to Gemini Flash (cheaper) rather than Gemini Pro; reserve Pro/Claude Opus for synthesis and suggestion generation
- Instrument per-conversation token usage from day one using LangFuse or a custom logging layer

**Warning signs:**
- Monthly LLM API cost growing faster than conversation volume
- Individual LLM calls taking >5 seconds (often caused by large context payloads, not model latency)
- Langflow flow execution times increasing over the lifetime of a single conversation

**Phase to address:**
Phase 3 (Real-Time Assist Pipeline) — token management strategy must be designed before going to production. Fixing it retroactively requires rewriting prompt assembly logic in all Langflow flows.

---

### Pitfall 6: Langflow as the Sole Orchestrator — No Fallback, No Circuit Breaker

**What goes wrong:**
Langflow becomes a single point of failure. When Langflow is unavailable (restart, OOM kill, version upgrade), the entire pipeline stops: no context extraction, no agent assist, no CRM enrichment. Agents are left operating blind. Additionally, Langflow flows have no built-in circuit breaker for downstream API failures — if Gemini or Claude returns a 503, the flow either hangs until timeout or crashes, with no graceful degradation.

**Why it happens:**
Langflow's visual flow builder makes it easy to chain components without thinking about failure modes at each step. The default Langflow error handling propagates exceptions to the caller without retry or fallback logic.

**How to avoid:**
- Run at least 2 Langflow replicas behind a load balancer in production (Kubernetes Deployment with `replicas: 3`)
- Build retry logic into each Langflow flow: add a retry component with exponential backoff for all LLM API calls
- Design the agent widget to show a degraded state (last cached context) rather than an error when the pipeline is unavailable
- Implement a health check endpoint that validates both Langflow availability and LLM API connectivity
- Separate the ingestion pipeline (webhook receiver → queue) from the processing pipeline (Langflow) so webhook events are never lost even if Langflow is down

**Warning signs:**
- Single Langflow instance with no replica count set
- Langflow flows with no error handling on LLM call components
- Agent widget showing blank state when Langflow restarts

**Phase to address:**
Phase 1 (Infrastructure Setup) and Phase 3 (Pipeline Design) — the queue-based decoupling must be in the infrastructure layer; the circuit breaker pattern must be in each flow.

---

### Pitfall 7: Voice Transcription Accuracy Degrades 3-6x From Benchmark to Production

**What goes wrong:**
Whisper (and Gemini Audio) achieve sub-5% WER on clean benchmark audio. In production support calls — noisy environments, overlapping speech, domain-specific terminology, accented speakers — WER climbs to 20-40%. Speaker diarization error rates reach 15-25% in real-world conditions (academic models benchmark at 5-8% DER). Downstream context extraction built on noisy transcripts produces unreliable customer profiles and incorrect sentiment signals.

**Why it happens:**
Teams validate voice transcription on their own test recordings (usually clear, one-speaker audio) rather than samples from actual production call environments. The accuracy gap is invisible until real customer calls are processed.

**How to avoid:**
- Collect 20-30 real support call samples (with customer consent) and measure WER/DER before committing to the transcription stack
- Use Whisper large-v3 or faster-whisper with VAD (voice activity detection) preprocessing to segment audio and remove silence before transcription — this is required for real-time streaming
- For real-time use: use faster-whisper (CTranslate2 backend, 4x faster than vanilla Whisper) with chunk sizes of 5-10 seconds, not the default 30-second segments
- Apply a domain-specific vocabulary boost (custom word lists for product names, technical terms) if the ASR model supports it
- Build a confidence-gated pipeline: if transcription confidence is below a threshold, do not pass the transcript to Gemini for extraction; instead flag the segment for review

**Warning signs:**
- Gemini extraction producing "unknown" or "N/A" for most fields on voice conversations
- Customer profile sentiment scores wildly inconsistent between voice and chat conversations about the same topic
- Langflow flow logs showing high extraction error rates on voice-sourced data

**Phase to address:**
Phase 2 (Ingestion Pipeline) — transcription quality gates must be in place before the voice pipeline goes to production. Accuracy validation is a prerequisite, not a post-launch optimization.

---

### Pitfall 8: Chatwoot Agent Widget Has No Official Extension Point for Embedded AI Panels

**What goes wrong:**
Chatwoot does not have a first-class plugin API for embedding custom AI assist panels in the agent workspace. The commonly-used approach is an iframe injected into the contact sidebar (GitHub issue #1587), which has known limitations: cross-origin communication requires `postMessage` event bus, CSS isolation means the panel cannot match Chatwoot's design system, and the iframe resizing behavior is unreliable (events for open/closed state are not always captured). Teams underestimate the integration complexity and discover it late in development.

**Why it happens:**
Chatwoot's documentation focuses on the end-user chat widget, not on extending the agent UI. Teams assume a supported extension mechanism exists without verifying it in the Chatwoot source code and GitHub issues.

**How to avoid:**
- Validate the iframe sidebar injection approach early (Phase 1 spike) using Chatwoot's `ui/WIDGET.md` and the #1587 issue thread — do not assume a cleaner API exists
- Use a `postMessage` event bus for all communication between the agent widget panel and Chatwoot — define the event schema in Phase 1
- Consider a browser extension approach as a fallback if the iframe approach proves too limiting for the required UX
- Design the agent assist panel as a standalone web app that works independently of Chatwoot's internals, not deeply coupled to Chatwoot's Vue.js component tree

**Warning signs:**
- Widget panel sizing/scrolling bugs that only appear inside Chatwoot's iframe
- Events from Chatwoot (conversation changed, agent assigned) not reliably reaching the widget
- CSP (Content Security Policy) headers blocking postMessage communication

**Phase to address:**
Phase 1 (Foundation) — spike the Chatwoot widget integration mechanism as the first technical task. This is a validation gate: if iframe injection is too constrained, the alternative approach must be chosen before building the full UI.

---

### Pitfall 9: Gemini/Claude Dual-LLM Handoff Produces Inconsistent Output Format

**What goes wrong:**
Gemini extracts customer context as structured JSON. Claude receives that JSON as part of its prompt and generates agent-facing summaries. When Gemini's output schema changes (field added, renamed, or null for a new conversation type), Claude receives malformed or unexpected input and either silently produces degraded output or fails the flow entirely. The inconsistency is hard to detect because Claude is good at filling in gaps, so the output looks plausible but is wrong.

**Why it happens:**
No schema contract is enforced between the Gemini extraction step and the Claude consumption step. Langflow components pass raw strings between nodes without type validation.

**How to avoid:**
- Define a Pydantic schema for the customer context object (the handoff payload between Gemini and Claude); validate it at the boundary in the Langflow flow using a custom validation component
- Use Gemini's structured output mode (response_schema parameter) to enforce JSON output rather than parsing unstructured text
- Use Claude's `tool_use` or JSON mode to ensure agent card output is structured and parseable by the widget
- Write an integration test that sends a real conversation through Gemini and asserts the output schema before passing it to Claude

**Warning signs:**
- Claude's context card output containing phrases like "not available" or "unclear" where specific data was expected
- Langflow flow errors with KeyError or JSONDecodeError on the Claude input component
- Agent card fields showing empty values for conversations that should have rich context

**Phase to address:**
Phase 3 (Pipeline Design) — the schema contract must be defined and validated before building the Claude prompt. Do not build Claude prompts against an informal Gemini output format.

---

### Pitfall 10: Real-Time Assist Latency Exceeds Agent UX Threshold

**What goes wrong:**
The full pipeline (webhook received → queue → Langflow → Gemini extraction → Claude synthesis → widget push) takes 8-15 seconds in naive implementations. Agents form their own response in the first 5 seconds of reading a message. If the AI assist arrives after the agent has already committed to a response direction, it is ignored. The platform becomes expensive infrastructure with no adoption.

**Why it happens:**
Each pipeline stage adds latency sequentially: webhook routing (100-500ms), queue dequeue (50-200ms), Langflow orchestration overhead (200-500ms), Gemini API call (500-2000ms), Claude API call (500-3000ms, or 1-5s for streaming first token). Teams optimize each stage in isolation and miss that the sum exceeds the adoption threshold.

**How to avoid:**
- Set a hard latency target of <3 seconds from message received to first widget update (use progressive rendering: show partial results as each stage completes)
- Use streaming APIs for both Gemini and Claude — start rendering the context card as tokens arrive, not after the full response is complete
- Parallelize independent pipeline stages: run Gemini extraction and customer profile lookup concurrently, not sequentially
- Cache stable customer profile data (does not change per-message) in Redis; only re-fetch on cache miss or explicit profile update event
- Pre-warm the Langflow flow execution context — cold start after idle can add 2-5 seconds for the first invocation

**Warning signs:**
- Average pipeline execution time > 5 seconds in Langflow run logs
- Agent widget updating after the agent has already sent a response
- Agents reporting they "don't look at the AI panel" — a leading indicator of latency-driven non-adoption

**Phase to address:**
Phase 3 (Real-Time Assist Pipeline) and Phase 4 (Agent Widget) — latency budget must be defined in Phase 3 and measured end-to-end before Phase 4 UI development begins.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| SQLite as Langflow database | Zero config, fast start | Data loss under concurrency, impossible to scale horizontally | Never in production |
| Polling for conversation updates instead of webhooks | Simpler to implement | High API rate limit consumption, latency scales with poll interval | Never — use webhooks |
| Passing full conversation history to LLM on every call | Accurate context, no summarization logic | Exponential token cost growth, latency degradation on long conversations | MVP only (< 20 messages average), must fix before GA |
| Single Langflow instance without replica | Simpler deployment | Single point of failure for all agent assist | Development only |
| No idempotency on webhook receiver | Faster initial build | Duplicate LLM calls, inflated costs, duplicate widget updates | Never in production |
| Hardcoded Gemini/Claude model versions in flows | Simplicity | Breaking changes on provider model updates | Acceptable if versions are pinned and monitored |
| No schema validation between Gemini and Claude | Faster prototyping | Silent degradation when Gemini output format changes | Prototype only, never past Phase 3 |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Chatwoot Webhooks | Trusting at-most-once delivery; not validating HMAC signature | Validate `X-Chatwoot-Signature` on every request; implement idempotency using `message_id` in Redis |
| Chatwoot Webhooks | Not filtering by event type; processing `conversation_created` and `message_created` with the same handler | Route events to separate Langflow flows; `conversation_created` triggers profile bootstrap, `message_created` triggers incremental context update |
| Langflow API | Calling Langflow flow API without authentication in Langflow >= 1.6.0 | All Langflow API calls require a Bearer token; store it as a Kubernetes secret |
| Gemini API | Using Gemini Pro for all tasks (entity extraction, classification, summarization) | Use Flash for extraction/classification, Pro only for complex multimodal reasoning; route by task complexity |
| Claude API | Sending the full conversation + full customer profile on every message | Use prompt caching for stable system prompt and customer profile prefix; only append new messages |
| Gemini Audio | Sending 30-60 minute call recordings as a single audio file | Segment audio into 5-10 second chunks with VAD preprocessing; stream transcription in real-time |
| Langflow Upgrade | Upgrading Langflow in place without testing flows in the new version | Export all flows to JSON before upgrading; test in a staging environment with the new version before production rollout |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Sequential Gemini → Claude calls (no parallelism) | Pipeline latency > 8s per message | Parallelize independent stages in Langflow; run profile lookup and Gemini extraction concurrently | At first production conversation — there is no scale threshold |
| No Redis cache for customer profiles | Every message triggers a CRM lookup + Gemini re-extraction of static profile data | Cache profile in Redis with TTL tied to last update event; invalidate on `contact_updated` webhook | At > 50 concurrent conversations |
| Langflow with no Prometheus metrics | Blind to latency regressions; no alerting on LLM API errors | Enable `LANGFLOW_PROMETHEUS_ENABLED=True`; connect to Grafana from day one | Invisible until incident |
| Context card rewrite on every message (full render) | Agent widget flickering; perceived latency from full page refresh | Use diff-based updates; only push changed fields to the widget via WebSocket | At > 5 messages per minute in a conversation |
| Gemini 1M context window used for short extraction tasks | 10x unnecessary cost (1M context charged even for 5K token tasks) | Scope context window explicitly; do not enable max-context mode for standard extraction | At > 1,000 conversations/day |
| Whisper 30-second audio segments for real-time transcription | 30-second transcription lag before first text is available | Use faster-whisper with 5-second chunks + VAD; enable streaming mode | From first voice call |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Exposing Langflow API/UI on public network | Full RCE via CVE-2025-3248 / CVE-2025-34291 (CVSS 9.4-9.8, actively exploited) | Place Langflow behind internal network only; use Kubernetes NetworkPolicy to restrict ingress |
| Storing Gemini/Claude API keys in Langflow environment variables without rotation | Key exfiltration if Langflow is compromised; unbounded API spend | Use Kubernetes Secrets or HashiCorp Vault; rotate keys quarterly; set API spend alerts in Google AI Studio and Anthropic Console |
| Not validating Chatwoot webhook signature | Replay attacks; injected events triggering LLM calls with adversarial content | Validate `X-Chatwoot-Signature` HMAC-SHA256 on every request; reject events with timestamps older than 5 minutes |
| Logging full conversation content in Langflow trace logs | Customer PII in log files; compliance violation for self-hosted privacy promise | Redact PII fields before logging; log only conversation ID, turn count, and timing metadata |
| CRM write-back without access control | Any pipeline run can overwrite any customer record | Use a dedicated CRM service account with write access scoped to the fields managed by the pipeline |
| Not pinning Langflow to a specific version | Silent upgrade to a version with a breaking change or new CVE | Pin version in Docker Compose / Helm chart; subscribe to Langflow security advisories |

---

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Showing "generating..." spinner while the full pipeline completes (3-8s) | Agents ignore the widget and form their own answer; adopt rate drops to near zero | Stream partial results progressively: show customer name/tier immediately (from cache), then sentiment, then suggestions as each pipeline stage completes |
| Replacing the entire context card on every message update | Visual disruption; agents lose their reading position | Use in-place field updates; only animate fields that changed; keep static fields (customer profile) stable |
| Surfacing AI suggestions as commands ("You should say...") | Agents feel micromanaged; resistance to adoption | Frame suggestions as options ("Suggested response:" with a copy button); agents should feel augmented, not replaced |
| No visual distinction between high-confidence and low-confidence suggestions | Agents cannot calibrate trust; follow bad suggestions | Show a confidence indicator (HIGH/MEDIUM/LOW) derived from extraction confidence score; visually de-emphasize low-confidence suggestions |
| Context panel visible even when no conversation is selected | Confusing empty states; agents don't understand what the panel is for | Show an onboarding state ("Select a conversation to see AI context") when no conversation is active |

---

## "Looks Done But Isn't" Checklist

- [ ] **Webhook receiver:** Often missing signature validation and idempotency — verify that duplicate `message_id` events are rejected before triggering Langflow
- [ ] **Langflow database:** Appears to work on SQLite — verify `LANGFLOW_DATABASE_URL` points to PostgreSQL in all deployment configs
- [ ] **Context pipeline:** Looks real-time but re-runs only on conversation open — verify `message_created` events trigger incremental updates
- [ ] **Voice transcription:** Works on test audio — verify WER on real production-quality support call samples with background noise
- [ ] **Agent widget:** Renders correctly in isolation — verify it functions inside Chatwoot's sidebar iframe with cross-origin postMessage communication
- [ ] **LLM cost instrumentation:** Pipeline runs but costs are invisible — verify per-conversation token usage is logged and alerted
- [ ] **Gemini-Claude handoff:** Works for happy path — verify Pydantic schema validation catches malformed Gemini output before it reaches Claude
- [ ] **Langflow authentication:** Flows execute — verify Langflow API auth is enforced and all callers use valid tokens (not bypass mode)
- [ ] **CRM enrichment:** Writes customer profiles — verify duplicate write protection prevents profile corruption on duplicate webhook events
- [ ] **Langflow replicas:** Service is running — verify at least 2 replicas are configured with a shared PostgreSQL backend (not shared SQLite)

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| SQLite data loss after scaling | HIGH | Export remaining flows manually from Langflow UI if instance is still readable; restore from last backup; migrate to PostgreSQL; rebuild any lost flows |
| Langflow CVE exploitation | HIGH | Rotate all secrets (API keys, DB passwords) immediately; restore from clean backup; audit logs for data exfiltration; patch to current version |
| Context card staleness discovered in production | MEDIUM | Add `message_created` event trigger to existing Langflow flows; deploy Redis cache for last-known context card; push update without taking pipeline offline |
| Token cost explosion discovered mid-month | MEDIUM | Set hard API spend caps in Google AI Studio and Anthropic Console; immediately implement sliding context window (last 10 messages only); audit long conversations for cost drivers |
| Duplicate webhook events causing inflated costs | LOW | Add Redis-backed idempotency check at webhook receiver; deploy without downtime; replay any events that were incorrectly dropped |
| Voice transcription accuracy below threshold | MEDIUM | Switch from batch Whisper to faster-whisper with VAD preprocessing; add domain vocabulary; A/B test Gemini Audio vs Whisper on production samples before full rollout |
| Langflow upgrade breaks flows | MEDIUM | Restore from pre-upgrade flow JSON exports; roll back Docker image version; test upgrade in staging before re-attempting on production |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Langflow SQLite default → data loss | Phase 1: Infrastructure | `docker exec langflow-db psql -c '\dt'` confirms PostgreSQL schema, not SQLite |
| Langflow unauthenticated RCE | Phase 1: Infrastructure | Curl test confirms 401 on unauthenticated Langflow API calls; network scan confirms no public exposure |
| Chatwoot duplicate webhooks | Phase 2: Ingestion | Load test with rapid message sends; verify Redis dedup counter increments on duplicates |
| Stale context cards | Phase 3: Real-Time Pipeline | End-to-end test: send 10 messages in a conversation; verify context card updates within 3s of each message |
| Token cost explosion | Phase 3: Real-Time Pipeline | Load test with 50-turn conversation; verify per-call token count is bounded by sliding window max |
| Langflow single point of failure | Phase 1: Infrastructure | Kill one Langflow replica; verify pipeline continues processing within 5 seconds |
| Voice transcription accuracy gap | Phase 2: Ingestion | WER test on 20 real call samples; gate voice pipeline launch on < 15% WER |
| Chatwoot widget integration limits | Phase 1: Foundation Spike | Prototype iframe + postMessage communication; verify conversation change events reliably reach the panel |
| Gemini-Claude schema inconsistency | Phase 3: Pipeline Design | Unit test with malformed Gemini output; verify Pydantic validation catches it before Claude invocation |
| End-to-end latency > 3s | Phase 3 + Phase 4 | Measure p95 latency from `message_created` webhook to widget update under 10 concurrent conversations |

---

## Sources

- [Langflow Production Best Practices — Official Docs](https://docs.langflow.org/deployment-prod-best-practices)
- [CVE-2025-3248: Langflow RCE — Zscaler ThreatLabz](https://www.zscaler.com/blogs/security-research/cve-2025-3248-rce-vulnerability-langflow)
- [CVE-2025-3248 Active Exploitation — Recorded Future](https://www.recordedfuture.com/blog/langflow-cve-2025-3248)
- [CVE-2025-34291: Account Takeover RCE — Obsidian Security](https://www.obsidiansecurity.com/blog/cve-2025-34291-critical-account-takeover-and-rce-vulnerability-in-the-langflow-ai-agent-workflow-platform)
- [Langflow Persistence Issue GitHub #5340](https://github.com/langflow-ai/langflow/issues/5340)
- [Chatwoot Duplicate Webhooks GitHub #11901](https://github.com/chatwoot/chatwoot/issues/11901)
- [Chatwoot Macro Webhook Bug GitHub #13144](https://github.com/chatwoot/chatwoot/issues/13144)
- [Chatwoot iframe/sidebar extension GitHub #1587](https://github.com/chatwoot/chatwoot/issues/1587)
- [Context Window Management at Scale — ilovedevops](https://ilovedevops.substack.com/p/context-window-management-at-scale)
- [Why Real-Time Is the Missing Piece in Today's AI Agents — GetStream](https://getstream.io/blog/realtime-ai-agents-latency/)
- [The Context Problem: Why 90% of AI Agents Fail — Conduit](https://conduit.ai/blog/the-context-problem-why-90-of-ai-agents-fail-and-how-we-solved-it)
- [Speaker Diarization: The Hardest Problem — RoamingPigs](https://roamingpigs.com/field-manual/speaker-diarization-hardest/)
- [Whisper Real-Time Streaming — GitHub ufal/whisper_streaming](https://github.com/ufal/whisper_streaming)
- [Gemini API Rate Limits — Google AI Developers](https://ai.google.dev/gemini-api/docs/rate-limits)
- [Langflow 8 Alternatives for Production — ZenML](https://www.zenml.io/blog/langflow-alternatives)
- [Context Drift in Conversational AI — GetMaxim](https://www.getmaxim.ai/articles/how-context-drift-impacts-conversational-coherence-in-ai-systems/)
- [AI Agent Latency — LangChain Blog](https://blog.langchain.com/how-do-i-speed-up-my-agent/)
- [Speech Recognition Accuracy in Production — Deepgram](https://deepgram.com/learn/speech-recognition-accuracy-production-metrics)

---
*Pitfalls research for: AI Customer Intelligence Platform (Langflow + Chatwoot + Gemini + Claude, self-hosted)*
*Researched: 2026-03-08*
