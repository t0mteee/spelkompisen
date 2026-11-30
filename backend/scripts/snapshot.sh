#!/bin/bash
# Wrapper som launchd startar på :00/:30. `cli.py smart` äger Oddset:
# fullt varv och därefter lätta 4-minutersvarv nära avspark, max ~25 min.
# Poolspelen har ett separat, kort 5-minutersjobb (`pool_snapshot.sh`) så att
# tung Oddset-insamling aldrig skapar luckor runt T−20m.
#
# Exitkoden FÖLJER cli.py (2026-11-30): `|| echo FEL` svalde den förut, så
# launchd och vakten (`jobb_exit`) såg alltid 0 även när varvet kraschade.
set -uo pipefail

BACKEND_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PY="$BACKEND_DIR/.venv/bin/python"
LOG="$BACKEND_DIR/data/snapshot.log"
mkdir -p "$BACKEND_DIR/data"

cd "$BACKEND_DIR" || exit 1
TS="$(date '+%Y-%m-%d %H:%M:%S')"
OUT="$("$PY" cli.py smart 2>&1)"
RC=$?
{
  echo "[$TS] oddset-smart:"
  printf '%s\n' "$OUT" | sed 's/^/  /'
  if [ "$RC" -ne 0 ]; then echo "  FEL (exit $RC)"; fi
} >> "$LOG"
exit "$RC"
