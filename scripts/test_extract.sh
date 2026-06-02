#!/usr/bin/env bash
# Test POST /extract against sample files and error cases.
# Usage:
#   ./scripts/test_extract.sh
#   BASE_URL=http://127.0.0.1:8000 ./scripts/test_extract.sh
#
# Start the server first:
#   uvicorn app.main:app --reload

set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SAMPLE="$ROOT/sample_data"

pretty() {
  if command -v jq >/dev/null 2>&1; then
    jq .
  else
    python -m json.tool
  fi
}

run() {
  local name="$1"
  local file="$2"
  local expect="${3:-200}"
  echo ""
  echo "========== $name (expect HTTP $expect) =========="
  http_code=$(curl -s -w "%{http_code}" -o /tmp/extract_response.json \
    -X POST "$BASE_URL/extract" \
    -F "file=@$file")
  echo "HTTP $http_code"
  if [ -f /tmp/extract_response.json ] && [ -s /tmp/extract_response.json ]; then
    cat /tmp/extract_response.json | pretty
  fi
  if [ "$http_code" != "$expect" ]; then
    echo "FAILED: expected $expect got $http_code" >&2
    exit 1
  fi
}

run_error() {
  local name="$1"
  local filename="$2"
  local body="$3"
  local expect="${4:-422}"
  echo ""
  echo "========== $name (expect HTTP $expect) =========="
  http_code=$(curl -s -w "%{http_code}" -o /tmp/extract_response.json \
    -X POST "$BASE_URL/extract" \
    -F "file=@-;filename=$filename" <<< "$body")
  echo "HTTP $http_code"
  if [ -f /tmp/extract_response.json ] && [ -s /tmp/extract_response.json ]; then
    cat /tmp/extract_response.json | pretty
  fi
  if [ "$http_code" != "$expect" ]; then
    echo "FAILED: expected $expect got $http_code" >&2
    exit 1
  fi
}

echo "Health check..."
curl -s "$BASE_URL/health" | pretty

run "easy.csv" "$SAMPLE/easy.csv" 200
run "hard.csv" "$SAMPLE/hard.csv" 200
run "medium.xlsx" "$SAMPLE/medium.xlsx" 200

run_error "empty file" "empty.csv" "" 422
run_error "unsupported format" "fleet.txt" "hello" 422

echo ""
echo "All curl tests passed."
