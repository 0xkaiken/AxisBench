#!/bin/sh
set -eu

export MATERIALSCOPE_API_URL="${MATERIALSCOPE_API_URL:-http://127.0.0.1:${PORT:-8050}}"

# MATERIALSCOPE_HOME defaults to the in-image directory only outside
# production (stateless/demo runs). In production the operator must provide
# an explicitly configured durable mount — a directory baked into the image
# is ephemeral, so defaulting it here would defeat the startup contract in
# backend/persistence.py.
case "${MATERIALSCOPE_ENV:-}" in
    prod|production) : ;;
    *) export MATERIALSCOPE_HOME="${MATERIALSCOPE_HOME:-/data/materialscope}" ;;
esac

exec python -m dash_app.server --host 0.0.0.0 --port "${PORT:-8050}"
