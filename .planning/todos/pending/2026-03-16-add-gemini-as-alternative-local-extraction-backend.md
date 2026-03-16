---
created: 2026-03-16T15:09:24.809Z
title: Add Gemini as alternative local extraction backend
area: api
files:
  - fastapi/services/local_extractor.py
  - fastapi/services/langflow_client.py
---

## Problem

Phase 21 added Ollama/Phi-4-mini as a local extraction option alongside existing Gemini API extraction. The user wants Gemini to also be supported as a first-class extraction backend — currently it exists as a fallback within `local_extractor.py` and as the default `EXTRACTION_MODE=gemini` path, but the system prompt optimization and structured output patterns from Phase 21 could be applied to improve Gemini extraction quality too. The three-way dispatch (`langflow|local|gemini`) already supports this, but the Gemini path uses the older extraction logic without the optimized system prompts developed for Phi-4-mini.

## Solution

- Apply the optimized system prompt from `local_extractor.py` to the Gemini extraction path in `langflow_client.py`
- Ensure `ExtractionResult.model_json_schema()` structured output constraint is used for Gemini calls (Gemini supports JSON mode)
- Consider a unified `extract()` interface that both Ollama and Gemini backends implement
- Keep Langflow as the highest-priority path when configured
