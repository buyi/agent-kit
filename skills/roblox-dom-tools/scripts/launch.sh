#!/bin/sh
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
RUNTIME=${RBX_DOM_RUNTIME:-"$HOME/.local/share/roblox-dom-tools"}
if [ ! -x "$RUNTIME/.venv/bin/python" ]; then
    echo "roblox-dom-tools runtime missing; run scripts/bootstrap.py" >&2
    exit 1
fi
exec "$RUNTIME/.venv/bin/python" "$SCRIPT_DIR/mcp_server.py"
