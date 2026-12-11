#!/bin/bash
# BASIC2C webterminal starten (Linux/Mac). Extra argumenten gaan naar wang_web.py, bv. --poort 8443 --cert ... --sleutel ...
HIER="$(cd "$(dirname "$0")" && pwd)"
PY="$HIER/../RUNTIME/python/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
cd "$HIER" && exec "$PY" wang_web.py "$@"
