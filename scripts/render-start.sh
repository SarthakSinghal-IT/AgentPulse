#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
export AGENTPULSE_HOSTED=1
: "${RENDER_EXTERNAL_HOSTNAME:?Render public hostname is required}"
: "${AGENTPULSE_PASSWORD:?Hosted password is required}"
: "${AGENTPULSE_PROVIDER:?Set AGENTPULSE_PROVIDER}"
test -s frontend/dist/index.html
exec python -m uvicorn backend.agentpulse.main:app --host 0.0.0.0 --port "${PORT:-10000}" --workers 1 --proxy-headers --no-access-log
