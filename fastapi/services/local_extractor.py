"""Local Ollama extraction service using Phi-4-mini structured output.

Extracts customer profile fields from raw conversation text using a locally-served
Ollama model with grammar-constrained JSON schema enforcement. Falls back to Gemini
on parse/validation failure to preserve extraction SLA.
"""
import json
import logging
import os

from ollama import AsyncClient

from services.gemini_extractor import ExtractionResult, extract_customer_profile

logger = logging.getLogger(__name__)

_LOCAL_EXTRACTION_PROMPT = """\
You are a customer support data analyst. Extract a structured customer profile from the \
conversation below.

Return ONLY a JSON object with exactly these fields:
- name: Customer full name (empty string if unknown)
- intent: What the customer wants to achieve (1 sentence, concise)
- issue_category: Issue category, lowercase (e.g. "billing", "technical", "shipping")
- sentiment: MUST be one of exactly: "positive", "neutral", "negative", "frustrated"
- key_facts: List of 3-5 standalone sentences about the customer or their situation

Do not include any explanation or text outside the JSON object.

Conversation:
{conversation_text}
"""


async def extract_with_local_llm(
    conversation_text: str,
    base_url: str = "http://ollama:11434",
) -> ExtractionResult:
    """Extract customer profile using local Ollama/phi4-mini with JSON schema enforcement.

    Uses grammar-constrained structured output via format=ExtractionResult.model_json_schema().
    Falls back to Gemini on ValidationError or JSONDecodeError to preserve extraction SLA.
    Lets httpx.ConnectError propagate — Ollama unreachable means the Procrastinate retry
    mechanism should handle the failure.

    Args:
        conversation_text: Full conversation transcript as a single string.
        base_url: Ollama server base URL. Defaults to the Docker Compose service address.

    Returns:
        ExtractionResult with name, intent, issue_category, sentiment, key_facts.

    Raises:
        httpx.ConnectError: When Ollama service is unreachable. Not caught — caller retries.
        ollama.ResponseError: When model is not found on the Ollama server. Not caught.
    """
    client = AsyncClient(host=base_url)
    model = os.getenv("OLLAMA_EXTRACTION_MODEL", "phi4-mini:3.8b")
    prompt = _LOCAL_EXTRACTION_PROMPT.format(conversation_text=conversation_text)

    response = await client.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        format=ExtractionResult.model_json_schema(),
        options={"temperature": 0.0},  # Deterministic output for extraction
    )

    raw = response.message.content

    try:
        result = ExtractionResult.model_validate_json(raw)
    except (ValueError, json.JSONDecodeError) as exc:
        # ValidationError is a subclass of ValueError in Pydantic v2
        logger.warning(
            "local_extractor: parse/validation error — falling back to Gemini. "
            "Error: %s",
            exc,
        )
        return await extract_customer_profile(conversation_text)

    # Cap key_facts at 5 (mirrors gemini_extractor.py)
    if len(result.key_facts) > 5:
        result = result.model_copy(update={"key_facts": result.key_facts[:5]})

    return result
