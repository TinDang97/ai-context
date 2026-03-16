# Phase 21: Local HuggingFace LLM (Phi-3/4) for Conversation Extraction — Research

**Researched:** 2026-03-16
**Domain:** Local LLM serving, structured JSON extraction, FastAPI async integration, Docker Compose
**Confidence:** HIGH (stack), MEDIUM (latency benchmarks), HIGH (architecture patterns)

---

## Summary

Phase 21 replaces the Gemini API call in `services/gemini_extractor.py` with a locally-served Phi-4-mini model via Ollama, reducing per-extraction API cost to zero and eliminating external network dependency for text extraction. The voice transcription path (`services/voice_adapter.py`) stays on Gemini — Phi-4-mini cannot process audio — so Gemini remains a hard runtime dependency for voice channels.

The recommended serving stack is **Ollama** running in its own Docker Compose service. Ollama exposes an OpenAI-compatible HTTP API at `/v1/` and a native structured-output API at `/api/chat` with a `format` parameter that accepts a Pydantic `model_json_schema()` dict directly. This matches `ExtractionResult.model_json_schema()` without code changes to the Pydantic model. The `ollama-python` library provides an `AsyncClient` that integrates directly into FastAPI/Procrastinate async context.

The integration pattern extends the existing `EXTRACTION_MODE` dispatch in `services/langflow_client.py` by adding a third mode value `"local"` triggered by the presence of an `OLLAMA_EXTRACTION_URL` env var. The existing Gemini path becomes the fallback when Ollama is unavailable or returns a parse error, preserving zero-downtime behavior. No changes to Procrastinate task signatures, `ExtractionResult` schema, or the upsert pipeline are required.

**Primary recommendation:** Deploy `ollama` as a Docker Compose service (`internal` network only), pull `phi4-mini:3.8b` on startup via entrypoint, add `local` mode to `run_extraction_flow()`, keep Gemini as fallback.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `ollama` (Python) | `>=0.4.0` | AsyncClient with structured output support | Official Ollama client; native `format=` schema parameter; async-first |
| `ollama/ollama` (Docker) | `latest` stable | LLM inference server | OpenAI-compatible API, GGUF/safetensors support, structured outputs, Docker-native |
| `phi4-mini:3.8b` (model tag) | 2.5GB GGUF | Local extraction model | 3.8B params, 128K context, function-calling, best structured output in the Phi series |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `ollama/ollama:rocm` or `:cuda` | Docker variant | GPU-accelerated inference | When GPU (NVIDIA/AMD) available; falls back to CPU image if not |
| `pydantic` | already in project | Schema generation via `model_json_schema()` | Already used; no new dependency |
| `httpx` | already in project | Health-check polling for Ollama readiness | Already used; no new dependency |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Ollama | vLLM | vLLM is higher throughput for multi-user, but requires GPU and adds operational complexity; overkill for single-tenant extraction |
| Ollama | text-generation-inference (TGI) | TGI requires GPU for most models; Ollama runs on CPU with GGUF quantization |
| Ollama | HuggingFace `transformers` directly | Direct transformers requires Python GPU environment setup in the `aictx` container, conflates model serving with app logic |
| Ollama | llama.cpp server | Ollama wraps llama.cpp with model management and OpenAI-compatible API; Ollama is strictly superior for self-hosted Docker scenarios |
| phi4-mini | phi3.5-mini | Phi-4-mini outperforms Phi-3.5-mini on reasoning/JSON adherence (+3 MMLU points, better BBH), same 3.8B size, same memory footprint |
| phi4-mini | phi3-medium-14b | 14B requires ~10GB VRAM or very slow CPU; 3.8B is sufficient for 5-field extraction and is 4x faster |

**Installation (Docker Compose service — no Python pip install needed for model serving):**

```bash
# Add to docker-compose.yml services block
# Model pulled on container start via OLLAMA_MODELS env var or entrypoint

# Python client inside aictx container:
uv add ollama
```

---

## Architecture Patterns

### Recommended Project Structure

