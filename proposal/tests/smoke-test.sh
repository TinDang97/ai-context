#!/usr/bin/env bash
# Smoke test for proposal scaffold artifacts
# Exit 0 if all checks pass, exit 1 with details on first failure

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PROPOSAL_DIR="$REPO_ROOT/proposal"

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

pass() {
  echo "PASS: $1"
}

# Check proposal/proposal.md exists
if [ ! -f "$PROPOSAL_DIR/proposal.md" ]; then
  fail "proposal/proposal.md does not exist"
fi
pass "proposal/proposal.md exists"

# Check proposal/diagrams/ has at least 3 .mmd files
MMD_COUNT=$(find "$PROPOSAL_DIR/diagrams" -name "*.mmd" 2>/dev/null | wc -l | tr -d ' ')
if [ "$MMD_COUNT" -lt 3 ]; then
  fail "proposal/diagrams/ has $MMD_COUNT .mmd files (need >= 3)"
fi
pass "proposal/diagrams/ has $MMD_COUNT .mmd files"

# Check marp is in PATH
if ! which marp > /dev/null 2>&1; then
  fail "marp is not in PATH"
fi
pass "marp is in PATH: $(which marp)"

# Check mmdc is in PATH
if ! which mmdc > /dev/null 2>&1; then
  fail "mmdc is not in PATH"
fi
pass "mmdc is in PATH: $(which mmdc)"

# Verify proposal.md contains "marp: true" in front matter
if ! grep -q "marp: true" "$PROPOSAL_DIR/proposal.md"; then
  fail "proposal.md does not contain 'marp: true' in front matter"
fi
pass "proposal.md contains 'marp: true'"

# Verify proposal.md has correct slide count (>= 24 --- separators after front matter)
SEPARATOR_COUNT=$(grep -c "^---$" "$PROPOSAL_DIR/proposal.md")
# The front matter uses 2 --- delimiters; remaining are slide separators
# 24 slides require at least 23 slide separators + 2 front matter = 25 total
if [ "$SEPARATOR_COUNT" -lt 24 ]; then
  fail "proposal.md has $SEPARATOR_COUNT '---' separators (expected >= 24)"
fi
pass "proposal.md has $SEPARATOR_COUNT '---' separators (>= 24)"

# Verify all three audience sections present
if ! grep -q "For Business" "$PROPOSAL_DIR/proposal.md"; then
  fail "proposal.md missing 'For Business' section divider"
fi
pass "proposal.md contains 'For Business' section"

if ! grep -q "For Technical" "$PROPOSAL_DIR/proposal.md"; then
  fail "proposal.md missing 'For Technical' section divider"
fi
pass "proposal.md contains 'For Technical' section"

if ! grep -q "Implementation Roadmap" "$PROPOSAL_DIR/proposal.md"; then
  fail "proposal.md missing 'Implementation Roadmap' section divider"
fi
pass "proposal.md contains 'Implementation Roadmap' section"

echo ""
echo "All smoke tests passed."
