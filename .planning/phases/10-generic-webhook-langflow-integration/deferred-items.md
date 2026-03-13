# Deferred Items — Phase 10

## Out-of-scope int annotations (discovered during 10-01 execution)

Files not in 10-01 scope that still use `conversation_id: int` / `contact_id: int`:
- `fastapi/tasks/assist.py`: `generate_assist`, `_run_assist` signatures
- `fastapi/services/sse_hub.py`: `conversation_id: int` parameter
- `fastapi/services/assist_service.py`: `conversation_id: int` parameter
- `fastapi/services/crm_client.py`: `conversation_id: int` in `patch_twenty_person`
- `fastapi/routers/assist.py`: `conversation_id: int` path param

These are type annotation mismatches only — Python does not enforce them at runtime.
Celery serializes/deserializes via JSON so str values pass through safely.
Should be cleaned up in a follow-up plan when assist endpoints are refactored.
