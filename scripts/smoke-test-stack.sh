#!/usr/bin/env bash
# smoke-test-stack.sh — Full stack smoke test for ai-context
#
# Prerequisites:
#   - Docker Compose stack must be running: make up
#   - Wait for all services to become healthy before running this script
#   - Run from the project root directory: ./scripts/smoke-test-stack.sh
#
# Exit codes:
#   0 — all checks passed
#   1 — one or more checks failed

set -euo pipefail

PASS=0
FAIL=0
FAILURES=()

pass() {
    echo "  PASS: $1"
    PASS=$((PASS + 1))
}

fail() {
    echo "  FAIL: $1"
    FAIL=$((FAIL + 1))
    FAILURES+=("$1")
}

section() {
    echo ""
    echo "=== $1 ==="
}

# ─────────────────────────────────────────────────────────────────────────────
# Check 1: All services healthy
# ─────────────────────────────────────────────────────────────────────────────
section "Check 1: All services healthy"

SERVICES=("chatwoot" "chatwoot-sidekiq" "aictx" "langflow" "nginx" "postgres" "redis" "dashboard")
for svc in "${SERVICES[@]}"; do
    CONTAINER="ai-context-${svc}-1"
    HEALTH=$(docker inspect "$CONTAINER" --format='{{.State.Health.Status}}' 2>/dev/null || echo "missing")

    if [[ "$HEALTH" == "healthy" ]]; then
        pass "$CONTAINER — healthy"
    else
        fail "$CONTAINER — $HEALTH"
    fi
done

# ─────────────────────────────────────────────────────────────────────────────
# Check 2: Langflow port isolation — NOT reachable from host
# ─────────────────────────────────────────────────────────────────────────────
section "Check 2: Langflow port isolation (host cannot reach port 7860)"

if curl -s --connect-timeout 3 http://localhost:7860 >/dev/null 2>&1; then
    fail "Langflow port 7860 is reachable from host — port isolation BROKEN"
else
    pass "Langflow port 7860 is NOT reachable from host (connection refused as expected)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# Check 3: Langflow internal reachability — FastAPI can reach Langflow
# ─────────────────────────────────────────────────────────────────────────────
section "Check 3: Langflow internal reachability (FastAPI -> Langflow /health)"

LANGFLOW_INTERNAL_STATUS=$(docker compose exec aictx curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 http://langflow:7860/health 2>/dev/null || echo "000")

if [[ "$LANGFLOW_INTERNAL_STATUS" == "200" ]]; then
    pass "Langflow /health returned HTTP $LANGFLOW_INTERNAL_STATUS from inside Docker network"
else
    fail "Langflow /health returned HTTP $LANGFLOW_INTERNAL_STATUS from inside Docker network (expected 200)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# Check 4: Langflow login enforcement — unauthenticated API request blocked
# ─────────────────────────────────────────────────────────────────────────────
section "Check 4: Langflow login enforcement (unauthenticated /api/v1/flows blocked)"

LANGFLOW_UNAUTH_STATUS=$(docker compose exec aictx curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 http://langflow:7860/api/v1/flows 2>/dev/null || echo "000")

# With AUTO_LOGIN=False, Langflow returns 401, 403, or may redirect (3xx).
# Any non-200 response means unauthenticated access is blocked.
if [[ "$LANGFLOW_UNAUTH_STATUS" != "200" ]] && [[ "$LANGFLOW_UNAUTH_STATUS" != "000" ]]; then
    pass "Langflow /api/v1/flows returned HTTP $LANGFLOW_UNAUTH_STATUS without auth (access blocked)"
else
    fail "Langflow /api/v1/flows returned HTTP $LANGFLOW_UNAUTH_STATUS without auth (expected non-200)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# Check 5: FastAPI health via Nginx
# ─────────────────────────────────────────────────────────────────────────────
section "Check 5: FastAPI health via Nginx (GET http://localhost/health)"

FASTAPI_STATUS=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 http://localhost/health 2>/dev/null || echo "000")

if [[ "$FASTAPI_STATUS" == "200" ]]; then
    pass "FastAPI /health returned HTTP $FASTAPI_STATUS via Nginx"
else
    fail "FastAPI /health returned HTTP $FASTAPI_STATUS via Nginx (expected 200)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# Check 6: Chatwoot reachable via Nginx
# ─────────────────────────────────────────────────────────────────────────────
section "Check 6: Chatwoot reachable via Nginx (GET http://localhost/)"

CHATWOOT_STATUS=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 http://localhost/ 2>/dev/null || echo "000")

if [[ "$CHATWOOT_STATUS" == "200" ]] || [[ "$CHATWOOT_STATUS" == "302" ]]; then
    pass "Chatwoot / returned HTTP $CHATWOOT_STATUS via Nginx (200 or 302 redirect accepted)"
else
    fail "Chatwoot / returned HTTP $CHATWOOT_STATUS via Nginx (expected 200 or 302)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# Summary
# ─────────────────────────────────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════"
echo "  Smoke Test Results: $PASS passed, $FAIL failed"
echo "══════════════════════════════════════════════════════"

if [[ ${#FAILURES[@]} -gt 0 ]]; then
    echo ""
    echo "Failed checks:"
    for f in "${FAILURES[@]}"; do
        echo "  - $f"
    done
    echo ""
    exit 1
fi

echo ""
echo "All smoke tests passed."
exit 0
