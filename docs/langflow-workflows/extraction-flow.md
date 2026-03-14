# Flow 1: Customer Profile Extraction

**Architecture:** Pull model — synchronous request/response via `/api/v1/run/{flow_id}`
**Env var:** `LANGFLOW_EXTRACTION_FLOW_ID`
**LLM:** Gemini 2.5 Flash

## Purpose

Extract a structured customer profile (`ExtractionResult`) from a raw conversation transcript.
Called by `fastapi/services/langflow_client.py:run_extraction_flow()` on every conversation ingestion.

---

## Input

POST body sent by aictx to `/api/v1/run/{flow_id}`:

```json
{
  "input_value": "<full conversation transcript as a single plain-text string>"
}
```

The `input_value` field is a raw string — not JSON. Example:

```
Agent: Hi, how can I help you today?
Customer: I have a billing issue. I was charged twice for January.
Agent: I'm sorry to hear that. Can I get your name?
Customer: Sarah Johnson.
```

---

## Flow Nodes (Langflow UI)

Build these nodes in order and connect them as shown:

```
[Chat Input] --> [Prompt] --> [Google Generative AI] --> [Chat Output]
```

### Node 1: Chat Input

| Setting | Value |
|---------|-------|
| Input field | `input_value` (default) |
| Sender name | (leave default) |

Connects to: Prompt node (template variable `conversation_text`)

---

### Node 2: Prompt

| Setting | Value |
|---------|-------|
| Template | (see full prompt below) |
| Template variable | `conversation_text` — wired from Chat Input output |

**Full prompt text (exact copy from `gemini_extractor.py:_EXTRACTION_PROMPT`):**

```
You are a customer support analyst. Extract a structured customer profile from the conversation below.

Return a JSON object with these fields:
- name: Customer's full name (empty string if unknown)
- intent: What the customer wants to achieve (1 sentence)
- issue_category: Category of the issue (e.g. "billing", "technical", "shipping")
- sentiment: One of "positive", "neutral", "negative", "frustrated"
- key_facts: Extract 3-5 key facts as standalone sentences about the customer or their situation.

Conversation:
{conversation_text}
```

---

### Node 3: Google Generative AI (LLM)

| Setting | Value |
|---------|-------|
| Model name | `gemini-2.5-flash` |
| API key | `GOOGLE_API_KEY` env var |
| Response MIME type | `application/json` |
| Response schema | (see JSON schema below) |
| Temperature | 0 (deterministic extraction) |

**ExtractionResult JSON Schema** (paste into Response Schema field):

```json
{
  "title": "ExtractionResult",
  "type": "object",
  "properties": {
    "name": {
      "title": "Name",
      "type": "string"
    },
    "intent": {
      "title": "Intent",
      "type": "string"
    },
    "issue_category": {
      "title": "Issue Category",
      "type": "string"
    },
    "sentiment": {
      "title": "Sentiment",
      "type": "string",
      "enum": ["positive", "neutral", "negative", "frustrated"]
    },
    "key_facts": {
      "title": "Key Facts",
      "type": "array",
      "items": {
        "type": "string"
      }
    }
  },
  "required": ["name", "intent", "issue_category", "sentiment", "key_facts"]
}
```

Connects to: Chat Output node

---

### Node 4: Chat Output

| Setting | Value |
|---------|-------|
| (defaults) | No changes needed |

This is the terminal node. Langflow returns its output in the standard response envelope.

---

## Output

### Langflow Response Envelope

Langflow wraps the LLM output in a standard response structure. aictx extracts the result via:

```python
output_text = data["outputs"][0]["outputs"][0]["results"]["message"]["text"]
```

`output_text` is a JSON string matching `ExtractionResult`.

### ExtractionResult Schema

```python
class ExtractionResult(BaseModel):
    name: str                    # Customer full name, "" if unknown
    intent: str                  # What customer wants (1 sentence)
    issue_category: str          # e.g. "billing", "technical", "shipping"
    sentiment: Literal["positive", "neutral", "negative", "frustrated"]
    key_facts: list[str]         # 3-5 standalone fact sentences
```

### Example Output

```json
{
  "name": "Sarah Johnson",
  "intent": "Resolve a duplicate billing charge for January",
  "issue_category": "billing",
  "sentiment": "frustrated",
  "key_facts": [
    "Customer was charged twice for January.",
    "Customer's name is Sarah Johnson.",
    "Issue is related to billing duplication.",
    "Customer expects a refund or correction."
  ]
}
```

---

## Setup Instructions

1. Open the Langflow UI (default: `http://localhost:7860` or your deployment URL).
2. Click **New Flow** and select **Blank Flow**.
3. Add and connect the 4 nodes above.
4. Click **Publish** (top right).
5. Copy the **Flow ID** from the URL: `http://langflow:7860/flow/{FLOW_UUID}`.
6. Set the environment variable in your aictx deployment:

```env
LANGFLOW_EXTRACTION_FLOW_ID=<FLOW_UUID>
```

7. Ensure these env vars are also set:

```env
LANGFLOW_API_URL=http://langflow:7860   # adjust for your network
LANGFLOW_API_KEY=<your-langflow-api-key>  # optional, leave empty if auth disabled
GOOGLE_API_KEY=<your-google-api-key>    # required by Gemini node inside Langflow
```

8. Restart aictx. `run_extraction_flow()` will now route to Langflow instead of direct Gemini.

---

## Fallback Behavior

When `LANGFLOW_EXTRACTION_FLOW_ID` is **not set**, aictx calls Gemini directly via `gemini_extractor.py:extract_customer_profile()`. The output schema is identical — no downstream code changes required.

---

## WARNING: Double-Processing Risk

Do **not** run Flow 1 (extraction pull) and Flow 3 (webhook trigger) simultaneously on the same conversation. Both flows extract customer data from the same transcript, which will cause duplicate profile writes and potentially inconsistent key_facts accumulation.

Choose one extraction path per conversation:
- Flow 1 for synchronous per-turn extraction
- Flow 3 for async batch/enrichment workflows
