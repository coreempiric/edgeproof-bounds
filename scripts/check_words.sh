#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
GLOBS=( --glob '!build/**' --glob '!build-*/**' --glob '!fw-out/**'
        --glob '!docs/media/**' --glob '!.git/**'
        --glob '!**/__pycache__/**' --glob '!model/artifacts/**'
        --glob '!src/model_data.c' --glob '!scripts/check_words.sh'
        --glob '!*.log' )
hits="$(rg -n -i "${GLOBS[@]}"   -e '\btrojan\b' -e '\bvexa\b' -e '\blamp\b' -e '\bswift\b'   -e 'optivenn' -e '\bsigna\b' -e 'swiftsc'   -e 'demo-a' -e 'demo-b' || true)"
if [[ -n "$hits" ]]; then
  echo "$hits"
  echo "ERROR: forbidden token found" >&2
  exit 1
fi
# Banned claim words. This script is excluded above.
claims="$(rg -n -i "${GLOBS[@]}"   -e '\bcertified\b' -e '\bvalidated\b' -e '\bcompliant\b' -e '\bguaranteed\b'   -e 'formally verified' || true)"
if [[ -n "$claims" ]]; then
  echo "$claims"
  echo "ERROR: banned claim wording found" >&2
  exit 1
fi
echo "word check passed"