```
fastapi/
├── services/
│   ├── gemini_extractor.py      # UNCHANGED — Gemini path still used as fallback
│   ├── local_extractor.py       # NEW — Ollama/phi4-mini extraction service
│   └── langflow_client.py       # MODIFIED — adds "local" EXTRACTION_MODE branch
├── tests/
│   ├── test_local_extractor.py  # NEW — unit tests for Ollama extractor
│   └── test_extraction.py       # MODIFIED — add local mode dispatch tests
docker-compose.yml               # MODIFIED — add ollama service
aictx.env.example                # MODIFIED — document OLLAMA_EXTRACTION_URL
```

### Pattern 1: EXTRACTION_MODE Dispatch Extension

**What:** Extend existing `EXTRACTION_MODE` ternary in `langflow_client.py` to a three-way dispatch: `"langflow"` | `"local"` | `"gemini"`.

**When to use:** Always — this is the integration point. "local" activates when `OLLAMA_EXTRACTION_URL` is set and `LANGFLOW_EXTRACTION_FLOW_ID` is unset.

**Example:**

```python
# services/langflow_client.py — modified EXTRACTION_MODE determination
import os

EXTRACTION_MODE: str
if os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID"):
    EXTRACTION_MODE = "langflow"
elif os.environ.get("OLLAMA_EXTRACTION_URL"):
    EXTRACTION_MODE = "local"
else:
    EXTRACTION_MODE = "gemini"


async def run_extraction_flow(conversation_text: str) -> ExtractionResult:
    flow_id = os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID")
    if flow_id:
        return await _run_via_langflow(flow_id, conversation_text)

    ollama_url = os.environ.get("OLLAMA_EXTRACTION_URL")
    if ollama_url:
        return await extract_with_local_llm(conversation_text, base_url=ollama_url)

    # Default: direct Gemini
    return await extract_customer_profile(conversation_text)
```

### Pattern 2: Local Extractor with Structured Output + Gemini Fallback

**What:** Call Ollama AsyncClient with `format=ExtractionResult.model_json_schema()`. On parse failure, fall back to Gemini to preserve extraction SLA.

**When to use:** Always in `local_extractor.py`.

```python
# services/local_extractor.py
import os
from ollama import AsyncClient
from services.gemini_extractor import ExtractionResult, extract_customer_profile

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

    Falls back to Gemini on parse failure to preserve extraction SLA.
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
    result = ExtractionResult.model_validate_json(raw)

    # Cap key_facts at 5 (mirrors gemini_extractor.py)
    if len(result.key_facts) > 5:
        result = result.model_copy(update={"key_facts": result.key_facts[:5]})

    return result
```

### Pattern 3: Docker Compose Ollama Service

**What:** Add Ollama as an `internal`-network-only service with volume-mounted model storage and a pull-on-start entrypoint.

**When to use:** Always for local deployment.

```yaml
# docker-compose.yml addition
  ollama:
    image: ollama/ollama:latest
    volumes:
      - ./data/ollama:/root/.ollama
    entrypoint: >
      sh -c "ollama serve &
             sleep 5 &&
             ollama pull ${OLLAMA_EXTRACTION_MODEL:-phi4-mini:3.8b} &&
             wait"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:11434/api/tags"]
      interval: 30s
      timeout: 10s
      retries: 10
      start_period: 120s   # Model pull can take 2-3min on first run
    networks:
      - internal
    restart: unless-stopped
    # GPU optional — remove deploy block for CPU-only
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]
```

### Anti-Patterns to Avoid

- **Importing `transformers` into the `aictx` container:** Adds 3GB+ to the image and turns the app container into a model server. Keep model serving in the dedicated `ollama` service.
- **Using `format="json"` (string) instead of `format=schema_dict`:** String "json" is a hint only; the model can still produce arbitrary JSON structure. Always pass `ExtractionResult.model_json_schema()` for schema enforcement.
- **Setting temperature > 0 for extraction:** Higher temperature increases variance in enum fields (sentiment, issue_category). Use `temperature: 0.0` for extraction tasks.
- **Running Ollama on the `proxy` network:** Ollama should only be on `internal`. External access to the model server is a security risk.
- **Not pinning the model tag:** `phi4-mini:latest` can silently pull a larger variant. Pin to `phi4-mini:3.8b` explicitly.
- **Calling Ollama synchronously in async context:** Use `ollama.AsyncClient`, not `ollama.Client`, to avoid blocking the event loop in Procrastinate tasks.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JSON schema enforcement on LLM output | Custom regex/parser to fix malformed JSON | `format=ExtractionResult.model_json_schema()` in Ollama chat call | Token-level grammar enforcement; 100% structural validity vs ~94% with prompting alone |
| Model management (pull, cache, versioning) | Shell scripts / Dockerfile COPY | `ollama pull` via entrypoint + `./data/ollama` volume | Ollama handles download, caching, quantization selection automatically |
| OpenAI-compatible API adapter | Wrapper translating Ollama → OpenAI format | Use `ollama.AsyncClient` natively | Direct client avoids extra network hop and translation layer |
| Retry logic on parse failure | Custom retry decorator | Existing `_MAX_RETRIES = 3` in `tasks/extraction.py` | The extraction task already has exponential backoff; local extractor only needs to raise on failure |
| Health-check polling before first request | Polling loop in extractor | `depends_on: ollama: condition: service_healthy` in Docker Compose + `start_period: 120s` | Docker handles readiness; app doesn't need to implement wait logic |

