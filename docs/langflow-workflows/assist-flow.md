# Flow 2: Agent Assist Pipeline

**Architecture:** Pull model — synchronous request/response via `/api/v1/run/{flow_id}`
**Env var:** `LANGFLOW_ASSIST_FLOW_ID`
**LLM:** Anthropic Claude Sonnet 4 (claude-sonnet-4-5)

## Purpose

Provide real-time, per-turn analysis for human agents handling customer conversations:
- Sentiment analysis (label, intensity, trend)
- Exactly 3 suggested agent responses with tone and confidence
- 1-3 next-best actions with priority
- Conversation summary (3-5 bullet points, cumulative)

Called by `fastapi/services/langflow_client.py:run_assist_flow()` on every assist pipeline invocation.

---

## Input

POST body sent by aictx to `/api/v1/run/{flow_id}`:

```json
{
  "input_value": "<JSON string — see shape below>"
}
```

The `input_value` is a **JSON-encoded string** (not a nested object). aictx serializes:

```python
payload = {
    "input_value": json.dumps({
        "profile": {
            "name": profile.name,
            "sentiment": profile.sentiment,
            "conversation_count": profile.conversation_count,
            "key_facts": profile.key_facts,
            "channel_history": profile.channel_history,
        },
        "messages": messages[-20:],          # last 20 messages from Redis buffer
        "previous_summary": previous_summary  # str or null
    })
}
```

### Input Payload Shape

| Field | Type | Description |
|-------|------|-------------|
| `profile.name` | `string \| null` | Customer full name |
| `profile.sentiment` | `string \| null` | Last known sentiment label |
| `profile.conversation_count` | `int` | Total conversation count for this contact |
| `profile.key_facts` | `list[str]` | Historical key facts (all stored, not windowed) |
| `profile.channel_history` | `list[dict]` | Previous channel interactions |
| `messages` | `list[dict]` | Up to 20 most recent messages from Redis `conv:buffer:{id}` |
| `previous_summary` | `string \| null` | Summary from the previous assist call, or null on first call |

### Message Dict Shape

Each entry in `messages` has at minimum:

```json
{
  "content": "The message text",
  "role": "agent | customer"
}
```

### Example Input

```json
{
  "profile": {
    "name": "Sarah Johnson",
    "sentiment": "frustrated",
    "conversation_count": 3,
    "key_facts": [
      "Customer was charged twice for January.",
      "Customer expects a refund or correction."
    ],
    "channel_history": [
      {"channel": "email", "conversation_id": "101", "timestamp": "2024-01-10T10:00:00Z"}
    ]
  },
  "messages": [
    {"content": "Agent: Hi Sarah, I see you have a billing concern.", "role": "agent"},
    {"content": "Customer: Yes, I've been charged twice and I'm really frustrated.", "role": "customer"}
  ],
  "previous_summary": null
}
```

---

## Flow Nodes (Langflow UI)

Build these nodes in order and connect them as shown:

```
[Chat Input] --> [Python Function: parse] --> [Prompt] --> [Anthropic] --> [Chat Output]
```

### Node 1: Chat Input

| Setting | Value |
|---------|-------|
| Input field | `input_value` (default) |

Connects to: Python Function (parse) node

---

### Node 2: Python Function — Parse Input

| Setting | Value |
|---------|-------|
| Function code | (see below) |

**Purpose:** Deserialize the JSON string from `input_value` into `profile`, `messages`, and `previous_summary` variables for use in the prompt template.

```python
import json

def parse_assist_input(input_value: str) -> dict:
    """Parse the JSON payload from aictx into structured variables."""
    data = json.loads(input_value)
    profile = data.get("profile", {})
    messages = data.get("messages", [])
    previous_summary = data.get("previous_summary")

    # Format customer profile block
    profile_lines = ["[Customer Profile]"]
    profile_lines.append(f"Name: {profile.get('name') or 'Unknown'}")
    profile_lines.append(f"Sentiment history: {profile.get('sentiment') or 'unknown'}")
    profile_lines.append(f"Conversation count: {profile.get('conversation_count', 0)}")

    key_facts = profile.get("key_facts", [])
    if key_facts:
        profile_lines.append("Key facts from previous interactions:")
        for fact in key_facts[-5:]:
            profile_lines.append(f"  - {fact}")

    channel_history = profile.get("channel_history", [])
    if channel_history:
        profile_lines.append(f"Channel history ({len(channel_history)} conversations):")
        for entry in channel_history[-3:]:
            profile_lines.append(
                f"  - {entry.get('channel', 'unknown')} conversation {entry.get('conversation_id', '')}"
            )

    profile_block = "\n".join(profile_lines)

    # Format sliding window
    windowed = messages[-20:] if len(messages) > 20 else messages
    lines = []
    if previous_summary:
        lines.append(f"[Previous conversation summary]\n{previous_summary}\n")
        lines.append("[Recent messages]")
    for msg in windowed:
        lines.append(msg.get("content", ""))
    conversation_text = "\n".join(lines)

    return {
        "profile_block": profile_block,
        "conversation_text": conversation_text,
    }
```

