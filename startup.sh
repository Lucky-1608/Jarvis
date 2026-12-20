#!/bin/bash
set -euo pipefail

echo "Starting Jarvis OS container initialization..."

# 1. Use preinstalled Node.js when available (avoids unverified runtime binary downloads)
if ! command -v node >/dev/null 2>&1; then
    NODE_VERSION="v20.15.1"
    NODE_DIST="node-${NODE_VERSION}-linux-x64"
    if [ ! -f "/tmp/node-bin/bin/npm" ]; then
        echo "Node.js not preinstalled; downloading ${NODE_VERSION}..."
        rm -rf /tmp/node-bin
        curl -fsSLO "https://nodejs.org/dist/${NODE_VERSION}/${NODE_DIST}.tar.xz"
        tar -xf "${NODE_DIST}.tar.xz"
        mkdir -p /tmp/node-bin
        cp -r "${NODE_DIST}"/* /tmp/node-bin/
        rm -rf "${NODE_DIST}" "${NODE_DIST}.tar.xz"
    fi
    export PATH="/tmp/node-bin/bin:${PATH}"
fi

echo "Node version: $(node -v)"
echo "NPM version: $(npm -v)"

# 2. Install optional bridge dependencies only when bridges are explicitly enabled
if [ "${JARVIS_ENABLE_BRIDGES:-false}" = "true" ] && [ -d "jarvis/whatsapp-bridge" ]; then
    echo "Setting up WhatsApp bridge dependencies..."
    CACHE_ROOT="${JARVIS_BRIDGE_CACHE_DIR:-/tmp/jarvis_bridge_cache}"
    mkdir -p "${CACHE_ROOT}/whatsapp" "${CACHE_ROOT}/telegram"

    cd jarvis/whatsapp-bridge
    if ! cmp -s package.json "${CACHE_ROOT}/whatsapp/package.json" 2>/dev/null; then
        cp package.json "${CACHE_ROOT}/whatsapp/"
        [ -f package-lock.json ] && cp package-lock.json "${CACHE_ROOT}/whatsapp/"
        npm install --prefix "${CACHE_ROOT}/whatsapp" --no-audit --no-fund
    fi
    rm -rf node_modules
    ln -s "${CACHE_ROOT}/whatsapp/node_modules" node_modules
    cd ../..

    if [ -d "jarvis/telegram-bridge" ]; then
        cd jarvis/telegram-bridge
        if ! cmp -s package.json "${CACHE_ROOT}/telegram/package.json" 2>/dev/null; then
            cp package.json "${CACHE_ROOT}/telegram/"
            [ -f package-lock.json ] && cp package-lock.json "${CACHE_ROOT}/telegram/"
            npm install --prefix "${CACHE_ROOT}/telegram" --no-audit --no-fund
        fi
        rm -rf node_modules
        ln -s "${CACHE_ROOT}/telegram/node_modules" node_modules
        cd ../..
    fi
fi

# 3. Validate required security secrets before binding beyond loopback
PORT="${PORT:-8000}"
BIND_HOST="${JARVIS_HOST:-0.0.0.0}"
if [ "$BIND_HOST" != "127.0.0.1" ] && [ "$BIND_HOST" != "localhost" ] && [ "$BIND_HOST" != "::1" ]; then
    SECRET_VAL="${JARVIS_SECRET_KEY:-}"
    if [ -z "$SECRET_VAL" ] \
        || [ "$SECRET_VAL" = "replace-with-a-long-random-secret" ] \
        || [ "$SECRET_VAL" = "change-this-to-a-random-secret" ] \
        || [ "$SECRET_VAL" = "JARVIS_DEV_KEY" ]; then
        echo "ERROR: JARVIS_SECRET_KEY must be a unique non-placeholder secret when binding beyond loopback." >&2
        exit 1
    fi
    export JARVIS_REQUIRE_AUTH=true
fi
export JARVIS_BIND_HOST="$BIND_HOST"

# Prevent Azure Monitor autoinstrumentation shadowing opentelemetry-api
if [ -n "${PYTHONPATH:-}" ]; then
    PYTHONPATH=$(printf '%s\n' "$PYTHONPATH" | tr ':' '\n' | grep -v '^/agents/python' | paste -sd ':' -)
    export PYTHONPATH
fi

echo "Starting Jarvis OS FastAPI Backend on ${BIND_HOST}:${PORT}..."
exec python -m uvicorn jarvis.server.app:app --host "$BIND_HOST" --port "$PORT" --ws-max-size 16777216 --no-proxy-headers
