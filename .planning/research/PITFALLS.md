# Pitfalls Research

**Domain:** AI Customer Intelligence Platform — v1.1 Migration (Langflow webhook trigger, generic webhook schema, standalone dashboard, aictx rename)
**Researched:** 2026-03-13
**Confidence:** HIGH (codebase read directly; Langflow webhook behavior verified against official docs; rename/migration patterns from official Docker Compose docs and community post-mortems)

---

## Critical Pitfalls

### Pitfall 1: Langflow Webhook Returns "Task Started" — Never the Flow Result

**What goes wrong:**
The Langflow `/api/v1/webhook/{flow_id}` endpoint returns immediately with `{"status": "in progress", "message": "Task started in the background"}`. It does not return flow results to the caller and has no built-in callback URL mechanism. Teams switching from pull-based `/api/v1/run/{flow_id}` assume the webhook endpoint works similarly — they trigger it and wait for a result. The result never comes. The flow runs in the background and its output is inaccessible to aictx unless a second call path is wired up explicitly.

**Why it happens:**
The Langflow `/run` endpoint is synchronous: aictx POSTs, waits, receives the full output. Teams model the webhook endpoint the same way. The Langflow docs describe the webhook endpoint as "fire-and-forget" but do not prominently explain how to retrieve results from a webhook-triggered flow. This is the core architectural mismatch when moving from pull to push.

**How to avoid:**
The only way to get flow results from a webhook-triggered Langflow flow is to have Langflow call back to aictx. The flow must end with an HTTP Request component that POSTs its output to an aictx endpoint (e.g., `POST /api/v1/internal/langflow-callback`). aictx must expose this endpoint before Langflow is reconfigured. The full round-trip is: aictx receives external webhook → triggers Langflow webhook → Langflow runs flow → Langflow calls aictx callback with result → aictx processes result.

- Implement `POST /api/v1/internal/langflow-callback` on aictx first
- Langflow flow must include an HTTP Request component as its terminal node
- Pass the `conversation_id` and `contact_id` in the webhook trigger payload so Langflow can include them in the callback
- The callback endpoint must be reachable from Langflow on the `internal` Docker network: `http://aictx:8000/api/v1/internal/langflow-callback`
- Never call the Langflow `/run` endpoint from inside a Celery task if moving to webhook mode — this creates two active code paths for the same operation

**Warning signs:**
- aictx triggers Langflow webhook and flow runs (visible in Langflow UI) but no downstream action occurs
- Celery tasks complete successfully but `customer_profiles` table never updates
- Extraction and assist still work only in the `EXTRACTION_MODE=gemini` / `ASSIST_MODE=anthropic` fallback paths
- Langflow flow logs show successful execution but no corresponding callback log in aictx

**Phase to address:**
Phase 1 (Langflow Webhook Integration) — design the callback endpoint before any webhook trigger code is written. The callback contract (schema, auth, idempotency) must be finalized before the Langflow flow is built.

---

### Pitfall 2: Chatwoot-Specific Assumptions Embedded Deep in the Ingest Pipeline

**What goes wrong:**
The current `webhooks.py` router hardcodes Chatwoot field paths throughout: `payload.get("meta", {}).get("sender", {}).get("id")`, `payload.get("conversation", {}).get("meta")`, `payload.get("inbox", {}).get("channel_type")`. These fields are Chatwoot-specific and do not exist in other platform payloads. The `hmac_verifier.py` dependency hardcodes Chatwoot header names (`X-Chatwoot-Signature`, `X-Chatwoot-Timestamp`) and Chatwoot's specific signing format (`sha256=HMAC-SHA256(secret, "{timestamp}.{body}")`). If a developer adds a generic `/api/v1/webhooks/generic` endpoint without extracting these Chatwoot assumptions into a separate adapter, the "generic" endpoint silently tries to parse generic payloads as Chatwoot payloads and produces wrong `contact_id=0`, `channel="unknown"` values — valid enough to not crash, but wrong enough to corrupt customer profiles.

**Why it happens:**
The v1.0 implementation was intentionally Chatwoot-specific. Moving to platform-agnostic does not mean deleting that code — it means adding an adapter layer that Chatwoot still uses, while generic payloads use a different path. Teams often try to add a single `generic` endpoint and use `if platform == "chatwoot"` branches inline, which mixes concerns and still couples the extraction logic to platform field shapes.

