#!/usr/bin/env bash
# Runs every scenario test with fake FACEIT/Discord data. No network, no real tokens needed.
cd "$(dirname "$0")/.." || exit 1
PY=${PY:-.venv/bin/python}; [ -x "$PY" ] || PY=python3
fail=0
for t in tests/test_*.py; do
  if out=$("$PY" -I "$t" 2>&1); then echo "OK   $t"; else echo "FAIL $t"; echo "$out" | tail -5; fail=1; fi
done
exit $fail
