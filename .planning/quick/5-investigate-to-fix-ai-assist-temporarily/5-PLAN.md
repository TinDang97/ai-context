---
phase: quick-5
plan: 1
type: execute
wave: 1
depends_on: []
files_modified:
  - fastapi/services/langflow_client.py
  - fastapi/services/gemini_extractor.py
  - fastapi/services/sse_hub.py
  - widget/hooks/useAssistStream.ts
  - widget/lib/types.ts
  - fastapi/tests/test_langflow_gemini_async.py
  - fastapi/tests/test_sse_hub.py
autonomous: true
requirements: [QUICK-5]

must_haves:
  truths:
    - "Gemini calls in _run_via_gemini and extract_customer_profile use async client.aio.models.generate_content (not sync)"
    - "SSE hub yields error events with event='assist_error' distinct from 'assist_update'"
    - "Frontend detects assist_error SSE events and transitions to degraded state with error message"
    - "Assist pipeline failure surfaces user-visible error instead of silent cast failure"
  artifacts:
    - path: "fastapi/services/langflow_client.py"
      provides: "Async Gemini call via client.aio.models.generate_content"
      contains: "client.aio.models.generate_content"
    - path: "fastapi/services/gemini_extractor.py"
      provides: "Async Gemini call via client.aio.models.generate_content"
      contains: "client.aio.models.generate_content"
    - path: "fastapi/services/sse_hub.py"
      provides: "Separate error event type for SSE"
      contains: "assist_error"
    - path: "widget/hooks/useAssistStream.ts"
      provides: "Error event handling from SSE"
      contains: "assist_error"
    - path: "widget/lib/types.ts"
      provides: "ASSIST_ERROR action type in AssistAction union"
      contains: "ASSIST_ERROR"
    - path: "fastapi/tests/test_langflow_gemini_async.py"
      provides: "Tests proving async Gemini calls"
    - path: "fastapi/tests/test_sse_hub.py"
      provides: "Test proving error events yield assist_error SSE type"
  key_links:
    - from: "fastapi/tasks/assist.py"
      to: "fastapi/services/sse_hub.py"
      via: "error payload with type=error in AssistNotification"
      pattern: '"type".*"error"'
    - from: "fastapi/services/sse_hub.py"
      to: "widget/hooks/useAssistStream.ts"
      via: "SSE event type assist_error"
      pattern: "assist_error"
    - from: "fastapi/services/langflow_client.py"
      to: "google.genai async API"
      via: "client.aio.models.generate_content"
      pattern: "client\\.aio\\.models\\.generate_content"
---

<objective>
Fix "Assist temporarily unavailable" error caused by three cascading issues: (1) sync-blocking Gemini call in async context, (2) error events sent as regular assist_update SSE type, (3) frontend blind-casting all assist_update data as AssistResponse.

Purpose: The sync `client.models.generate_content()` call blocks the event loop, causing timeouts and retry exhaustion. When the error notification does reach the frontend, it's indistinguishable from a normal response, causing silent failures instead of user-visible error states.

Output: Non-blocking async Gemini calls, distinct SSE error event type, and frontend error handling.
</objective>

<execution_context>
@./.claude/get-shit-done/workflows/execute-plan.md
@./.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md

<interfaces>
<!-- Key types and contracts the executor needs -->

From fastapi/services/langflow_client.py:
```python
async def _run_via_gemini(profile, messages, previous_summary) -> AssistResponse:
    # Line 189: SYNC call — client.models.generate_content() — blocks event loop
    client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))
    response = client.models.generate_content(model=model, contents=prompt, config={...})
```

From fastapi/services/gemini_extractor.py:
```python
async def extract_customer_profile(conversation_text: str) -> ExtractionResult:
    # Line 52: SAME sync blocking pattern
    client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))
    response = client.models.generate_content(model="gemini-2.5-flash", contents=prompt, config={...})
```

From fastapi/services/sse_hub.py (lines 109-122):
```python
msg_type = parsed.get("type")
if msg_type == "close":
    yield ServerSentEvent(data=data_str, event="close")
    return
# ALL other messages — including type="error" — go here as assist_update
event_id = str(int(time.time() * 1000))
yield ServerSentEvent(data=data_str, event="assist_update", id=event_id)
```