**How to avoid:**
Define a `GenericWebhookPayload` Pydantic model first, with fields: `event_id`, `event_type`, `platform`, `conversation_id`, `contact_id`, `contact_email`, `contact_name`, `channel`, `content`, `timestamp`. This is the normalized schema all downstream tasks receive. Create a `chatwoot_adapter.py` that converts the Chatwoot raw payload into `GenericWebhookPayload`. The existing `/api/v1/webhooks/chatwoot` endpoint continues to use the Chatwoot adapter. The new `/api/v1/webhooks/generic` endpoint accepts pre-normalized payloads and validates them directly against `GenericWebhookPayload`. No platform field paths appear in ingest tasks or extraction services.

- Keep `verify_chatwoot_signature` as a Chatwoot-specific dependency — do not rename it to something generic
- The generic endpoint needs its own signature verification strategy (HMAC with a platform-provided secret, passed as a header)
- Redis deduplication key must use `event_id` from the generic schema, not Chatwoot's `payload.get("id")` which may be `0` or missing for non-Chatwoot payloads
- `contact_id=0` from a missing field is a silent failure that corrupts the profile upsert — add a validation gate that rejects payloads with no identifiable contact

**Warning signs:**
- Customer profiles with `contact_id=0` appearing in the database
- Extraction tasks processing empty `conversation_id=0` records
- `channel` field showing `"unknown"` for all generic webhook events
- Redis deduplication keys colliding across different platforms (two platforms both generate `event_id=123`)

**Phase to address:**
Phase 1 (Generic Webhook Schema) — define `GenericWebhookPayload` as the first artifact, before touching any router code. All subsequent work validates against this schema.

---

### Pitfall 3: Service Rename Leaves Stale References That Break Silently at Runtime

**What goes wrong:**
Renaming `fastapi/` directory to `aictx/` and updating `docker-compose.yml` service names creates a rename surface across at least 11 files identified in the codebase:
- `docker-compose.yml`: 5 service definitions (`fastapi`, `fastapi-worker`, `fastapi-assist-worker`, `fastapi-crm-worker`) plus `nginx` `depends_on`
- `nginx/nginx.conf`: `upstream fastapi_app { server fastapi:8000; }` — Docker DNS lookup uses the service name; if compose service is `aictx` but nginx still says `fastapi`, nginx fails to resolve the upstream
- `fastapi/tests/test_infrastructure.py`: asserts `proxy_pass http://fastapi_app` — test passes after rename but tests the wrong string, masking broken nginx config
- `Makefile`: `docker compose exec fastapi pytest tests/` — fails silently or targets a non-existent service
- `fastapi/scripts/smoke-test-stack.sh` and `scripts/smoke-test-stack.sh`: hardcoded service names
- `docs/chatwoot-dashboard-app-setup.md`: `make logs fastapi` reference
- `.planning/` research and roadmap files: references to "fastapi" service

The critical failure mode is nginx: `server fastapi:8000` in nginx.conf resolves via Docker's internal DNS to the compose service name. After rename, `fastapi` no longer resolves. Nginx starts, health check passes (nginx itself is healthy), but all webhook and assist traffic returns 502. This is hard to debug because nginx logs say `connect() failed (111: Connection refused)` pointing to a DNS resolution failure, not a configuration error.

**Why it happens:**
Developers update `docker-compose.yml` and the directory name but treat `nginx.conf` as infrastructure config they don't need to touch. The Docker DNS coupling between compose service names and nginx upstream `server` directives is not obvious.

**How to avoid:**
Create a rename checklist before starting and complete it atomically in a single commit:
1. Rename `fastapi/` directory to `aictx/`
2. Update all 5 service names in `docker-compose.yml` (`fastapi` → `aictx`, `fastapi-worker` → `aictx-worker`, etc.)
3. Update `nginx.conf` upstream: `upstream aictx_app { server aictx:8000; }` and all `proxy_pass` references
4. Update `nginx` `depends_on` in compose to reference `aictx`
5. Update `Makefile` `test` target: `docker compose exec aictx pytest tests/ -x -q`
6. Update `pyproject.toml` `name` field: `ai-context-aictx`
7. Update `test_infrastructure.py` assertions to match new upstream name
8. Update smoke test scripts
9. Update docs references
10. Search for `"fastapi"` string in all non-Python files to catch anything missed

