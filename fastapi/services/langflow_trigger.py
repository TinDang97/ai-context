"""Langflow webhook trigger service.

Posts a fire-and-forget trigger payload to a Langflow webhook endpoint.
The caller (Procrastinate task) is responsible for storing correlation metadata
in the database BEFORE calling this function.
"""
import os

import httpx


async def post_to_langflow(flow_id: str, payload: dict, api_url: str, api_key: str) -> None:
    """POST payload to Langflow webhook endpoint. Fire-and-forget.

    Args:
        flow_id: Langflow flow UUID.
        payload: JSON-serializable dict to send as the request body.
        api_url: Base URL of the Langflow instance (e.g. http://langflow:7860).
        api_key: Langflow API key — included as x-api-key header if non-empty.

    Raises:
        httpx.HTTPStatusError: If Langflow returns a non-2xx response.
        httpx.RequestError: On connection / timeout errors.
    """
    headers = {"x-api-key": api_key} if api_key else {}
    url = f"{api_url}/api/v1/webhook/{flow_id}"
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()
