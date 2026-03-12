"""Langflow HTTP client for extraction flow execution.

Calls Langflow's /api/v1/run/{flow_id} endpoint to run extraction flows.
Falls back to direct Gemini extraction when LANGFLOW_EXTRACTION_FLOW_ID is unset.
"""
import os

import httpx

from services.gemini_extractor import ExtractionResult, extract_customer_profile

# EXTRACTION_MODE: "langflow" if flow ID is configured, otherwise "gemini"
EXTRACTION_MODE: str = (
    "langflow" if os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID") else "gemini"
)


async def run_extraction_flow(conversation_text: str) -> ExtractionResult:
    """Run the extraction flow via Langflow or direct Gemini based on configuration.

    If LANGFLOW_EXTRACTION_FLOW_ID is set, calls the Langflow API.
    Otherwise falls back to direct Gemini extraction.

    Args:
        conversation_text: Full conversation transcript as a single string.

    Returns:
        ExtractionResult with extracted customer profile fields.

    Raises:
        httpx.HTTPStatusError: If Langflow API returns non-200 response.
    """
    flow_id = os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID")

    if not flow_id:
        # Direct Gemini fallback — no Langflow required
        return await extract_customer_profile(conversation_text)

    api_url = os.environ.get("LANGFLOW_API_URL", "http://langflow:7860")
    api_key = os.environ.get("LANGFLOW_API_KEY", "")

    url = f"{api_url}/api/v1/run/{flow_id}"
    headers = {"Authorization": f"Bearer {api_key}"}
    payload = {"input_value": conversation_text}

    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()

    data = response.json()
    output_text: str = data["outputs"][0]["outputs"][0]["results"]["message"]["text"]

    return ExtractionResult.model_validate_json(output_text)