After the rename, `docker compose up -d && curl http://localhost/health` must succeed before committing.

**Warning signs:**
- nginx 502 on `/api/v1/webhooks/` after rename but nginx container is healthy
- `docker compose exec fastapi ...` returns "no such service: fastapi"
- Infrastructure tests still passing despite broken nginx config (because they assert the wrong string)
- Celery workers failing to connect to broker (if compose network aliases were hardcoded)

**Phase to address:**
Phase 0 (Rename) — rename must be the first phase, completed and verified before any other v1.1 work begins. Mixed-state codebases (some references updated, some not) cause cascading failures in subsequent phases.

---

### Pitfall 4: Langflow Callback Endpoint Has No Auth — Celery Workers Accept Any Caller

**What goes wrong:**
The new `POST /api/v1/internal/langflow-callback` endpoint receives flow results from Langflow and dispatches Celery tasks. If this endpoint has no authentication, any process on the `internal` Docker network can POST arbitrary data to it and trigger profile upserts with fabricated extraction results. The v1.0 tech debt note flags "No auth on assist endpoints" — adding the callback endpoint without auth repeats this mistake at a more dangerous point in the pipeline (profile writes, not just reads).

**Why it happens:**
The endpoint is on the `internal` network only, so teams reason "network isolation is sufficient." But `internal` network is shared by all Docker services including Langflow, Redis, and any future services added. The Langflow flow itself has no built-in request signing on its HTTP Request output component.

**How to avoid:**
Add a shared secret header to the Langflow callback. The Langflow HTTP Request component supports custom headers — add `X-Aictx-Internal-Secret: {LANGFLOW_CALLBACK_SECRET}`. The `langflow-callback` endpoint verifies this header with `secrets.compare_digest`. Store the secret in `fastapi.env` (later `aictx.env`) as `LANGFLOW_CALLBACK_SECRET`. This is not cryptographically strong (no HMAC over body) but prevents accidental or naive requests from being processed. Full HMAC verification can be added in a follow-up milestone.

**Warning signs:**
- Callback endpoint accepts requests with no `Authorization` or custom secret header
- Any Docker container on the `internal` network can trigger a profile upsert by curling the callback
- Missing `LANGFLOW_CALLBACK_SECRET` env var with no startup validation

**Phase to address:**
Phase 1 (Langflow Webhook Integration) — implement the callback secret on the same day the callback endpoint is created.

---

### Pitfall 5: Pull-Based Celery Tasks and Push-Based Webhook Tasks Running in Parallel During Transition

**What goes wrong:**
During the migration from pull (`EXTRACTION_MODE=langflow` via `/api/v1/run/`) to push (Langflow webhook trigger + callback), both code paths may be active simultaneously. The existing `langflow_client.py` is called from extraction tasks with `EXTRACTION_MODE=langflow`. If the environment variable is still set, both the old pull path AND the new webhook path trigger for the same conversation: two Langflow flow executions, two profile upserts, and two CRM enrichment calls per conversation. Because `upsert_customer_profile` uses a PostgreSQL upsert, the second write silently overwrites the first with potentially different data depending on execution order.

**Why it happens:**
The migration is incremental: the webhook trigger is added, but `EXTRACTION_MODE` is not immediately cleared from the env file. The old pull path remains in `langflow_client.py` and is still called from the Celery extraction task. No integration test covers the "both paths active" scenario.

**How to avoid:**
- The migration must be atomic: either the flow is webhook-triggered (Langflow callback path) OR it is pull-based (langflow_client.py). Never both simultaneously.
- On the same day the Langflow webhook trigger is deployed, set `LANGFLOW_EXTRACTION_FLOW_ID=` (empty) and `LANGFLOW_ASSIST_FLOW_ID=` (empty) to force direct API fallback until the callback endpoint is verified end-to-end
- Add a startup assertion to aictx: if both `LANGFLOW_WEBHOOK_TRIGGER_URL` and `LANGFLOW_EXTRACTION_FLOW_ID` are set, log a `CRITICAL` warning and refuse to start (or at minimum log with enough severity to be caught)
- Remove `run_extraction_flow` from `langflow_client.py` only after the callback path is confirmed working

**Warning signs:**
- `extract_conversation` Celery task completing twice for the same `conversation_id` within seconds
- `failed_extractions` table showing duplicate entries for the same conversation
- LLM API costs 2x higher than expected per conversation volume
- CRM enrichment running twice for the same `contact_id`