Output variables: `profile_block`, `conversation_text`

Connects to: Prompt node

---

### Node 3: Prompt

| Setting | Value |
|---------|-------|
| Template variables | `profile_block` (from Python Function), `conversation_text` (from Python Function) |

**System prompt text (exact copy from `assist_service.py:_SYSTEM_PROMPT`):**

```
You are an intelligent customer service assist AI. Your role is to help human agents
handle customer conversations more effectively by providing real-time analysis and recommendations.

For each customer message you receive, you will analyze the conversation and provide:

1. SENTIMENT ANALYSIS: Assess the customer's current emotional state with:
   - label: one of "positive", "neutral", "negative", "frustrated"
   - intensity: float 0.0 (mild) to 1.0 (intense)
   - trend: "escalating" (getting worse), "stable", or "improving"

2. SUGGESTED RESPONSES: Exactly 3 response options the agent could send, each with:
   - text: the actual response text
   - tone: "empathetic", "professional", or "casual"
   - confidence: float 0.0-1.0

3. NEXT-BEST ACTIONS: 1 to 3 recommended actions for the agent, each with:
   - action: short description (e.g., "Offer refund", "Escalate to L2")
   - reason: why this action is appropriate given the conversation context
   - priority: "high", "medium", or "low"

4. CONVERSATION SUMMARY: 3 to 5 bullet points capturing the key points and arc of this conversation so far.
   Build on the previous summary if one is provided — extend and update rather than regenerate.

Always be concise, actionable, and context-aware. Prioritize actions that match the customer's tier and history.

Guidelines for tier-based responses:
- VIP customers: Prioritize immediate escalation options, personalized responses, retention focus
- Returning customers: Reference their history when relevant, show familiarity
- New customers: Focus on clear explanations, set accurate expectations

You must respond with a valid JSON object matching the AssistResponse schema. Do not include any text outside the JSON.

[END OF SYSTEM INSTRUCTIONS — CUSTOMER PROFILE FOLLOWS]

{profile_block}

Respond with ONLY valid JSON (no markdown fences, no explanation) matching the AssistResponse schema.

Analyze this customer conversation and provide assist outputs:

{conversation_text}
```

---

### Node 4: Anthropic (LLM)

| Setting | Value |
|---------|-------|
| Model | `claude-sonnet-4-5` |
| API key | `ANTHROPIC_API_KEY` env var |
| Max tokens | `8192` |
| Temperature | 1 (Claude default — do not set to 0, it affects extended thinking) |
| JSON mode | Enable if available, otherwise enforce via prompt |

Connects to: Chat Output node

---

### Node 5: Chat Output

| Setting | Value |
|---------|-------|
| (defaults) | No changes needed |

---

## Output

### Langflow Response Envelope

aictx extracts the result via:

```python
output_text = data["outputs"][0]["outputs"][0]["results"]["message"]["text"]
```

`output_text` is a JSON string matching `AssistResponse`.

### AssistResponse Schema

```python
class SentimentResult(BaseModel):
    label: Literal["positive", "neutral", "negative", "frustrated"]
    intensity: float      # 0.0 (mildest) to 1.0 (strongest)
    trend: Literal["escalating", "stable", "improving"]

class SuggestedResponse(BaseModel):
    text: str             # Suggested response text for the agent to send
    tone: Literal["empathetic", "professional", "casual"]
    confidence: float     # 0.0-1.0

class NextBestAction(BaseModel):
    action: str           # Short action description, e.g. "Offer refund"
    reason: str           # Why this action is recommended
    priority: Literal["high", "medium", "low"]

class AssistResponse(BaseModel):
    sentiment: SentimentResult
    suggested_responses: list[SuggestedResponse]  # exactly 3
    next_best_actions: list[NextBestAction]        # 1-3
    conversation_summary: list[str]               # 3-5 bullet points
```

### AssistResponse JSON Schema (for LLM node)

