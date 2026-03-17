"""Gemini 2.5 Flash structured extraction service.

Extracts customer profile fields from raw conversation text using
Google Gemini with structured JSON output (Pydantic schema).
"""
import os
from typing import Literal

from google import genai
from pydantic import BaseModel


class ExtractionResult(BaseModel):
    """Structured customer profile extracted from a conversation."""

    name: str
    intent: str
    issue_category: str
    sentiment: Literal["positive", "neutral", "negative", "frustrated"]
    key_facts: list[str]


_EXTRACTION_PROMPT = """\
You are a customer support analyst. Extract a structured customer profile from the \
conversation below.

Return a JSON object with these fields:
- name: Customer's full name (empty string if unknown)
- intent: What the customer wants to achieve (1 sentence)
- issue_category: Category of the issue (e.g. "billing", "technical", "shipping")
- sentiment: One of "positive", "neutral", "negative", "frustrated"
- key_facts: Extract 3-5 key facts as standalone sentences about the customer or \
their situation.

Conversation:
{conversation_text}
"""


async def extract_customer_profile(conversation_text: str) -> ExtractionResult:
    """Extract a structured customer profile from conversation text using Gemini.

    Args:
        conversation_text: Full conversation transcript as a single string.

    Returns:
        ExtractionResult with name, intent, issue_category, sentiment, key_facts.
    """
    client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))
    prompt = _EXTRACTION_PROMPT.format(conversation_text=conversation_text)

    response = await client.aio.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_json_schema": ExtractionResult.model_json_schema(),
        },
    )

    result = ExtractionResult.model_validate_json(response.text)

    # Cap key_facts at 5 per extraction (max 20 enforced at upsert level)
    if len(result.key_facts) > 5:
        result = result.model_copy(update={"key_facts": result.key_facts[:5]})

    return result