**Phase to address:**
Phase 1 (Langflow Webhook Integration) — gate on env vars explicitly; document the transition state; do not leave both paths active.

---

### Pitfall 6: Generic Webhook Schema Breaks Redis Deduplication Key Collisions Across Platforms

**What goes wrong:**
The existing deduplication in `services/deduplication.py` uses `event_id = str(payload.get("id", ""))` — a Chatwoot-specific field. For a generic webhook, different platforms use different ID field names and ID spaces. Platform A's `event_id=1234` and Platform B's `event_id=1234` are different events but produce the same Redis key, causing Platform B's event to be dropped as a duplicate. Alternatively, if a platform sends no event ID, `event_id=""` is used and all events from that platform deduplicate to the same key.

**Why it happens:**
The deduplication key was designed for Chatwoot's monotonically increasing integer IDs. Generic webhooks from arbitrary platforms need namespaced deduplication keys.

**How to avoid:**
The deduplication key must be `{platform}:{event_id}` where `platform` is a required field in `GenericWebhookPayload`. If `event_id` is not provided by the source platform, aictx must generate one from `sha256(platform + conversation_id + timestamp + content[:64])`. The Redis TTL for generic events should be 10 minutes (vs 5 minutes for Chatwoot) to account for slower retry intervals from external platforms.

- Validate that `event_id` is non-empty in the generic webhook schema — return 422 if missing
- Never use `event_id=""` as a Redis key; always require a non-empty value
- Namespace the key: `dedup:{platform}:{event_id}`

**Warning signs:**
- Events from a second platform being silently dropped (dedup counter incrementing for new events)
- All events from a platform that omits `event_id` being deduplicated after the first event
- Redis key `dedup:` entries with empty `event_id` suffix

**Phase to address:**
Phase 1 (Generic Webhook Schema) — fix deduplication before accepting any external non-Chatwoot webhooks.

---

### Pitfall 7: Standalone Dashboard Has No Auth — Agent Context Cards Are Publicly Accessible

**What goes wrong:**
The v1.0 widget was embedded in Chatwoot's agent workspace. Chatwoot's own auth gate meant only authenticated agents could see the widget. The standalone Next.js dashboard has no equivalent gate: anyone who knows the URL can access agent context cards, conversation summaries, and sentiment data for all customers. The v1.0 tech debt item "No auth on assist endpoints" compounds this — the SSE stream at `/api/v1/assist/stream/{conversation_id}` has no authentication, so the standalone dashboard exposes customer PII to unauthenticated access via both the dashboard UI and the underlying API.

**Why it happens:**
Teams focus on the UI migration (standalone vs. iframe) and defer auth as "we'll add it later." The Chatwoot iframe provided implicit auth as a side effect of deployment context, which disappears when the dashboard is standalone.

**How to avoid:**
Before the standalone dashboard ships to any environment where it can be accessed by a browser, implement HTTP Basic Auth at the Nginx layer as a minimum gate. Add the following to nginx.conf for the dashboard location block:
```
auth_basic "AI Context";
auth_basic_user_file /etc/nginx/.htpasswd;
```
This is not production-grade auth but prevents accidental exposure. Full session-based auth with user management is a subsequent milestone. The SSE endpoints must also be protected — the simplest approach is to require a token query parameter that Nginx validates or passes to aictx for validation.

**Warning signs:**
- Standalone dashboard accessible at `http://localhost/dashboard` without credentials
- `/api/v1/assist/stream/` accessible from any browser without auth headers
- No auth middleware in `main.py` for the assist router

**Phase to address:**
Phase 2 (Standalone Dashboard) — auth gate must be part of the dashboard definition of done. A dashboard that exposes customer data without auth is not shippable.

---

### Pitfall 8: Next.js `basePath` Conflict Between Widget `/widget` and Dashboard `/dashboard`

**What goes wrong:**
The current Next.js app has `basePath: "/widget"` in `next.config.ts`. If the new standalone dashboard is built in the same Next.js app (or a new app without careful basePath configuration), routes conflict. If the new dashboard uses `basePath: "/"`, it takes over all routes and the existing `/widget` basePath app is unreachable. If the dashboard is a new Docker service without a distinct nginx location block, both the widget and dashboard services attempt to serve requests to overlapping paths.

