# Setup guide

This guide is written for a person **or an AI agent** setting Fable up from a
fresh clone. Follow it top to bottom; every step has a way to check that it
worked.

Fable runs entirely on your machine. It needs **Python**, **FFmpeg**, and an
**Apple Silicon Mac**. The Qwen model runs inside the project with Apple MLX —
there is no LM Studio, no Ollama, and no cloud service to install or start.

---

## 1. Check the basics

```bash
uname -m              # must print arm64
python3 --version     # need 3.12 or newer
git --version
```

`uname -m` must say `arm64`. MLX does not run on Intel Macs.

If Python is missing or older than 3.12, install it first
(`brew install python@3.12` on macOS).

## 2. Install FFmpeg

```bash
brew install ffmpeg
```

Check:

```bash
ffmpeg -version | head -1
ffprobe -version | head -1
```

Both commands must print a version. Fable uses `libx264` and `ffprobe`.

## 3. Install the Python app

From the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Check the imports:

```bash
python -c "import fastapi, mlx_lm, mlx_lm.models.qwen4_exp, kokoro_onnx, skia, soundfile; print('ok')"
```

You should see `ok`.

## 4. Download the models

```bash
python scripts/download_models.py
```

This installs two pieces:

- **Qwen2.5 7B** (~4.5 GB) from Hugging Face. If any Qwen4 MLX build already
  exists (for example in LM Studio), Fable uses that build and skips this
  download.
- **Kokoro voices** (~340 MB) into `models/kokoro/`.

Any Qwen4 MLX build works — 2-bit through 8-bit, 35B or another size. To pick
one explicitly, set `QWEN_MODELO` to its folder or Hugging Face repo id.

Check that the model is available:

```bash
python -c "import ui_pipeline; print(ui_pipeline.MODELO); print(ui_pipeline._mlx_local())"
```

Both lines must print a path, not `None`.

Check Kokoro:

```bash
ls -lh models/kokoro
```

You should see `kokoro-v1.0.onnx` and `voices-v1.0.bin`.

## 5. Run the studio

```bash
uvicorn app:app --host 127.0.0.1 --port 8765
```

Open <http://127.0.0.1:8765>. The status pill in the header should read
**MLX · model-name**.

The first time you generate, the model loads into memory. That takes a few
seconds; later generations reuse it.

### Optional environment variables

```bash
QWEN_MODELO=mlx-community/Qwen2.5-14B-Instruct-4bit \
uvicorn app:app --host 127.0.0.1 --port 8765
```

| Variable | Default | Meaning |
|---|---|---|
| `QWEN_API` | `mlx` | `mlx` runs in-process; `openai` uses another server |
| `QWEN_MODELO` | auto | Qwen4 MLX build in LM Studio if present, else `mlx-community/Qwen2.5-7B-Instruct-4bit` |
| `QWEN_MAX_TOKENS` | `8192` | Maximum output tokens |

If you already have an MLX model on disk, point at the folder:

```bash
QWEN_MODELO=/Users/you/models/my-mlx-model uvicorn app:app --host 127.0.0.1 --port 8765
```

To use an OpenAI-compatible server instead:

```bash
QWEN_API=openai QWEN_SERVIDOR=http://localhost:1234/v1 QWEN_MODELO=your-model \
uvicorn app:app --host 127.0.0.1 --port 8765
```

## 6. Verify end to end

1. Paste a short story (4–80 sentences, one per line).
2. Pick **Female** or **Male** and press the preview button — you should hear a
   voice.
3. Press **Make the video**.
4. The progress screen should move through Voice → Direction → Render → Final.
5. The result screen should play a video with narration.

A 9-second clip at 720p takes roughly a minute on a laptop.

You can also check the backend without the browser:

```bash
curl -s http://127.0.0.1:8765/api/config
```

A ready server returns `"pronto": true` and `"backend": "mlx"`.

## 7. The one-click launcher (macOS)

Double-click **`Open Studio.command`**. On first run it creates `.venv`,
installs dependencies, downloads Qwen and Kokoro, and opens the browser. On
later runs it just starts the studio.

If macOS blocks it, right-click → **Open**, or run:

```bash
chmod +x "Open Studio.command"
./"Open Studio.command"
```

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `uname -m` is not `arm64` | MLX needs an Apple Silicon Mac; use `QWEN_API=openai` with another server |
| Status pill says **setup needed** | Run `python scripts/download_models.py` |
| `ModuleNotFoundError: mlx_lm` | Run `python -m pip install -r requirements.txt` inside `.venv` |
| `FFmpeg is required` | Install FFmpeg (step 2) |
| Voice preview is silent | Check the browser tab is not muted; the first preview takes a few seconds |
| Model load is slow | The first run reads ~4.5 GB from disk; later runs reuse it |
| Generation is slow | Use 720p, reduce `jobs`, or use a smaller model |
| Out of memory | Close other apps or use a smaller model such as `mlx-community/Qwen2.5-3B-Instruct-4bit` |
| Render fails on `awning` | Update to the current code; the app normalizes this automatically |

Logs from the render are saved in `videos/<run>/plan.log` and next to
`story.json`.

## Agent checklist

Copy this into your agent so it can verify the install:

```
- [ ] uname -m prints arm64
- [ ] python3 --version is >= 3.12
- [ ] ffmpeg -version and ffprobe -version work
- [ ] .venv exists and `python -c "import fastapi, mlx_lm, mlx_lm.models.qwen4_exp, kokoro_onnx, skia, soundfile"` passes
- [ ] `python -c "import ui_pipeline; print(ui_pipeline._mlx_local())"` prints a path
- [ ] models/kokoro/kokoro-v1.0.onnx and voices-v1.0.bin exist
- [ ] curl -s http://127.0.0.1:8765/api/config returns "pronto": true and "backend": "mlx"
- [ ] A 4-sentence story renders a playable video
```

Do not commit `.venv/`, `models/` or `videos/`; they are git-ignored.
