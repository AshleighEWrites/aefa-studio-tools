#!/bin/bash
# Runs every tool's tests. Needs Python with pytest (see requirements.txt), Node.js and ffmpeg.
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
# Use the local .venv if there is one, unless PYTHON is set.
if [ -z "${PYTHON:-}" ] && [ -x "$ROOT/.venv/bin/python" ]; then PYTHON="$ROOT/.venv/bin/python"; fi
PY="${PYTHON:-python3}"
status=0
"$PY" -c "import pytest" 2>/dev/null || { echo "pytest is missing. Run: pip install -r requirements.txt"; exit 1; }
command -v node >/dev/null || { echo "Node.js is missing. It is needed for the code-sender tests."; exit 1; }
for tool in living-canvas email-checker funnel-tracker; do
  echo "== $tool"
  (cd "$tool" && "$PY" -m pytest -q -p no:cacheprovider) || status=1
done
echo "== code-sender"
(cd code-sender && node tests/test-send-queue.js) || status=1
if [ "$status" -eq 0 ]; then echo "ALL TESTS PASSED"; else echo "SOME TESTS FAILED"; fi
exit "$status"