**Why it happens:**
Next.js `output: "standalone"` apps are self-contained but share the nginx proxy. Without explicit, non-overlapping location blocks in nginx.conf, requests route to whichever service nginx checks first. The widget's `depends_on` in the compose file was already flagged as a missing item in v1.0 tech debt — the dashboard service will have the same issue.

**How to avoid:**
The standalone dashboard should be a separate Next.js app with its own Docker service (e.g., `dashboard`) and `basePath: "/dashboard"`. nginx gets a new location block: `location /dashboard { proxy_pass http://dashboard_app; }`. The widget remains unchanged at `location /widget`. The `nginx` service `depends_on` must include both `widget` and `dashboard` with health conditions. Add infrastructure tests asserting both location blocks exist and proxy to different upstreams.

**Warning signs:**
- Navigating to `/dashboard` returns widget UI
- nginx 502 on `/dashboard` because the service has no location block
- Dashboard app serving widget routes or vice versa
- `depends_on` missing for dashboard service in docker-compose.yml

**Phase to address:**
Phase 2 (Standalone Dashboard) — nginx routing and compose service definition must precede any UI development.

---

### Pitfall 9: Langflow Flow ID Hardcoded in aictx Config — No Flow Version Pinning

**What goes wrong:**
When aictx stores a Langflow flow ID in `LANGFLOW_WEBHOOK_FLOW_ID`, it references the flow by ID. If that flow is edited in the Langflow UI (even a small tweak to a component), the flow ID may change (Langflow generates new IDs on certain save operations in some versions) or the flow behavior changes silently. The webhook trigger continues to work but now sends conversation data to a different version of the flow that may produce different output schema, breaking the callback endpoint's Pydantic model validation.

**Why it happens:**
Langflow flows are mutable — the visual editor makes it easy to change a flow without versioning. Teams do not treat Langflow flows as versioned artifacts the same way they treat code.

**How to avoid:**
- Export Langflow flows as JSON and store them in the repository under `langflow/flows/`
- Pin to a specific flow ID in `aictx.env`; document the export date in the flow JSON filename
- Test the callback endpoint schema validation against a known-good Langflow output before changing any flow
- Add an integration test that sends a synthetic payload to the Langflow webhook and asserts the callback schema

**Warning signs:**
- Callback endpoint returning `422 Unprocessable Entity` after a Langflow flow was edited
- Extraction results missing fields that were previously populated
- Pydantic `model_validate` errors in aictx callback handler logs

**Phase to address:**
Phase 1 (Langflow Webhook Integration) — flow versioning must be established before the webhook trigger is in use.

---

### Pitfall 10: Conversation Buffer Uses `conversation_id: int` — Generic Schema May Use String IDs

**What goes wrong:**
The existing `buffer_message` function, Redis keys (`conv:buffer:{conversation_id}`), and all Celery task signatures use `conversation_id: int`. Chatwoot uses integer conversation IDs. Other platforms (e.g., Intercom, Zendesk, custom CRM) use string UUIDs or alphanumeric IDs like `"conv_abc123"`. When a non-Chatwoot platform sends a webhook and the generic handler parses `conversation_id` as `int`, it either raises a `ValueError` (crashing the webhook handler) or coerces to `0` (routing all conversations to the same buffer key).

**Why it happens:**
The integer type assumption is pervasive in the v1.0 codebase — it appears in task signatures, Redis key construction, PostgreSQL schema (`INTEGER` type for conversation_id in the profiles table), and the Celery task argument types. Changing it is a broader schema migration, not just a handler change.

**How to avoid:**
The `GenericWebhookPayload` should define `conversation_id: str` and `contact_id: str`. The Chatwoot adapter converts integers to strings (`str(chatwoot_id)`). All Redis keys use string IDs. The PostgreSQL `conversation_id` and `contact_id` columns must migrate to `TEXT` or `VARCHAR`. Celery task signatures change from `conversation_id: int` to `conversation_id: str`. This is a significant migration — plan it as part of Phase 1 (Generic Webhook Schema), not an afterthought in Phase 2.

- Write a database migration (`alembic revision`) changing `INTEGER` columns to `TEXT` before the generic webhook endpoint goes live
- The Chatwoot adapter pads integer IDs with a platform prefix: `"chatwoot:{id}"` — or keeps them as plain strings `str(id)` if simplicity is preferred
- Test with a non-integer `conversation_id` in unit tests before the generic endpoint ships

