#!/usr/bin/env bash
cd "$(dirname "$0")"
if [ -f "server.pid" ]; then
  PID="$(cat server.pid)"
  kill "$PID" 2>/dev/null || true
  rm -f server.pid
  echo "Stopped server (PID $PID)."
else
  pkill -f "python3 run.py" 2>/dev/null || true
  echo "Stop signal sent."
fi
