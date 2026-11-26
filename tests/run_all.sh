#!/usr/bin/env bash
# Run every NADHIR test. Each test file gets its own throwaway database (tests/_env.py).
#   bash tests/run_all.sh                 (uses dashboard/backend/.venv if it exists)
set -uo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-$(cd ../dashboard/backend && pwd)/.venv/bin/python}"
[ -x "$PY" ] || PY=python3
failed=0
for t in test_isolation test_alert_flow test_features test_outbox; do
  echo "== $t"
  "$PY" -W ignore -m unittest "$t" 2>&1 | grep -vE "^\[telegram\]|RuntimeWarning|127\.0\.0\.1 - -"
  [ "${PIPESTATUS[0]}" = 0 ] || { echo "   ✗ $t FAILED"; failed=1; }
done
echo "== translations"
"$PY" check_translations.py || failed=1
echo
[ $failed = 0 ] && echo "ALL TESTS PASSED" || echo "SOME TESTS FAILED"
exit $failed