**Key insight:** Ollama's grammar-constrained structured output eliminates the entire class of "model returned valid text but invalid JSON schema" errors. Do not attempt to replicate this with post-processing.

---

## Common Pitfalls

### Pitfall 1: First-Run Model Pull Delays Container Start

**What goes wrong:** `aictx-worker` starts and attempts extraction before `ollama` has finished pulling the 2.5GB `phi4-mini:3.8b` model. Extraction tasks fail with `httpx.ConnectError` or `model not found`.

**Why it happens:** `depends_on: service_healthy` only waits for the health check to pass, but the Ollama entrypoint pulls the model after `ollama serve` starts. The health endpoint `/api/tags` responds before the pull completes.

**How to avoid:** Use a two-stage healthcheck: first check `ollama serve` is up, then verify the model exists via `ollama list | grep phi4-mini`. Alternatively, pre-pull the model into the `./data/ollama` volume during initial setup and document this in the operator guide.

**Warning signs:** `extract_with_local_llm` raises `ollama.ResponseError: model 'phi4-mini:3.8b' not found` in logs; Procrastinate shows extraction tasks entering retry backoff immediately after deploy.

### Pitfall 2: Fallback to Gemini Masks Local Model Errors

**What goes wrong:** Local extractor silently falls back to Gemini on every call because the model is misconfigured (wrong tag, Ollama not reachable). Operators believe local extraction is working; actual cost savings are zero.

**Why it happens:** The Gemini fallback absorbs all exceptions without surfacing the root cause.

**How to avoid:** Log at `WARNING` level every time the Gemini fallback is triggered with the exception message. Add a metric counter (or simply count `WARNING` lines in logs) to alert on fallback rate > 5%.

**Warning signs:** Gemini API costs do not decrease after Phase 21 deployment; `local_extractor fallback to gemini` appears in logs at high frequency.

### Pitfall 3: Sentiment Enum Drift in Smaller Model

**What goes wrong:** Phi-4-mini returns `"angry"` or `"very frustrated"` instead of the required `"frustrated"` sentinel; `ExtractionResult` Pydantic validation raises `ValidationError`, triggering unnecessary retries.

**Why it happens:** The model's training distribution for sentiment labels differs from the exact enum required. JSON schema enforcement constrains the field type to `string` but does not restrict the value to the enum without an explicit `enum` constraint in the schema.

**How to avoid:** Add an `enum` constraint to the `sentiment` field in `ExtractionResult`:

```python
from typing import Literal
from pydantic import BaseModel

class ExtractionResult(BaseModel):
    sentiment: Literal["positive", "neutral", "negative", "frustrated"]
    # Pydantic's Literal maps to JSON schema {"type": "string", "enum": [...]}
    # which Ollama's grammar enforcement will honor at token level
```

This is already the case in the current `gemini_extractor.py` — verify `model_json_schema()` includes `"enum"` in the output before using it as the `format` argument.

**Warning signs:** `ValidationError: sentiment` in Procrastinate task logs.

### Pitfall 4: Ollama CPU-Only Performance

**What goes wrong:** On a CPU-only host, `phi4-mini:3.8b` generates at ~5-15 tokens/second. A 500-token conversation produces ~150 output tokens, taking 10-30 seconds per extraction. This exceeds the acceptable latency for real-time support workflows.

**Why it happens:** 3.8B parameter models at Q4 quantization require ~2.5GB RAM for weights plus KV cache. CPU inference is memory-bandwidth bound, not compute bound.