**Warning signs:**
- `ValueError: invalid literal for int()` in webhook handler logs when non-integer `conversation_id` is received
- All non-Chatwoot conversations routing to `conv:buffer:0` in Redis
- PostgreSQL `integer out of range` errors for platforms that use large numeric IDs

**Phase to address:**
Phase 1 (Generic Webhook Schema) — type changes must precede any external webhook testing.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Skip the Langflow callback auth (just use IP isolation) | Faster to implement | Any service on `internal` network can inject fabricated extraction results | Never — add shared secret header from day one |
| Keep `conversation_id: int` for now, handle non-integer IDs "later" | No schema migration needed | Platform B with string IDs breaks silently; conversation buffer corrupts | Never past Phase 1 |
| Add `if platform == "chatwoot"` branches inline in the generic handler | Avoid creating an adapter module | Inextricable coupling; every new platform adds another branch; testing is impossible | Never — always use adapter pattern |
| Deploy standalone dashboard without auth | Ship faster | Customer PII publicly accessible; violates self-hosted privacy promise | Never |
| Rename directory but leave docker-compose.yml service names unchanged | Less to update | nginx DNS lookup fails; all traffic 502s | Never |
| Keep both pull-based Langflow client AND webhook trigger active simultaneously | Gradual migration | Double LLM API calls; duplicate profile upserts; double CRM enrichment; double costs | Development only, never in staging or production |
| Hardcode `http://aictx:8000` callback URL in Langflow flow | Quick to test | URL is not configurable; breaks in non-Docker environments; no env var override | Prototype only |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Langflow Webhook Trigger | Expecting `POST /webhook/{flow_id}` to return flow results synchronously | `/webhook` returns "task started"; results must come back via a Langflow HTTP Request component calling aictx callback |
| Langflow Webhook Trigger | Not passing `conversation_id` in the webhook payload to Langflow | Langflow has no way to identify which conversation the result belongs to at callback time; include `conversation_id` and `contact_id` in the webhook trigger body |
| Langflow HTTP Request Output | Using Langflow's default output format for the callback POST | Langflow HTTP Request component sends raw flow output; aictx callback must parse Langflow's response envelope (`outputs[0].outputs[0].results.message.text`) not a clean JSON body |
| Generic Webhook Schema | Using platform-native field names in the generic schema | Generic schema must use neutral names (`contact_id`, not `sender_id`; `conversation_id`, not `case_number`); adapters translate |
| aictx Rename — Nginx | Renaming compose service but not `nginx.conf` upstream server name | Docker DNS resolves by compose service name; `server fastapi:8000` → `server aictx:8000` or 502 on all proxied routes |
| aictx Rename — Celery | Not updating Celery app name string in `celery_app.py` | Celery app name affects task naming in Redis; stale workers consuming from queues with old task names cause silent task routing failures |
| Standalone Dashboard | Reusing the widget's Next.js app and changing basePath | `basePath` change invalidates all existing `/widget` asset URLs; build a separate Next.js app for the dashboard |
| Standalone Dashboard SSE | Dashboard calling SSE without `conversation_id` context | The dashboard must know which conversation to stream — establish how the dashboard receives the active conversation ID (URL param, session storage, or explicit API call) |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Langflow webhook trigger with no timeout on the callback | Callback never received; conversation buffer never cleared; Celery task hangs indefinitely | Set `LANGFLOW_CALLBACK_TIMEOUT_SECONDS=30` in aictx; if callback not received within timeout, fall back to direct Gemini/Anthropic | First conversation where Langflow is slow or the flow errors |
| Generic webhook accepting and buffering payloads from high-volume platforms without rate limiting | Redis buffer fills faster than Celery workers drain it; idle timer fires before Celery processes earlier messages | Rate limit generic webhook endpoint per `platform` + `contact_id` at the nginx or FastAPI layer | At > 100 concurrent generic webhook-sending contacts |
| Dashboard loading all conversations for manager analytics without pagination | Manager analytics page hangs; PostgreSQL query scans full `customer_profiles` table | Always paginate: `LIMIT 50 OFFSET ?`; add index on `updated_at`; never `SELECT *` from profiles table | At > 1,000 customer profiles |
| SSE stream per conversation tab | Each open dashboard tab creates a new Redis pub/sub subscription; too many open tabs exhausts Redis connection pool | Implement client-side SSE multiplexing or enforce a single SSE connection per agent session | At > 20 agents with multiple open tabs |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Generic webhook endpoint with no signature verification | Any process can POST arbitrary data and trigger LLM calls and profile writes | Require HMAC signature for generic webhooks; platforms must register a shared secret; reject unsigned requests with 401 |
| Langflow callback endpoint with no auth | Any service on internal network injects fabricated extraction results, corrupting customer profiles | Verify `X-Aictx-Internal-Secret` header on every callback request using `secrets.compare_digest` |
| Standalone dashboard serving customer context without auth | Customer PII (name, sentiment, conversation summary) accessible without login | Add Nginx Basic Auth as minimum gate before any browser-accessible deployment |
| `LANGFLOW_CALLBACK_SECRET` committed to `.env` files tracked by git | Secret in version history; all systems using that secret must rotate | Use `.env.example` with placeholder values; add `.env` to `.gitignore`; verify `.gitignore` covers `aictx.env` after rename |
| Generic webhook schema accepting `platform` as a caller-supplied string without validation | Caller sets `platform="chatwoot"` and bypasses platform-specific validation; deduplication namespace pollution | Validate `platform` against an allowlist in `GenericWebhookPayload`; unknown platforms rejected with 422 |

