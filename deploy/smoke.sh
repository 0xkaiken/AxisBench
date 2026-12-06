#!/usr/bin/env bash
# Production smoke test for a running AxisBench server.
# Usage: deploy/smoke.sh <base-url>   (e.g. http://127.0.0.1:8050)
# Used by CI (docker job) to verify a built container image.
set -uo pipefail

BASE="${1:?usage: smoke.sh <base-url>}"
fail=0

check() {
    local path="$1" want_code="$2" want_location="${3:-}"
    local out code location
    out=$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' --max-time 20 "$BASE$path")
    code="${out%% *}"
    location="${out#* }"
    if [ "$code" != "$want_code" ]; then
        echo "FAIL $path -> $code (want $want_code)"
        fail=1
    elif [ -n "$want_location" ] && [[ "$location" != *"$want_location"* ]]; then
        echo "FAIL $path -> $location (want *$want_location*)"
        fail=1
    else
        echo "ok   $path -> $code"
    fi
}

check /health 200
check / 307 /app/
check /app/ 303 /auth/login
check /auth/login 303 https://accounts.google.com/
check /workspace/state 401

# Every modality must have searchable hosted reference candidates; an empty
# catalog would leave every user without library matches. Enforced only where
# a library is deployed (SMOKE_REQUIRE_LIBRARY=1, set by autodeploy); CI images
# ship without one and only report the counts.
if curl -s --max-time 20 "$BASE/health" | python3 -c '
import json, sys
counts = json.load(sys.stdin).get("reference_library") or {}
missing = [m for m in ("FTIR", "RAMAN", "XRD") if int(counts.get(m) or 0) <= 0]
print("     " + " ".join("%s=%s" % (m, counts.get(m, 0)) for m in ("FTIR", "RAMAN", "XRD")), "providers=%s" % counts.get("providers", 0))
sys.exit(1 if missing else 0)
'; then
    echo "ok   reference library"
elif [ "${SMOKE_REQUIRE_LIBRARY:-0}" = 1 ]; then
    echo "FAIL reference library empty for at least one modality"
    fail=1
else
    echo "skip reference library not required here (SMOKE_REQUIRE_LIBRARY unset)"
fi

if curl -s -D - -o /dev/null --max-time 20 "$BASE/health" | grep -qi '^strict-transport-security:'; then
    echo "ok   HSTS header"
else
    echo "FAIL HSTS header missing"
    fail=1
fi

exit "$fail"
