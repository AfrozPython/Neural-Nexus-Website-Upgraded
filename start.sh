#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

if [ -f "server.pid" ] && kill -0 "$(cat server.pid)" 2>/dev/null; then
  echo "Server is already running (PID $(cat server.pid))."
  exit 0
fi

nohup python3 run.py > server.log 2>&1 &
echo $! > server.pid
echo "Neural Nexus AI Institute started on http://127.0.0.1:8000 (PID $!)"