---

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Standalone dashboard with no loading state while SSE connects | Agent sees blank context card for 2-5 seconds; assumes feature is broken | Show a skeleton loader immediately; transition to real data when SSE delivers first event |
| Manager analytics with no date filter | All-time aggregations are meaningless for weekly reviews; slow queries scanning all data | Default to "last 7 days"; always show date range in the UI; make it the first filter |
| Dashboard using `/widget` basePath (inherited from old app) | All dashboard routes prefixed with `/widget`; URL is confusing; bookmarks break after rename | New app with `basePath: "/dashboard"`; nginx routes `/dashboard` to the new service |
| Agent context card on dashboard showing stale data with no indicator | Agent makes decisions on outdated context without knowing it's stale | Keep the v1.0 stale indicator logic; port it to the dashboard; display "last updated X seconds ago" |
| No back navigation from conversation detail to conversation list | Agents get stuck in a dead-end view; must use browser back | Implement breadcrumb navigation; always show "Back to conversations" link in conversation views |

---

## "Looks Done But Isn't" Checklist

- [ ] **Langflow webhook trigger:** Langflow flow runs on trigger — verify results actually arrive at the aictx callback endpoint, not just that the flow executes
- [ ] **Langflow callback:** Callback endpoint returns 200 — verify it dispatches the correct Celery task with the correct `conversation_id` and produces a profile upsert
- [ ] **Generic webhook schema:** Endpoint returns 200 for a test payload — verify `contact_id`, `conversation_id`, and `event_id` are correctly extracted and non-zero/non-empty
- [ ] **Service rename:** `docker compose up -d` succeeds — verify `curl http://localhost/health` and `curl http://localhost/api/v1/webhooks/` return expected responses (not 502)
- [ ] **Service rename:** Tests pass — verify `test_infrastructure.py` assertions reflect the new upstream name `aictx_app`, not the old `fastapi_app`
- [ ] **Deduplication after rename:** Redis dedup still works — verify duplicate webhook events are still rejected after the rename (key namespace unchanged)
- [ ] **Standalone dashboard:** Dashboard loads — verify it is not accessible without credentials (nginx auth gate active)
- [ ] **Standalone dashboard SSE:** Context cards render — verify `conversation_id` is correctly passed from dashboard URL/state to the SSE endpoint
- [ ] **Dual-path migration:** Both paths verified off — verify `LANGFLOW_EXTRACTION_FLOW_ID` is unset when the callback path is active (not both simultaneously)
- [ ] **Type migration:** Generic webhook processes string `conversation_id` — verify Redis keys and PostgreSQL writes handle non-integer IDs correctly

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Langflow webhook returns no result (callback never called) | MEDIUM | Set `LANGFLOW_EXTRACTION_FLOW_ID=` (empty) to force direct API fallback; debug callback URL in Langflow HTTP Request component; re-enable after fix |
| nginx 502 after service rename | LOW | Check `nginx.conf` upstream server name vs compose service name; update to match; `docker compose restart nginx` |
| Both pull and push paths active simultaneously | MEDIUM | Set `LANGFLOW_EXTRACTION_FLOW_ID=` (empty) immediately; audit `failed_extractions` for duplicates; run dedup cleanup on `customer_profiles` |
| Generic webhook corrupting profiles with wrong `contact_id` | HIGH | Add validation gate (reject `contact_id` empty/zero) and redeploy; audit `customer_profiles` for `contact_id=0` rows; delete or quarantine them; reprocess original events if logged |
| Standalone dashboard exposes PII without auth | HIGH | Take down dashboard service immediately (`docker compose stop dashboard`); add nginx auth gate; redeploy; audit access logs for unauthorized access |
| Redis dedup collisions across platforms | LOW | Namespace the dedup key with platform prefix; flush affected Redis keys; replay affected events with corrected dedup logic |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Langflow webhook returns no result to caller | Phase 1: Langflow Webhook Integration | Integration test: trigger webhook, assert callback endpoint receives result within 30s |
| Chatwoot assumptions in generic ingest | Phase 1: Generic Webhook Schema | Unit test: send non-Chatwoot payload to generic endpoint; assert `contact_id` and `conversation_id` correctly extracted |
| Service rename leaves stale nginx/compose references | Phase 0: Rename | `curl http://localhost/health` returns 200; `docker compose exec aictx echo ok` succeeds; all infra tests pass |
| Callback endpoint has no auth | Phase 1: Langflow Webhook Integration | Test: POST to callback without secret header; assert 401 returned |
| Dual pull+push paths active simultaneously | Phase 1: Langflow Webhook Integration | Startup assertion: aictx refuses to start if both `LANGFLOW_WEBHOOK_TRIGGER_URL` and `LANGFLOW_EXTRACTION_FLOW_ID` are set |
| Dedup key collisions across platforms | Phase 1: Generic Webhook Schema | Unit test: two platforms send `event_id=123`; assert only first is processed, second is correctly deduped per platform |
| Standalone dashboard no auth | Phase 2: Standalone Dashboard | Health check: dashboard URL without credentials returns 401 (nginx basic auth) |
| basePath conflict widget vs dashboard | Phase 2: Standalone Dashboard | Infrastructure test: nginx.conf has distinct location blocks for `/widget` and `/dashboard` pointing to different upstreams |
| Langflow flow ID not versioned | Phase 1: Langflow Webhook Integration | Flow JSON exported to `langflow/flows/`; `LANGFLOW_WEBHOOK_FLOW_ID` documented in `aictx.env.example` |
| conversation_id type mismatch (int vs str) | Phase 1: Generic Webhook Schema | Unit test: generic webhook with UUID `conversation_id`; assert Redis key and Celery task receive string value |

