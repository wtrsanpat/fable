# Fable

**Write a story. Pick a voice. Get an animated video — all on your Mac.**

Fable is a local studio: a small web app that turns your written story into a narrated 2D animation. Qwen runs **inside the project** with Apple MLX, Kokoro speaks the lines, and a Python renderer draws, animates and mixes everything. No LM Studio, no Ollama, no cloud — your story never leaves the machine.

![The Fable editor](docs/editor.png)

## What it does

- **You write, it directs.** Your text is used verbatim. The model only chooses shots, staging, labels and props — it never rewrites the narration.
- **Two English voices.** Kokoro narrates with **Heart** (female) or **Michael** (male), with a preview button for each.
- **A real film pipeline.** Sentence timing, storyboard validation, 720p/1080p rendering, soundtrack and sound effects.
- **Live progress.** Voice → Direction → Render → Final, streamed to the browser as it happens.
- **No separate model app.** `mlx-lm` loads Qwen directly in Python; the model is downloaded once.

| Generating | The finished video |
|---|---|
| ![Progress screen](docs/progress.png) | ![Result screen](docs/result.png) |

## How it works

1. The story is split into sentences and saved as `script.txt`.
2. Kokoro synthesizes one WAV per sentence and records exact start/end times (`timing.json`).
3. Qwen (running in-process with MLX) receives the numbered narration plus the storyboard contract and returns `story.json`.
4. The renderer draws every shot, syncs the voice, adds music and exports `video.mp4`.

The engine is CPU-friendly: a 9-second clip at 720p takes about a minute on a laptop. The model runs on the Apple Silicon GPU through MLX.

## Requirements

- **Apple Silicon Mac** (M1 or newer) — the model runs with Apple MLX
- Python **3.12+**
- **FFmpeg** with `libx264` and `ffprobe` on the PATH (`brew install ffmpeg`)
- About **5 GB** for the default Qwen2.5 7B, or the size of a Qwen4 MLX build you already have, plus **700 MB** for Python packages and Kokoro

Any **Qwen4 MLX** build already on disk (for example in LM Studio) is used automatically. Otherwise Fable downloads `mlx-community/Qwen2.5-7B-Instruct-4bit`, a good balance of quality, speed and memory. `QWEN_MODELO` accepts any Qwen4 MLX folder or Hugging Face repo, at any quantization.

## Quick start (macOS)

1. Install FFmpeg: `brew install ffmpeg`.
2. Double-click **`Open Studio.command`**.

On the first run the launcher creates `.venv`, installs the dependencies, downloads the Qwen model (~4.5 GB, skipped when a Qwen4 MLX build is already present) and Kokoro (~340 MB), then opens **http://127.0.0.1:8765**. Later runs start in seconds.

## Manual setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
python scripts/download_models.py

uvicorn app:app --host 127.0.0.1 --port 8765
```

Open <http://127.0.0.1:8765>. The header shows **MLX · model-name** when the model is ready.

**Full step-by-step guide, including a checklist for AI agents:** [SETUP.md](SETUP.md).

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `QWEN_API` | `mlx` | `mlx` runs the model in-process; `openai` uses any OpenAI-compatible server |
| `QWEN_MODELO` | auto | A Qwen4 MLX build in LM Studio if present, else `mlx-community/Qwen2.5-7B-Instruct-4bit` |
| `QWEN_MAX_TOKENS` | `8192` | Per-call output budget |

Use a different MLX model:

```bash
QWEN_MODELO=mlx-community/Qwen2.5-14B-Instruct-4bit uvicorn app:app --host 127.0.0.1 --port 8765
```

Use a model you already downloaded:

```bash
QWEN_MODELO=/Users/you/models/my-mlx-model uvicorn app:app --host 127.0.0.1 --port 8765
```

Use an OpenAI-compatible server instead (optional):

```bash
QWEN_API=openai \
QWEN_SERVIDOR=http://localhost:1234/v1 \
QWEN_MODELO=your-model \
uvicorn app:app --host 127.0.0.1 --port 8765
```

## Project structure

```
app.py                    FastAPI server, SSE progress, static hosting
ui_pipeline.py            story → voice → storyboard → render; loads the MLX model
gerar_video.py            shared prompt, storyboard validation, engine commands
narracao_automatica.py    sentence-by-sentence TTS and timing
qwen_api.py               small OpenAI-compatible client (optional backend)
renderer/                 the 2D animation engine
references/               storyboard contract handed to the model
static/                   the interface (HTML, CSS, JS, preview frames)
scripts/download_models.py  Qwen + Kokoro downloader
SETUP.md                  setup guide for people and agents
videos/                   generated videos (git-ignored)
```

Every run creates `videos/<date>-<id>/` with `script.txt`, `voice.wav`, `timing.json`, `story.json`, the render logs and the final `video.mp4`.

## Good to know

- Stories must have **4–80 sentences**. One sentence per line works best.
- The model is asked to put all on-screen text in English.
- The first generation loads the model into memory (a few seconds); later runs reuse it.
- If generation fails, the error appears in the live log; the model's raw replies are saved next to `story.json` for debugging.
- 720p is the fast option; 1080p is noticeably slower on CPU.
- The optional Portuguese CLI is still available: install `pip install -r requirements-cli.txt`, then run `python gerar_video.py --help`. It uses Piper's Cadu voice and is separate from the studio.

## Credits

The animation engine comes from **FelipeLucasComIA — Canal Dark 2D**; third-party components and font licenses are listed in [CREDITS.md](CREDITS.md). Kokoro provides the voices, Qwen the direction, Apple MLX runs the model, and FFmpeg encodes the video.

The studio code is released under the [MIT License](LICENSE). Third-party components keep their own licenses.
