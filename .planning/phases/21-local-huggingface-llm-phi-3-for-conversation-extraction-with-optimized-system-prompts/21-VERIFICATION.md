---
phase: 21-local-huggingface-llm-phi-3-for-conversation-extraction-with-optimized-system-prompts
verified: 2026-03-16T14:00:00Z
status: passed
score: 5/5 must-haves verified
re_verification: false
---

# Phase 21: Local Phi-4-mini Extraction via Ollama — Verification Report

**Phase Goal:** Local Phi-4-mini extraction via Ollama with optimized system prompts, Gemini fallback, three-way EXTRACTION_MODE dispatch, Docker service
**Verified:** 2026-03-16T14:00:00Z
**Status:** passed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| #   | Truth                                                                                           | Status     | Evidence                                                                                                       |
| --- | ----------------------------------------------------------------------------------------------- | ---------- | -------------------------------------------------------------------------------------------------------------- |
| 1   | `local_extractor.py` exports `extract_with_local_llm` using Ollama AsyncClient with JSON schema enforcement and Gemini fallback | ✓ VERIFIED | File exists at `fastapi/services/local_extractor.py` (86 lines, substantive); uses `AsyncClient(host=base_url)`, `format=ExtractionResult.model_json_schema()`, `options={"temperature": 0.0}`; catches `(ValueError, json.JSONDecodeError)` and falls back to `extract_customer_profile()` |
| 2   | `langflow_client.py` dispatches to local extractor when `EXTRACTION_MODE=local`                | ✓ VERIFIED | Three-way if/elif/else at module level (lines 20-25); `run_extraction_flow()` checks `OLLAMA_EXTRACTION_URL` at call time and conditionally imports + calls `extract_with_local_llm` |
| 3   | `docker-compose.yml` has `ollama` service with phi4-mini model pull and healthcheck            | ✓ VERIFIED | `ollama` service at lines 89-106; entrypoint pulls `${OLLAMA_EXTRACTION_MODEL:-phi4-mini:3.8b}`; healthcheck uses `ollama list \| grep -q phi4-mini`; `aictx-worker` depends_on `ollama: condition: service_healthy` |
| 4   | Unit tests cover extraction dispatch routing, local extractor success/failure/fallback         | ✓ VERIFIED | 19 tests pass: 6 in `test_local_extractor.py` (EXTR-LOCAL-01/02/05/06 + fallback + env config) and 3 new dispatch routing tests in `test_extraction.py` (routes-to-local, langflow-priority, mode-resolves-to-local) |
| 5   | Environment config documented (`OLLAMA_EXTRACTION_URL`, `OLLAMA_EXTRACTION_MODEL`)             | ✓ VERIFIED | `aictx.env.example` lines 9-14 document both vars with comments; both commented-out by default (opt-in) |

**Score:** 5/5 truths verified

---

### Required Artifacts

| Artifact | Expected | Status | Details |
| --- | --- | --- | --- |
| `fastapi/services/local_extractor.py` | Ollama AsyncClient extraction with JSON schema enforcement | ✓ VERIFIED | 86 lines, exports `extract_with_local_llm`, uses `format=ExtractionResult.model_json_schema()`, Gemini fallback on `(ValueError, json.JSONDecodeError)`, `httpx.ConnectError` propagates |
| `fastapi/tests/test_local_extractor.py` | Unit tests for local extractor (EXTR-LOCAL-01, 02, 05, 06) | ✓ VERIFIED | 204 lines, 6 tests, all passing |
| `fastapi/services/langflow_client.py` | Three-way EXTRACTION_MODE dispatch (langflow > local > gemini) | ✓ VERIFIED | `EXTRACTION_MODE` module variable with three values; `run_extraction_flow()` checks env vars at call time |
| `docker-compose.yml` | Ollama service definition with healthcheck and volume | ✓ VERIFIED | `ollama` service with `./data/ollama:/root/.ollama` volume, healthcheck verifying model pulled, `start_period: 120s`, `internal` network only |
| `aictx.env.example` | Documentation of `OLLAMA_EXTRACTION_URL` and `OLLAMA_EXTRACTION_MODEL` | ✓ VERIFIED | Lines 9-14, both vars present, commented out |
| `fastapi/tests/test_extraction.py` | Dispatch routing tests for local mode (EXTR-LOCAL-03, 04) | ✓ VERIFIED | 3 new tests added: routes-to-local, langflow-priority, mode-resolves-to-local |