---

## Sources

- [Langflow Webhook Trigger — Official Docs](https://docs.langflow.org/webhook)
- [Langflow Flow Run Endpoints — Official Docs](https://docs.langflow.org/api-flows-run)
- [Langflow API Reference — Official Docs](https://docs.langflow.org/api-reference-api-examples)
- [Langflow Webhook GitHub Discussion #3544](https://github.com/langflow-ai/langflow/discussions/3544)
- [Langflow Webhook Issue #10287](https://github.com/langflow-ai/langflow/issues/10287)
- [Docker Compose Service Rename Issues — docker/compose #3966](https://github.com/docker/compose/issues/3966)
- [Misleading error when renaming service — Dokploy #3672](https://github.com/Dokploy/dokploy/issues/3672)
- [Webhook Best Practices: Production-Ready Guide — InventiveHQ](https://inventivehq.com/blog/webhook-best-practices-guide)
- [Webhook Payload Best Practices — Hookdeck](https://hookdeck.com/outpost/guides/webhook-payload-best-practices)
- [Async Task Management Pitfalls in FastAPI — Leapcell](https://leapcell.io/blog/understanding-pitfalls-of-async-task-management-in-fastapi-requests)
- Direct codebase analysis: `fastapi/routers/webhooks.py`, `fastapi/services/hmac_verifier.py`, `fastapi/services/langflow_client.py`, `fastapi/services/conversation_buffer.py`, `nginx/nginx.conf`, `docker-compose.yml`, `fastapi/tests/test_infrastructure.py`

---
*Pitfalls research for: AI Context Platform v1.1 — Langflow webhook trigger, generic webhook schema, standalone dashboard, aictx rename*
*Researched: 2026-03-13*
