"""Provision custom fields on the Twenty CRM Person object.

Usage:
    uv run python scripts/provision_crm_fields.py

Requires:
    TWENTY_API_URL  - URL of your Twenty CRM instance (e.g., http://twenty-server:3000)
    TWENTY_API_KEY  - API key from Twenty Settings > API Keys > Generate new key

This script is idempotent: it checks existing fields before creating and skips
any that are already present. Safe to run multiple times.

Custom fields provisioned on the Person object:
    - chatwootConversationUrl (TEXT)  — last Chatwoot conversation link
    - inferredTier (TEXT)             — customer tier: new / regular / enterprise
    - lastSentiment (TEXT)            — last detected sentiment
    - lastIssueCategory (TEXT)        — last detected issue category
"""
import asyncio
import logging
import os
import sys

import httpx

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

REQUIRED_FIELDS = [
    {"name": "chatwootConversationUrl", "label": "Chatwoot Conversation URL", "type": "TEXT"},
    {"name": "inferredTier", "label": "Inferred Tier", "type": "TEXT"},
    {"name": "lastSentiment", "label": "Last Sentiment", "type": "TEXT"},
    {"name": "lastIssueCategory", "label": "Last Issue Category", "type": "TEXT"},
]


async def provision() -> None:
    """Provision custom fields on the Twenty CRM Person object (idempotent)."""
    api_key = os.environ.get("TWENTY_API_KEY", "")
    if not api_key:
        logger.error(
            "TWENTY_API_KEY is not set. "
            "Generate an API key in Twenty Settings > API Keys and set it as TWENTY_API_KEY."
        )
        sys.exit(1)

    api_url = os.environ.get("TWENTY_API_URL", "http://localhost:3000").rstrip("/")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    provisioned = 0
    already_existed = 0
    failed = 0

    async with httpx.AsyncClient(timeout=30.0) as client:
        # Step 1: Fetch existing metadata objects to find Person and its fields
        logger.info("Fetching metadata objects from %s ...", api_url)
        try:
            response = await client.get(f"{api_url}/rest/metadata/objects", headers=headers)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error("Failed to fetch metadata objects: %s", exc)
            sys.exit(1)
        except httpx.RequestError as exc:
            logger.error("Cannot connect to Twenty at %s: %s", api_url, exc)
            sys.exit(1)

        objects_data = response.json()

        # Locate the Person object
        person_object = None
        for obj in objects_data.get("data", {}).get("objects", []):
            if obj.get("nameSingular") == "person":
                person_object = obj
                break

        if person_object is None:
            logger.error(
                "Could not find 'person' object in Twenty metadata. "
                "Verify your TWENTY_API_URL points to a valid Twenty instance."
            )
            sys.exit(1)

        object_metadata_id = person_object["id"]
        logger.info("Found Person object (id=%s)", object_metadata_id)

        # Extract existing field names
        existing_fields: set[str] = {
            field.get("name", "")
            for field in person_object.get("fields", [])
        }
        logger.info("Existing fields on Person: %d total", len(existing_fields))

        # Step 2: Create missing fields
        for field_spec in REQUIRED_FIELDS:
            field_name = field_spec["name"]

            if field_name in existing_fields:
                logger.info("  [SKIP]   %s — already exists", field_name)
                already_existed += 1
                continue

            logger.info("  [CREATE] %s ...", field_name)
            payload = {
                "type": field_spec["type"],
                "name": field_name,
                "label": field_spec["label"],
                "objectMetadataId": object_metadata_id,
                "isNullable": True,
            }

            try:
                create_response = await client.post(
                    f"{api_url}/rest/metadata/fields",
                    headers=headers,
                    json=payload,
                )
                if create_response.status_code == 404:
                    logger.warning(
                        "  [WARN]   %s — POST /rest/metadata/fields returned 404. "
                        "This endpoint may not be available in your Twenty version. "
                        "Create the field manually: Twenty > Settings > Data model > Person > Add field.",
                        field_name,
                    )
                    failed += 1
                    continue
                create_response.raise_for_status()
                logger.info("  [OK]     %s — created successfully", field_name)
                provisioned += 1
            except httpx.HTTPStatusError as exc:
                logger.error("  [ERROR]  %s — HTTP error: %s", field_name, exc)
                failed += 1

    # Summary
    logger.info(
        "Done. %d field(s) provisioned, %d already existed, %d failed.",
        provisioned,
        already_existed,
        failed,
    )
    if failed > 0:
        logger.warning(
            "%d field(s) could not be created automatically. "
            "Create them manually via Twenty > Settings > Data model > Person > Add field.",
            failed,
        )
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(provision())