From fastapi/tasks/assist.py (line 149):
```python
error_event = json.dumps({"type": "error", "message": "Assist temporarily unavailable"})
```

From widget/hooks/useAssistStream.ts (line 150):
```typescript
const data = JSON.parse(msgEvent.data) as AssistResponse;  // blind cast — no error check
```

From widget/lib/types.ts:
```typescript
export type AssistAction =
  | { type: "ASSIST_UPDATE"; payload: AssistResponse }
  | { type: "SSE_ERROR" }     // EventSource connection error only
  | { type: "SSE_CLOSED" }
  | ...;
// Missing: no action type for server-sent error payloads
```

google-genai v1.66.0 async API pattern:
```python
client = genai.Client(api_key=key)
response = await client.aio.models.generate_content(model=model, contents=prompt, config={...})
```
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Fix sync-blocking Gemini calls to use async API</name>
  <files>fastapi/services/langflow_client.py, fastapi/services/gemini_extractor.py, fastapi/tests/test_langflow_gemini_async.py, fastapi/tests/test_extraction.py</files>
  <behavior>
    - Test: _run_via_gemini awaits client.aio.models.generate_content (not sync client.models)
    - Test: extract_customer_profile awaits client.aio.models.generate_content (not sync client.models)
    - Test: both functions still return correct Pydantic model types (AssistResponse / ExtractionResult)
  </behavior>
  <action>
    1. In `fastapi/services/langflow_client.py` `_run_via_gemini` (line 189):
       - Change `response = client.models.generate_content(...)` to `response = await client.aio.models.generate_content(...)`
       - Keep all other parameters (model, contents, config) identical
       - The `genai.Client` constructor stays the same — `client.aio` is already an async sub-client

    2. In `fastapi/services/gemini_extractor.py` `extract_customer_profile` (line 52):
       - Same fix: `response = client.models.generate_content(...)` to `response = await client.aio.models.generate_content(...)`

    3. NOTE: `fastapi/services/voice_adapter.py` also uses sync `client.models.generate_content()` AND `client.files.upload()`. Do NOT fix it in this task — the Files API upload may not have an async equivalent, and voice_adapter is not on the assist pipeline critical path.

    4. Create `fastapi/tests/test_langflow_gemini_async.py`:
       - Test `_run_via_gemini` calls `client.aio.models.generate_content` (mock the genai.Client, assert `.aio.models.generate_content` was awaited)
       - Test `extract_customer_profile` calls `client.aio.models.generate_content` (mock the genai.Client, assert `.aio.models.generate_content` was awaited)
       - Both tests mock at `google.genai.Client` level, returning a mock with `.aio.models.generate_content` as AsyncMock that returns a mock response with `.text` containing valid JSON

    5. Update existing tests in `fastapi/tests/test_extraction.py` if any mock `client.models.generate_content` — they must now mock `client.aio.models.generate_content` instead.
  </action>
  <verify>
    <automated>cd /Users/tindang/workspaces/tts/ai-context/fastapi && python -m pytest tests/test_langflow_gemini_async.py tests/test_extraction.py -x -v 2>&1 | tail -30</automated>
  </verify>
  <done>Both _run_via_gemini and extract_customer_profile use await client.aio.models.generate_content; all existing extraction tests pass; new async-verification tests pass.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: SSE hub error event routing + frontend error handling</name>
  <files>fastapi/services/sse_hub.py, fastapi/tests/test_sse_hub.py, widget/hooks/useAssistStream.ts, widget/lib/types.ts</files>
  <behavior>
    - Test: SSE hub yields event="assist_error" (not "assist_update") when payload has type="error"
    - Test: Frontend dispatches ASSIST_ERROR action when receiving assist_error SSE event
    - Test: ASSIST_ERROR reducer transitions to status="degraded" with error message
  </behavior>
  <action>
    1. In `fastapi/services/sse_hub.py`, between the `close` check (line 111) and the default `assist_update` yield (line 122), add an error event branch:
       ```python
       if msg_type == "error":
           logger.warning(
               "assist_event_generator: received error event for conversation %s: %s",
               conversation_id,
               parsed.get("message", "unknown error"),
           )
           yield ServerSentEvent(data=data_str, event="assist_error", id=str(int(time.time() * 1000)))
           return  # Terminal — same as close behavior
       ```
       The error event uses event type "assist_error" so the frontend can distinguish it from normal data. It returns (terminates the generator) because an error is terminal for the current assist cycle.

    2. Add test in `fastapi/tests/test_sse_hub.py`:
       - `test_sse_yields_error_event`: Insert an AssistNotification with `{"type": "error", "message": "Assist temporarily unavailable"}` payload, put the row_id on the queue, assert the yielded event has `event="assist_error"` (not `assist_update`), and the generator terminates (returns cleanly like close).

    3. In `widget/lib/types.ts`, add `ASSIST_ERROR` to the `AssistAction` union:
       ```typescript
       | { type: "ASSIST_ERROR"; payload: string }  // server error message
       ```

    4. In `widget/hooks/useAssistStream.ts`:
       a. Add `ASSIST_ERROR` case to the reducer (before `SSE_ERROR`):
          ```typescript
          case "ASSIST_ERROR":
            return {
              ...state,
              status: "degraded",
              lastUpdated: Date.now(),
            };
          ```
       b. Add an `assist_error` event listener on the EventSource (after the `assist_update` listener at ~line 147):
          ```typescript
          es.addEventListener("assist_error", (event: Event) => {
            if (cancelled) return;
            const msgEvent = event as MessageEvent;
            const data = JSON.parse(msgEvent.data);
            dispatch({ type: "ASSIST_ERROR", payload: data.message || "Assist temporarily unavailable" });
            es?.close();
          });
          ```
       c. Add a type guard before the blind cast on line 150 — if the parsed data has `type === "error"`, do NOT dispatch ASSIST_UPDATE. This protects against edge cases where the backend sends error on assist_update channel:
          ```typescript
          es.addEventListener("assist_update", (event: Event) => {
            if (cancelled) return;
            const msgEvent = event as MessageEvent;
            const parsed = JSON.parse(msgEvent.data);
            if (parsed.type === "error") {
              dispatch({ type: "ASSIST_ERROR", payload: parsed.message || "Assist temporarily unavailable" });
              es?.close();
              return;
            }
            const data = parsed as AssistResponse;
            dispatch({ type: "ASSIST_UPDATE", payload: data });
          });
          ```
  </action>
  <verify>
    <automated>cd /Users/tindang/workspaces/tts/ai-context/fastapi && python -m pytest tests/test_sse_hub.py -x -v 2>&1 | tail -20</automated>
  </verify>
  <done>SSE hub routes error payloads to assist_error event type; frontend listens for assist_error and dispatches ASSIST_ERROR; reducer transitions to degraded status; blind AssistResponse cast is guarded against error payloads.</done>
</task>

</tasks>

<verification>
1. Backend async: `cd fastapi && python -m pytest tests/test_langflow_gemini_async.py tests/test_extraction.py tests/test_sse_hub.py -x -v`
2. Widget TypeScript: `cd widget && npx tsc --noEmit` (type check passes with new ASSIST_ERROR action)
3. Full backend test suite: `cd fastapi && python -m pytest --tb=short -q`
</verification>

<success_criteria>
- `client.models.generate_content` replaced with `await client.aio.models.generate_content` in langflow_client.py and gemini_extractor.py
- SSE hub emits `assist_error` event type for error payloads (not `assist_update`)
- Frontend hooks listen for `assist_error` SSE event and transition to degraded state
- Frontend `assist_update` listener guards against error payloads (no blind cast)
- All existing tests pass after mock updates
- New tests cover async Gemini pattern and SSE error routing
</success_criteria>

<output>
After completion, create `.planning/quick/5-investigate-to-fix-ai-assist-temporarily/5-SUMMARY.md`
</output>