---

### Key Link Verification

| From | To | Via | Status | Details |
| --- | --- | --- | --- | --- |
| `fastapi/services/local_extractor.py` | `ollama.AsyncClient` | `client.chat(format=ExtractionResult.model_json_schema())` | ✓ WIRED | Line 11: `from ollama import AsyncClient`; line 61: `await client.chat(..., format=ExtractionResult.model_json_schema(), ...)` |
| `fastapi/services/local_extractor.py` | `fastapi/services/gemini_extractor.py` | `from services.gemini_extractor import ExtractionResult, extract_customer_profile` | ✓ WIRED | Line 13 import; fallback call at line 79 inside except block |
| `fastapi/services/langflow_client.py` | `fastapi/services/local_extractor.py` | Conditional import and call in `run_extraction_flow()` | ✓ WIRED | Lines 72-73: `from services.local_extractor import extract_with_local_llm` inside function body; immediately awaited |
| `docker-compose.yml` | `aictx-worker` | `depends_on ollama condition: service_healthy` | ✓ WIRED | Lines 136-137: `ollama: condition: service_healthy` in `aictx-worker.depends_on` |

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| --- | --- | --- | --- | --- |
| LLM-01 | 21-01 | Local LLM extraction service (Ollama/phi4-mini) | ✓ SATISFIED | `local_extractor.py` implements `extract_with_local_llm` with AsyncClient |
| LLM-02 | 21-02 | Three-way dispatch in `run_extraction_flow()` | ✓ SATISFIED | `langflow_client.py` routes langflow > local > gemini via env var checks |
| LLM-03 | 21-02 | Docker Compose Ollama service | ✓ SATISFIED | `ollama` service in `docker-compose.yml` with healthcheck and volume |
| LLM-04 | 21-01 | Gemini fallback on parse failure | ✓ SATISFIED | `except (ValueError, json.JSONDecodeError)` block calls `extract_customer_profile()` with WARNING log |
| LLM-05 | 21-02 | `aictx-worker` depends on ollama healthcheck | ✓ SATISFIED | `depends_on: ollama: condition: service_healthy` in compose file |
| LLM-06 | 21-01, 21-02 | Unit tests for extraction routing and local extractor | ✓ SATISFIED | 19 tests pass (6 local extractor + 3 dispatch routing + 10 pre-existing) |

---

### Anti-Patterns Found

None. Scan of `fastapi/services/local_extractor.py` and `fastapi/services/langflow_client.py` returned no TODO, FIXME, placeholder, or stub patterns.

---

### Human Verification Required

#### 1. First-Run Docker Compose Model Pull

**Test:** Run `docker compose up ollama` on a machine without cached Ollama models.
**Expected:** Ollama service starts, pulls `phi4-mini:3.8b` (2-5 min), then becomes healthy. `aictx-worker` starts only after Ollama is healthy.
**Why human:** Model download duration and Docker healthcheck timing cannot be verified programmatically without a live Docker environment.

#### 2. End-to-End Local Extraction

**Test:** Set `OLLAMA_EXTRACTION_URL=http://ollama:11434` in `aictx.env`, run `docker compose up`, submit a test webhook containing a customer conversation.
**Expected:** Worker logs show "EXTRACTION_MODE=local", extraction completes without Gemini API call, `CustomerProfile` is written to DB.
**Why human:** Requires live Ollama + Docker network + Procrastinate worker running together.

---

### Test Run Results

```
19 passed, 1 warning in 0.83s
```

All 19 tests pass: 6 in `test_local_extractor.py`, 3 new dispatch routing tests in `test_extraction.py`, and 10 pre-existing extraction tests with zero regressions.

Docker Compose validates: `docker compose config --quiet` exits 0.

All 4 documented commit hashes confirmed in git history:
- `99b3f61` — test(21-01): failing tests for local Ollama extractor (RED)
- `e7e9f46` — feat(21-01): local Ollama extractor implementation (GREEN)
- `d304d1f` — feat(21-02): three-way EXTRACTION_MODE dispatch
- `8adb576` — feat(21-02): Ollama Docker Compose service and env config

---

_Verified: 2026-03-16T14:00:00Z_
_Verifier: Claude (gsd-verifier)_