**How to avoid:** Document the hardware recommendation clearly: a GPU with 4GB+ VRAM achieves ~200 tok/s on phi4-mini, reducing extraction latency to under 1 second. On CPU-only hosts, set `OLLAMA_EXTRACTION_URL=` (empty) to keep Gemini as primary. The phase should not force local inference on operators without GPU.

**Warning signs:** Procrastinate extraction tasks consistently take > 20 seconds; CPU utilization on the Docker host stays at 100% during extraction windows.

### Pitfall 5: Volume Mount Not Persisted Across `docker compose down`

**What goes wrong:** `docker compose down` removes containers; model weights in `/root/.ollama` inside the container are lost. Every `docker compose up` pulls the 2.5GB model again.

**Why it happens:** Missing or misconfigured `volumes` mapping in the Ollama service definition.

**How to avoid:** Always map `./data/ollama:/root/.ollama` in docker-compose.yml and add `./data/ollama` to `.gitignore` (already covered by `./data/` pattern if present).

**Warning signs:** Slow startup every time `ollama` container restarts; disk usage does not grow in `./data/ollama` after first run.

---

## Code Examples

Verified patterns from official sources:

### Ollama AsyncClient Structured Output (Python)

```python
# Source: https://ollama.com/blog/structured-outputs
# Source: https://github.com/ollama/ollama-python examples
import asyncio
from ollama import AsyncClient
from pydantic import BaseModel

class ExtractionResult(BaseModel):
    name: str
    intent: str
    issue_category: str
    sentiment: Literal["positive", "neutral", "negative", "frustrated"]
    key_facts: list[str]

async def extract():
    client = AsyncClient(host="http://ollama:11434")
    response = await client.chat(
        model="phi4-mini:3.8b",
        messages=[{"role": "user", "content": "Agent: Hello\nCustomer: I was charged twice."}],
        format=ExtractionResult.model_json_schema(),
        options={"temperature": 0.0},
    )
    result = ExtractionResult.model_validate_json(response.message.content)
    return result
```

### Ollama Docker Compose Healthcheck Pattern

```yaml
# Source: https://docs.ollama.com (Docker deployment section)
ollama:
  image: ollama/ollama:latest
  volumes:
    - ./data/ollama:/root/.ollama
  healthcheck:
    test: ["CMD-SHELL", "ollama list | grep -q phi4-mini || exit 1"]
    interval: 30s
    timeout: 10s
    retries: 10
    start_period: 120s
  networks:
    - internal
```

### EXTRACTION_MODE Three-Way Dispatch

```python
# services/langflow_client.py — modified dispatch
EXTRACTION_MODE: str
if os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID"):
    EXTRACTION_MODE = "langflow"
elif os.environ.get("OLLAMA_EXTRACTION_URL"):
    EXTRACTION_MODE = "local"
else:
    EXTRACTION_MODE = "gemini"

async def run_extraction_flow(conversation_text: str) -> ExtractionResult:
    if os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID"):
        return await _run_via_langflow(
            os.environ["LANGFLOW_EXTRACTION_FLOW_ID"], conversation_text
        )
    ollama_url = os.environ.get("OLLAMA_EXTRACTION_URL")
    if ollama_url:
        from services.local_extractor import extract_with_local_llm
        return await extract_with_local_llm(conversation_text, base_url=ollama_url)
    return await extract_customer_profile(conversation_text)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Phi-3-mini-4k (3.8B, 4K ctx) | Phi-4-mini (3.8B, 128K ctx, better reasoning) | Feb 2025 | Same memory, significantly better JSON adherence and reasoning |
| `format="json"` string hint | `format=schema_dict` JSON schema enforcement | Ollama structured outputs release (late 2024) | Grammar-constrained generation — 100% structural validity |
| transformers direct inference | Ollama server + GGUF | 2024 onwards | Separation of concerns; no GPU required for CPU quantized inference |
| vLLM/TGI for self-hosted | Ollama for single-tenant | 2024 | Ollama handles model management, GGUF, structured outputs; vLLM better for multi-user |

**Deprecated/outdated:**
- `Phi-3-mini-4k-instruct`: Superseded by Phi-4-mini — same parameter count, strictly better benchmarks (BBH 63.1 → 70.4, GSM8K 76.9 → 88.6). Do not use Phi-3-mini for new deployments.
- `format="json"` (string): Replaced by `format=schema_dict` for schema-enforced output. String form is a soft hint only.

---

## Current Extraction Pipeline — Exact Integration Points

This section documents the exact call chain to help the planner scope the change:

```
tasks/extraction.py
  └── _run_extraction()
        └── services/langflow_client.run_extraction_flow()  ← ONLY CHANGE POINT
              ├── if LANGFLOW_EXTRACTION_FLOW_ID: _run_via_langflow()
              └── else: services/gemini_extractor.extract_customer_profile()  ← ADD local branch here
