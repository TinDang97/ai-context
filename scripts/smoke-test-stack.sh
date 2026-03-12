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

# Parse docker compose ps output — each line after header has service status
ALL_HEALTHY=true
while IFS= read -r line; do
    # Skip header line
    [[ "$line" == NAME* ]] && continue
    [[ -z "$line" ]] && continue

    SERVICE=$(echo "$line" | awk '{print $1}')
    STATUS=$(echo "$line" | awk '{print $4}')
    HEALTH=$(echo "$line" | awk '{print $5}')

    if [[ "$STATUS" == "running" ]] && [[ "$HEALTH" == "healthy" ]]; then
        echo "  PASS: $SERVICE — running (healthy)"
        PASS=$((PASS + 1))
    elif [[ "$STATUS" == "running" ]] && [[ -z "$HEALTH" ]]; then
        # Service running without healthcheck defined
        echo "  PASS: $SERVICE — running (no healthcheck)"
        PASS=$((PASS + 1))
    else
        echo "  FAIL: $SERVICE — status=$STATUS health=$HEALTH"
        FAIL=$((FAIL + 1))
        FAILURES+=("Service $SERVICE not healthy (status=$STATUS health=$HEALTH)")
        ALL_HEALTHY=false
    fi
done < <(docker compose ps 2>/dev/null)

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

LANGFLOW_INTERNAL_STATUS=$(docker compose exec fastapi curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 http://langflow:7860/health 2>/dev/null || echo "000")

if [[ "$LANGFLOW_INTERNAL_STATUS" == "200" ]]; then
    pass "Langflow /health returned HTTP $LANGFLOW_INTERNAL_STATUS from inside Docker network"
else
    fail "Langflow /health returned HTTP $LANGFLOW_INTERNAL_STATUS from inside Docker network (expected 200)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# Check 4: Langflow API key enforcement — unauthenticated request blocked
# ─────────────────────────────────────────────────────────────────────────────
section "Check 4: Langflow API key enforcement (unauthenticated /api/v1/flows blocked)"

LANGFLOW_UNAUTH_STATUS=$(docker compose exec fastapi curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 http://langflow:7860/api/v1/flows 2>/dev/null || echo "000")

if [[ "$LANGFLOW_UNAUTH_STATUS" == "401" ]] || [[ "$LANGFLOW_UNAUTH_STATUS" == "403" ]]; then
    pass "Langflow /api/v1/flows returned HTTP $LANGFLOW_UNAUTH_STATUS without API key (unauthenticated access blocked)"
else
    fail "Langflow /api/v1/flows returned HTTP $LANGFLOW_UNAUTH_STATUS without API key (expected 401 or 403)"
fi

# ─────────────────────────────────────────────────────────────────────────────
# Check 5: FastAPI health via Nginx
# ─────────────────────────────────────────────────────────────────────────────
section "Check 5: FastAPI health via Nginx (GET http://localhost/api/health)"

FASTAPI_STATUS=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 http://localhost/api/health 2>/dev/null || echo "000")

if [[ "$FASTAPI_STATUS" == "200" ]]; then
    pass "FastAPI /api/health returned HTTP $FASTAPI_STATUS via Nginx"
else
    fail "FastAPI /api/health returned HTTP $FASTAPI_STATUS via Nginx (expected 200)"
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
