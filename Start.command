#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  PY=python3
  if command -v python3.12 >/dev/null; then PY=python3.12; fi
  "$PY" -c 'import sys; assert sys.version_info >= (3,11), "Install Python 3.11 or newer"'
  "$PY" -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
  .venv/bin/python -m playwright install chromium
  .venv/bin/python jobs.py check
  .venv/bin/python test_runner.py
  .venv/bin/python test_web.py
  .venv/bin/python browser_test.py
  touch .venv/.installed
fi
if command -v ollama >/dev/null && ! curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  if [ -d /Applications/Ollama.app ]; then open -ga Ollama
  else
    OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve &
    PID=$!
    trap 'kill "$PID" 2>/dev/null || true' EXIT
  fi
fi
.venv/bin/python app.py
