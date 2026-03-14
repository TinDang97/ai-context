---
phase: quick
plan: 3
type: execute
wave: 1
depends_on: []
files_modified:
  - docs/langflow-workflows/extraction-flow.md
  - docs/langflow-workflows/assist-flow.md
  - docs/langflow-workflows/webhook-trigger-flow.md
autonomous: true
requirements: []

must_haves:
  truths:
    - "Each Langflow flow has a documented specification with node-by-node structure"
    - "Input/output contracts match the existing Python schemas exactly"
    - "A builder can recreate each flow in the Langflow UI using only the documentation"
  artifacts:
    - path: "docs/langflow-workflows/extraction-flow.md"
      provides: "Extraction flow specification (Flow 1)"
    - path: "docs/langflow-workflows/assist-flow.md"
      provides: "Assist flow specification (Flow 2)"
    - path: "docs/langflow-workflows/webhook-trigger-flow.md"
      provides: "Webhook trigger flow specification (Flow 3)"
  key_links: []
---

<objective>
Define and document the 3 Langflow workflow specifications for the ai-context platform's customer support insight features: extraction, assist, and webhook trigger.

Purpose: Currently the codebase has Python integration code (langflow_client.py, langflow_trigger.py) that calls Langflow flows by UUID, but no flow definitions exist in the repo. The flows must be manually built in the Langflow UI. This task produces the definitive specification documents — node types, connections, prompts, input/output schemas — so anyone can build the flows in Langflow and configure the env vars.

Output: 3 Langflow workflow specification documents in docs/langflow-workflows/
</objective>

<execution_context>
@./.claude/get-shit-done/workflows/execute-plan.md
@./.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/quick/2-what-are-current-langflow-workflow-built/2-SUMMARY.md

Key source files containing the contracts these flows must satisfy:

- fastapi/services/gemini_extractor.py — ExtractionResult schema + extraction prompt
- fastapi/services/assist_schemas.py — AssistResponse, SentimentResult, SuggestedResponse, NextBestAction schemas
- fastapi/services/assist_service.py — _SYSTEM_PROMPT for assist pipeline
- fastapi/services/langflow_client.py — run_extraction_flow(), run_assist_flow() showing expected Langflow response format
- fastapi/services/langflow_trigger.py — post_to_langflow() showing webhook trigger payload format

<interfaces>
From fastapi/services/gemini_extractor.py:
```python
class ExtractionResult(BaseModel):
    name: str
    intent: str
    issue_category: str
    sentiment: Literal["positive", "neutral", "negative", "frustrated"]
    key_facts: list[str]
```

From fastapi/services/assist_schemas.py:
```python
class SentimentResult(BaseModel):
    label: Literal["positive", "neutral", "negative", "frustrated"]
    intensity: float  # 0.0-1.0
    trend: Literal["escalating", "stable", "improving"]

class SuggestedResponse(BaseModel):
    text: str
    tone: Literal["empathetic", "professional", "casual"]
    confidence: float  # 0.0-1.0

class NextBestAction(BaseModel):
    action: str
    reason: str
    priority: Literal["high", "medium", "low"]

class AssistResponse(BaseModel):
    sentiment: SentimentResult
    suggested_responses: list[SuggestedResponse]  # exactly 3
    next_best_actions: list[NextBestAction]  # 1-3
    conversation_summary: list[str]  # 3-5 bullet points
```

Langflow response parsing pattern (both flows):
```python
output_text = data["outputs"][0]["outputs"][0]["results"]["message"]["text"]
# output_text must be valid JSON matching the respective schema
```

Webhook trigger payload format:
```python
payload = {correlation_id, conversation_id, contact_id, callback_url, context}
# POST to /api/v1/webhook/{flow_id}
```
</interfaces>
</context>

<tasks>

<task type="auto">
  <name>Task 1: Define Extraction Flow (Flow 1) and Assist Flow (Flow 2) specifications</name>
  <files>docs/langflow-workflows/extraction-flow.md, docs/langflow-workflows/assist-flow.md</files>
  <action>
Create docs/langflow-workflows/ directory and write two Langflow flow specification documents.

**extraction-flow.md** — Define Flow 1 (Customer Profile Extraction):
- Purpose: Extract structured customer profile from conversation transcript
- Architecture: Pull model (synchronous request/response via /api/v1/run/{flow_id})
- Env var: LANGFLOW_EXTRACTION_FLOW_ID
- Input: Single text string (conversation_text) sent as input_value in POST body
- Output: JSON matching ExtractionResult schema (name, intent, issue_category, sentiment, key_facts)
- Recommended Langflow nodes:
  1. Chat Input node — receives the conversation transcript
  2. Prompt node — uses the extraction prompt from gemini_extractor.py (extract name, intent, issue_category, sentiment, key_facts)
  3. LLM node — Gemini 2.5 Flash (model: gemini-2.5-flash, response_mime_type: application/json, response schema: ExtractionResult JSON schema)
  4. Chat Output node — returns the structured JSON
- Include the full extraction prompt text (from _EXTRACTION_PROMPT in gemini_extractor.py)
- Include the full ExtractionResult JSON schema
- Include a "Response Format" section showing the exact Langflow response structure that aictx parses: `data["outputs"][0]["outputs"][0]["results"]["message"]["text"]`
- Include setup instructions: how to get the flow UUID after building, and which env var to set

