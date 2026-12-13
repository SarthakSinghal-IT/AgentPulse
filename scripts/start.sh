#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi
if [ -z "${AGENTPULSE_PYTHON:-}" ]; then
  if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
  fi
  AGENTPULSE_PYTHON=.venv/bin/python
fi
if ! "$AGENTPULSE_PYTHON" -c 'import fastapi, uvicorn, websockets, httpx' 2>/dev/null; then
  "$AGENTPULSE_PYTHON" -m pip install -r backend/requirements.txt
fi
if [ ! -x frontend/node_modules/.bin/vite ]; then
  npm --prefix frontend ci
fi
npm --prefix frontend run build
exec "$AGENTPULSE_PYTHON" -m uvicorn backend.agentpulse.main:app --host 127.0.0.1 --port "${AGENTPULSE_PORT:-8000}"