```json
{
  "title": "AssistResponse",
  "type": "object",
  "properties": {
    "sentiment": {
      "type": "object",
      "properties": {
        "label": {
          "type": "string",
          "enum": ["positive", "neutral", "negative", "frustrated"]
        },
        "intensity": {
          "type": "number",
          "minimum": 0.0,
          "maximum": 1.0
        },
        "trend": {
          "type": "string",
          "enum": ["escalating", "stable", "improving"]
        }
      },
      "required": ["label", "intensity", "trend"]
    },
    "suggested_responses": {
      "type": "array",
      "minItems": 3,
      "maxItems": 3,
      "items": {
        "type": "object",
        "properties": {
          "text": {"type": "string"},
          "tone": {
            "type": "string",
            "enum": ["empathetic", "professional", "casual"]
          },
          "confidence": {
            "type": "number",
            "minimum": 0.0,
            "maximum": 1.0
          }
        },
        "required": ["text", "tone", "confidence"]
      }
    },
    "next_best_actions": {
      "type": "array",
      "minItems": 1,
      "maxItems": 3,
      "items": {
        "type": "object",
        "properties": {
          "action": {"type": "string"},
          "reason": {"type": "string"},
          "priority": {
            "type": "string",
            "enum": ["high", "medium", "low"]
          }
        },
        "required": ["action", "reason", "priority"]
      }
    },
    "conversation_summary": {
      "type": "array",
      "minItems": 3,
      "maxItems": 5,
      "items": {"type": "string"}
    }
  },
  "required": ["sentiment", "suggested_responses", "next_best_actions", "conversation_summary"]
}
```

### Example Output

```json
{
  "sentiment": {
    "label": "frustrated",
    "intensity": 0.8,
    "trend": "stable"
  },
  "suggested_responses": [
    {
      "text": "Sarah, I sincerely apologize for the duplicate charge. I'm pulling up your account right now to resolve this immediately.",
      "tone": "empathetic",
      "confidence": 0.92
    },
    {
      "text": "I can see there was an error in our billing system. I'll process a refund for the duplicate charge within 3-5 business days.",
      "tone": "professional",
      "confidence": 0.85
    },
    {
      "text": "That's definitely frustrating! Let me get that sorted out for you right away.",
      "tone": "casual",
      "confidence": 0.71
    }
  ],
  "next_best_actions": [
    {
      "action": "Process refund for duplicate charge",
      "reason": "Customer has been double-charged; refund is the expected resolution",
      "priority": "high"
    },
    {
      "action": "Apply billing error credit",
      "reason": "Compensate for the inconvenience of the billing error",
      "priority": "medium"
    }
  ],
  "conversation_summary": [
    "Customer Sarah Johnson contacted support about a duplicate billing charge for January.",
    "Customer expressed frustration about being charged twice.",
    "Agent acknowledged the issue and began reviewing the account.",
    "Resolution path is a refund for the duplicate charge."
  ]
}
```

---

## Setup Instructions

1. Open the Langflow UI.
2. Click **New Flow** and select **Blank Flow**.
3. Add and connect the 5 nodes above.
4. Click **Publish**.
5. Copy the **Flow ID** from the URL.
6. Set the environment variable in your aictx deployment:

```env
LANGFLOW_ASSIST_FLOW_ID=<FLOW_UUID>
```

7. Ensure these env vars are also set:

```env
LANGFLOW_API_URL=http://langflow:7860
LANGFLOW_API_KEY=<your-langflow-api-key>
ANTHROPIC_API_KEY=<your-anthropic-api-key>
```

8. Restart aictx. `run_assist_flow()` will route to Langflow instead of direct Anthropic.

---

## Fallback Behavior

When `LANGFLOW_ASSIST_FLOW_ID` is **not set**, aictx calls Anthropic Claude directly via `_run_via_anthropic()`. The output schema is identical — no downstream code changes required.

---

## Tier-Based Behavior Reference

The system prompt instructs Claude to adapt responses based on the customer tier inferred from `conversation_count`:

| Tier | Condition | Claude Behavior |
|------|-----------|-----------------|
| VIP | `conversation_count >= 10`, no recent frustrated sentiment | Prioritize escalation options, personalized responses, retention focus |
| Returning | `conversation_count >= 5` (not VIP-eligible) | Reference customer history, show familiarity |
| New | `conversation_count < 5` | Focus on clear explanations, set accurate expectations |

The tier is not explicitly passed to Langflow — it is implied by the `conversation_count` and `channel_history` in the profile block. Claude infers the tier internally from the guidelines in the system prompt.
