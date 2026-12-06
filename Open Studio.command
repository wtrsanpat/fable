#!/bin/bash
set -u
cd "$(dirname "$0")"

SERVIDOR=""

fechar() {
  if [ -n "$SERVIDOR" ]; then
    kill "$SERVIDOR" 2>/dev/null
  fi
}
trap fechar EXIT

pausar() {
  read -n 1 -s -r -p "Press any key to close…"
  echo
}

if [ "$(uname -m)" != "arm64" ]; then
  echo "Fable runs the model with Apple MLX, which needs an Apple Silicon Mac."
  echo "On other machines, set QWEN_API=openai and point QWEN_SERVIDOR at a model server."
  pausar
  exit 1
fi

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
fi

source .venv/bin/activate

if ! python -m pip --version >/dev/null 2>&1; then
  python -m ensurepip --upgrade >/dev/null 2>&1
fi

if ! python -c "import fastapi, mlx_lm, mlx_lm.models.qwen4_exp, kokoro_onnx, skia" >/dev/null 2>&1; then
  echo "Installing dependencies…"
  python -m pip install --upgrade pip
  if ! python -m pip install -r requirements.txt; then
    echo "Dependency install failed."
    pausar
    exit 1
  fi
fi

if ! python scripts/download_models.py; then
  echo "The model download failed."
  pausar
  exit 1
fi

echo "Fable is starting at http://127.0.0.1:8765"
uvicorn app:app --host 127.0.0.1 --port 8765 &
SERVIDOR=$!
sleep 2
open "http://127.0.0.1:8765"
wait "$SERVIDOR"
