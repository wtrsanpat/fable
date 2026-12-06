#!/bin/bash
set -u
cd "$(dirname "$0")"

fechar() {
  if [ -n "${SERVIDOR:-}" ]; then
    kill "$SERVIDOR" 2>/dev/null
  fi
}
trap fechar EXIT

pausar() {
  read -n 1 -s -r -p "Press any key to close…"
  echo
}

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "FFmpeg is required. Install it with:  brew install ffmpeg"
  pausar
  exit 1
fi

if [ ! -d .venv ]; then
  echo "First run: creating the Python environment…"
  if ! python3 -m venv .venv; then
    echo "Could not create .venv. Is Python 3.12 or newer installed?"
    pausar
    exit 1
  fi
  .venv/bin/python -m pip install --upgrade pip
  if ! .venv/bin/python -m pip install -r requirements.txt; then
    echo "Dependency install failed."
    pausar
    exit 1
  fi
fi

source .venv/bin/activate

if [ ! -f models/kokoro/kokoro-v1.0.onnx ] || [ ! -f models/kokoro/voices-v1.0.bin ]; then
  if ! python scripts/download_models.py; then
    echo "The Kokoro model download failed."
    pausar
    exit 1
  fi
fi

if command -v lms >/dev/null 2>&1; then
  if ! curl -s -m 2 http://localhost:1234/v1/models >/dev/null 2>&1; then
    lms server start --port 1234 >/dev/null 2>&1
  fi
  if ! lms ps 2>/dev/null | grep -q "qwen4-35b-a3b-uncensored-mlx-ad"; then
    lms load qwen4-35b-a3b-uncensored-mlx-ad -c 32768 -y >/dev/null 2>&1
  fi
else
  echo "LM Studio CLI (lms) not found — start LM Studio on port 1234 yourself."
fi

echo "Fable is starting at http://127.0.0.1:8765"
uvicorn app:app --host 127.0.0.1 --port 8765 &
SERVIDOR=$!
sleep 2
open "http://127.0.0.1:8765"
wait "$SERVIDOR"