**assist-flow.md** — Define Flow 2 (Agent Assist Pipeline):
- Purpose: Provide real-time sentiment analysis, suggested responses, next-best actions, and conversation summary
- Architecture: Pull model (synchronous via /api/v1/run/{flow_id})
- Env var: LANGFLOW_ASSIST_FLOW_ID
- Input: JSON string (via input_value) containing {profile, messages, previous_summary} — document the exact shape from langflow_client.py _run_via_langflow()
- Output: JSON matching AssistResponse schema
- Recommended Langflow nodes:
  1. Chat Input node — receives the JSON payload
  2. Python Function node — parse the JSON input into profile, messages, previous_summary variables
  3. Prompt node — uses _SYSTEM_PROMPT from assist_service.py, templates in the profile context and conversation window
  4. LLM node — Anthropic Claude Sonnet 4 (model: claude-sonnet-4-5, max_tokens: 8192, JSON output)
  5. Chat Output node — returns the structured AssistResponse JSON
- Include the full system prompt text
- Include the full AssistResponse JSON schema (with nested SentimentResult, SuggestedResponse, NextBestAction)
- Include input payload shape documentation
- Include the response parsing path
- Include tier-based guidelines from the system prompt
  </action>
  <verify>
    <automated>test -f docs/langflow-workflows/extraction-flow.md && test -f docs/langflow-workflows/assist-flow.md && grep -q "ExtractionResult" docs/langflow-workflows/extraction-flow.md && grep -q "AssistResponse" docs/langflow-workflows/assist-flow.md && echo "PASS"</automated>
  </verify>
  <done>Both specification documents exist, contain the correct schema references, node definitions, prompts, and setup instructions. A Langflow user can build each flow from the spec alone.</done>
</task>

<task type="auto">
  <name>Task 2: Define Webhook Trigger Flow (Flow 3) specification</name>
  <files>docs/langflow-workflows/webhook-trigger-flow.md</files>
  <action>
Write the webhook trigger flow specification document.

**webhook-trigger-flow.md** — Define Flow 3 (Async Webhook Trigger):
- Purpose: Receive fire-and-forget webhook from aictx, process conversation context, and POST results back via callback URL
- Architecture: Push model (async — aictx triggers, Langflow processes, Langflow calls back)
- Env var: LANGFLOW_WEBHOOK_FLOW_ID
- Trigger: POST to /api/v1/webhook/{flow_id} from langflow_trigger.py
- Input payload: {correlation_id, conversation_id, contact_id, callback_url, context}
- Callback: POST to callback_url (aictx's /api/v1/langflow/callback) with Bearer token auth (LANGFLOW_CALLBACK_TOKEN)
- Recommended Langflow nodes:
  1. Webhook Input node — receives the trigger payload
  2. Python Function node — extract correlation_id, conversation_id, contact_id, callback_url, context from payload
  3. Prompt node — build analysis prompt from context data (this is where the user defines what insight they want — e.g., deeper customer journey analysis, cross-conversation pattern detection, or custom analytics)
  4. LLM node — configurable model (Gemini or Claude depending on use case)
  5. Python Function node — format the LLM output + correlation_id into callback payload
  6. API Request node — POST result to callback_url with Authorization: Bearer {token} header
- Include a section on the callback contract: what aictx expects at /api/v1/langflow/callback
- Include the correlation_id flow: aictx stores correlation metadata in Redis BEFORE triggering, callback result stored at langflow:result:{correlation_id} with 1h TTL
- Document the WARNING: Do not run Flow 1 (extraction pull) and Flow 3 simultaneously — double-processing risk
- Include a "Use Cases" section describing what custom analysis this flow enables beyond the standard extraction/assist (e.g., customer journey mapping, escalation prediction, conversation quality scoring)
- Include a note that downstream dispatch for callback results is currently deferred — raw results are stored in Redis but not yet routed to handlers
  </action>
  <verify>
    <automated>test -f docs/langflow-workflows/webhook-trigger-flow.md && grep -q "correlation_id" docs/langflow-workflows/webhook-trigger-flow.md && grep -q "callback" docs/langflow-workflows/webhook-trigger-flow.md && echo "PASS"</automated>
  </verify>
  <done>Webhook trigger flow specification exists with complete node definitions, callback contract, correlation flow, double-processing warning, and use case examples. A Langflow user can build the flow and understand the async callback architecture.</done>
</task>

</tasks>

<verification>
All 3 specification documents exist in docs/langflow-workflows/ and each contains:
- Node-by-node flow definition
- Exact input/output schemas matching the Python code
- Environment variable configuration
- Setup instructions for obtaining and configuring flow UUIDs
</verification>

<success_criteria>
- 3 Langflow workflow specification documents created
- Each document is self-contained — a builder can create the flow in Langflow UI without referencing Python source code
- Input/output contracts are exact copies of the Python schemas (ExtractionResult, AssistResponse)
- Prompts are exact copies from the Python source (not paraphrased)
- Webhook trigger flow documents the async callback pattern and correlation_id lifecycle
</success_criteria>

<output>
After completion, create `.planning/quick/3-define-langflow-workflow-for-context-ai-/3-SUMMARY.md`
</output>
