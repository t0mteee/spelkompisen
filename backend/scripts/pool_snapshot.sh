#!/bin/bash
# Kort bakgrundstick: poolspel + live-radar. Pool-CLI:n gör basvarv var
# 30:e minut och varje tick när närmaste spelstopp är inom två timmar.
# Live-radarn samlar alltid pågående matcher men påverkar inga tips.
#
# OBS: `live-tick` FÖRTÄTAR SIG SJÄLV inom jobbet (två varv, 0 s och 120 s,
# budget 180 s), så radarn uppdateras varannan minut utan att launchd-intervallet
# ändras. Den slutar direkt om ingen livematch har chansdata. Poolvarvet och
# Pinnacle förtätas INTE: bulk-endpointen är CDN-cachad 905 s, så tätare anrop
# returnerar exakt samma objekt.
#
# Exitkoden (2026-11-30): live-tick körs alltid, även när pool-tick fallerar,
# och jobbet avslutar med första felkoden så att launchd och vakten ser felet.
set -uo pipefail

BACKEND_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PY="$BACKEND_DIR/.venv/bin/python"
LOG="$BACKEND_DIR/data/pool-snapshot.log"
mkdir -p "$BACKEND_DIR/data"

cd "$BACKEND_DIR" || exit 1
TS="$(date '+%Y-%m-%d %H:%M:%S')"
POOL_OUT="$("$PY" -B cli.py pool-tick 2>&1)"
POOL_RC=$?
LIVE_OUT="$("$PY" -B cli.py live-tick 2>&1)"
LIVE_RC=$?
{
  echo "[$TS] pool+live-tick:"
  printf '%s\n' "$POOL_OUT" | sed 's/^/  /'
  if [ "$POOL_RC" -ne 0 ]; then echo "  POOL FEL (exit $POOL_RC)"; fi
  printf '%s\n' "$LIVE_OUT" | sed 's/^/  /'
  if [ "$LIVE_RC" -ne 0 ]; then echo "  LIVE FEL (exit $LIVE_RC)"; fi
} >> "$LOG"
if [ "$POOL_RC" -ne 0 ]; then exit "$POOL_RC"; fi
exit "$LIVE_RC"
