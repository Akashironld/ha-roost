#!/bin/sh
# What GitHub CI checks, locally: lint, types, the tests (pure and inside Home Assistant), the card, hassfest (in
# docker) and the closed-loop simulation against its baseline.
#   tools/ci_local.sh            everything
#   tools/ci_local.sh quick      without hassfest and the simulation
# Environment:
#   ROOST_VENV       a virtualenv with requirements_test.txt (default: .venv in the repository)
#   ROOST_JOBS       how many tests side by side (default: the number of cores)
#   ROOST_HASSFEST   a command that runs hassfest without docker
#   ROOST_DOCKER_CT  run hassfest's docker inside this Proxmox container (pct) instead of the local docker
set -e
cd "$(dirname "$0")/.."
V=${ROOST_VENV:-.venv}/bin
# the slow parts side by side, but never more processes than cores: this also runs on hosts that do other work
J=${ROOST_JOBS:-$(nproc 2>/dev/null || echo 2)}
XDIST=$($V/python -c "import xdist" 2>/dev/null && echo "-n $J --dist worksteal" || true)
t0=$(date +%s); took() { t1=$(date +%s); echo "-- $1 $((t1 - t0)) s"; t0=$t1; }
MYPY_MAX=0              # the type checker finds nothing; keep it so
echo "== ruff";   $V/ruff check custom_components tools/sim --select F,E9,B,I001
echo "== mypy";   n=$($V/mypy custom_components/roost --ignore-missing-imports --no-error-summary 2>&1 | grep -c ": error:" || true)
echo "$n findings (max $MYPY_MAX)"; [ "$n" -le "$MYPY_MAX" ]; took lint
echo "== pure tests"; ls tests/test_*.py | xargs -P "$J" -I{} sh -c 'o=$(python3 "$1" 2>&1); r=$?; echo "$o" | tail -1; exit $r' _ {}; took pure
echo "== pytest";  $V/python -m pytest -q -p no:cacheprovider -p no:logging $XDIST tests 2>/dev/null | tail -1; took pytest
echo "== card";    node --check custom_components/roost/frontend/roost-card.js && node --test tests/frontend_savings.test.mjs tests/frontend_card.test.mjs tests/frontend_new_card.test.mjs 2>&1 | grep -E "^# (pass|fail)"
[ "$1" = quick ] && exit 0
took card
echo "== hassfest"
if [ -n "$ROOST_HASSFEST" ]; then
  $ROOST_HASSFEST 2>&1 | tail -2
elif [ -n "$ROOST_DOCKER_CT" ]; then
  tar czf /tmp/roost-hassfest.tgz custom_components hacs.json
  pct push "$ROOST_DOCKER_CT" /tmp/roost-hassfest.tgz /tmp/roost-hassfest.tgz && rm /tmp/roost-hassfest.tgz
  pct exec "$ROOST_DOCKER_CT" -- sh -c 'rm -rf /tmp/hassfest && mkdir -p /tmp/hassfest && tar xzf /tmp/roost-hassfest.tgz -C /tmp/hassfest &&
    docker run --rm -v /tmp/hassfest:/github/workspace ghcr.io/home-assistant/hassfest 2>&1 | tail -2; rm -rf /tmp/hassfest /tmp/roost-hassfest.tgz'
else
  docker run --rm -v "$PWD":/github/workspace ghcr.io/home-assistant/hassfest 2>&1 | tail -2
fi
took hassfest
echo "== simulation"; rc=0; $V/python tools/sim/regress.py || rc=$?; took simulation; exit $rc