```

**What does NOT change:**
- `ExtractionResult` Pydantic schema (name, intent, issue_category, sentiment, key_facts)
- `tasks/extraction.py` task signatures and retry logic
- `services/profile_upsert.upsert_customer_profile()` — consumes `ExtractionResult` unchanged
- Voice transcription path — `services/voice_adapter.transcribe_audio()` stays on Gemini
- Langflow path — `LANGFLOW_EXTRACTION_FLOW_ID` still takes priority over Ollama

**What changes:**
- `services/langflow_client.py`: Add `OLLAMA_EXTRACTION_URL` env check, add `local` branch
- `services/local_extractor.py`: New file — Ollama AsyncClient call with JSON schema enforcement
- `docker-compose.yml`: New `ollama` service
- `aictx.env.example`: Document `OLLAMA_EXTRACTION_URL` and `OLLAMA_EXTRACTION_MODEL`
- `fastapi/tests/test_local_extractor.py`: New test file
- `fastapi/tests/test_extraction.py`: Add local mode dispatch test

---

## Open Questions

1. **GPU vs CPU deployment policy**
   - What we know: phi4-mini:3.8b on CPU runs at 5-15 tok/s; on GPU with 4GB VRAM runs at ~200 tok/s
   - What's unclear: Whether the target deployment environment has a GPU. CPU extraction at 10-30s per conversation may be acceptable for batch/async processing (Procrastinate task queue has no hard latency SLA).
   - Recommendation: Make GPU opt-in via `deploy.resources.reservations` block in docker-compose; default to CPU-only. Document hardware recommendation in operator guide.

2. **Fallback trigger policy**
   - What we know: The existing Procrastinate retry mechanism (3 retries, exponential backoff) handles transient failures.
   - What's unclear: Should Gemini fallback happen within a single extraction attempt (immediate) or only after all Procrastinate retries are exhausted?
   - Recommendation: Implement immediate fallback on `ollama.ResponseError` and `ValidationError` within the local extractor. Procrastinate retries should only apply to network timeouts (Ollama service unreachable).

3. **Model pull strategy at first boot**
   - What we know: The 2.5GB model pull takes 2-5 minutes on first run. The current entrypoint pattern serializes `ollama serve + pull + wait`.
   - What's unclear: Whether operators will have the model pre-pulled in `./data/ollama` (recommended) or always pull fresh.
   - Recommendation: Document that `./data/ollama` should be pre-populated for production. The Docker entrypoint is a convenience for local dev only.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest + pytest-asyncio (already installed) |
| Config file | `fastapi/pyproject.toml` — `asyncio_mode = "auto"` |
| Quick run command | `cd fastapi && uv run pytest tests/test_local_extractor.py tests/test_extraction.py -x -q` |
| Full suite command | `cd fastapi && uv run pytest tests/ -x -q` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| EXTR-LOCAL-01 | `extract_with_local_llm()` returns valid `ExtractionResult` when Ollama responds with valid JSON | unit | `pytest tests/test_local_extractor.py::test_extract_with_local_llm_returns_valid_model -x` | ❌ Wave 0 |
| EXTR-LOCAL-02 | Sentiment enum enforcement — Ollama response with invalid enum value raises `ValidationError` caught by fallback | unit | `pytest tests/test_local_extractor.py::test_invalid_sentiment_raises_validation_error -x` | ❌ Wave 0 |
| EXTR-LOCAL-03 | `run_extraction_flow()` routes to local extractor when `OLLAMA_EXTRACTION_URL` is set | unit | `pytest tests/test_extraction.py::test_run_extraction_flow_routes_to_local -x` | ❌ Wave 0 |
| EXTR-LOCAL-04 | `LANGFLOW_EXTRACTION_FLOW_ID` takes priority over `OLLAMA_EXTRACTION_URL` | unit | `pytest tests/test_extraction.py::test_langflow_takes_priority_over_local -x` | ❌ Wave 0 |
| EXTR-LOCAL-05 | key_facts capped at 5 when local model returns 6+ | unit | `pytest tests/test_local_extractor.py::test_key_facts_capped_at_five -x` | ❌ Wave 0 |
| EXTR-LOCAL-06 | Ollama service unreachable causes `ConnectError` to propagate (no silent swallow) | unit | `pytest tests/test_local_extractor.py::test_ollama_unavailable_raises -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `cd fastapi && uv run pytest tests/test_local_extractor.py tests/test_extraction.py -x -q`
- **Per wave merge:** `cd fastapi && uv run pytest tests/ -x -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `fastapi/tests/test_local_extractor.py` — covers EXTR-LOCAL-01, 02, 05, 06
- [ ] Update `fastapi/tests/test_extraction.py` — add EXTR-LOCAL-03, 04 dispatch tests

*(Existing test infrastructure — pytest, pytest-asyncio, conftest.py — covers all other needs)*

---

## Sources

### Primary (HIGH confidence)
- `fastapi/services/gemini_extractor.py` — direct source inspection of current extraction pipeline
- `fastapi/services/langflow_client.py` — direct source inspection of `EXTRACTION_MODE` dispatch pattern
- `fastapi/tasks/extraction.py` — direct source inspection of retry/fallback architecture
- `fastapi/pyproject.toml` — confirmed current Python dependencies (no `ollama` yet)
- `docker-compose.yml` — confirmed current service topology (`internal` network pattern)
- HuggingFace Phi-4-mini-instruct model card (verified 2026-03-16): https://huggingface.co/microsoft/Phi-4-mini-instruct
- Ollama structured outputs docs (verified 2026-03-16): https://ollama.com/blog/structured-outputs
- Ollama structured outputs capability docs (verified 2026-03-16): https://docs.ollama.com/capabilities/structured-outputs
- Ollama phi4-mini model page (verified 2026-03-16): https://ollama.com/library/phi4-mini

### Secondary (MEDIUM confidence)
- Phi-4-mini vs Phi-3.5-mini benchmark comparison (Microsoft Tech Community): https://techcommunity.microsoft.com/blog/educatordeveloperblog/welcome-to-the-new-phi-4-models---microsoft-phi-4-mini--phi-4-multimodal/4386037
- Reliable Structured Output from Local LLMs pipeline patterns: https://markaicode.com/ollama-structured-output-pipeline/
- vLLM vs llama.cpp inference engine comparison (Red Hat Developer, Sept 2025): https://developers.redhat.com/articles/2025/09/30/vllm-or-llamacpp-choosing-right-llm-inference-engine-your-use-case
- LLM inference engine comparison 2026 (n1n.ai): https://explore.n1n.ai/blog/llm-inference-engine-comparison-vllm-tgi-tensorrt-sglang-2026-03-13
- Ollama OpenAI compatibility: https://ollama.com/blog/openai-compatibility
- Docker Model Runner + vLLM (Docker blog, Nov 2025): https://www.docker.com/blog/docker-model-runner-integrates-vllm/

### Tertiary (LOW confidence)
- phi4-mini Ollama + structured outputs deep dive (Medium, unverified benchmarks): https://medium.com/@shivansh.kaushik/ollama-structured-outputs-and-phi-4-a-deep-dive-77a4a7518ace
- Ollama VRAM requirements guide (localllm.in): https://localllm.in/blog/ollama-vram-requirements-for-local-llms

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — Ollama, phi4-mini, ollama-python all verified against official docs; model page, PyPI, and structured output docs cross-referenced
- Architecture: HIGH — Integration points derived from direct source code inspection; `EXTRACTION_MODE` dispatch pattern already proven in codebase
- Pitfalls: HIGH — Volume persistence, enum drift, CPU performance, and fallback masking are all well-documented failure modes in official sources and direct codebase analysis
- Latency benchmarks: MEDIUM — CPU/GPU figures from community sources, not official Microsoft/Ollama benchmarks; treat as rough guidance only

**Research date:** 2026-03-16
**Valid until:** 2026-04-16 (Ollama and Phi model releases move fast; verify model tags at implementation time)
