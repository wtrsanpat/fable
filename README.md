# Fable

**Write a story. Pick a voice. Get an animated video — all on your Mac.**

Fable is a local studio: a small web app that turns your written story into a narrated 2D animation. The Qwen model in LM Studio directs the shots, Kokoro speaks the lines, and a Python renderer draws, animates and mixes everything. Your story never leaves the machine.

![The Fable editor](docs/editor.png)

## What it does

- **You write, it directs.** Your text is used verbatim. The model only chooses shots, staging, labels and props — it never rewrites the narration.
- **Two English voices.** Kokoro narrates with **Heart** (female) or **Michael** (male), with a preview button for each.
- **A real film pipeline.** Sentence timing, storyboard validation, 720p/1080p rendering, soundtrack and sound effects.
- **Live progress.** Voice → Direction → Render → Final, streamed to the browser as it happens.

| Generating | The finished video |
|---|---|
| ![Progress screen](docs/progress.png) | ![Result screen](docs/result.png) |

## How it works

1. The story is split into sentences and saved as `script.txt`.
2. Kokoro synthesizes one WAV per sentence and records exact start/end times (`timing.json`).
3. Qwen receives the numbered narration plus the storyboard contract and returns `story.json`.
4. The renderer draws every shot, syncs the voice, adds music and exports `video.mp4`.

The engine is CPU-friendly: a 9-second clip at 720p takes about a minute on a laptop.

## Requirements

- macOS for the double-click launcher (Linux works with the manual steps)
- Python **3.12+**
- **FFmpeg** with `libx264` and `ffprobe` on the PATH (`brew install ffmpeg`)
- **LM Studio** with a Qwen chat model, server running on port `1234`
- About 700 MB of disk for Python packages and the Kokoro model

The default model id is `qwen4-35b-a3b-uncensored-mlx-ad`, loaded with a 32768-token context. Any OpenAI-compatible Qwen model works — set `QWEN_MODELO` if yours has a different id.

## Quick start (macOS)

1. Open **LM Studio**, download a Qwen model, load it, and start the local server on port `1234`.
2. Double-click **`Open Studio.command`**.

On the first run the launcher creates `.venv`, installs the dependencies and downloads the Kokoro model (~340 MB). Then it starts the studio at **http://127.0.0.1:8765** and opens your browser.

## Manual setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_models.py
uvicorn app:app --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765. The header shows whether LM Studio is online.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `QWEN_SERVIDOR` | `http://localhost:1234/v1` | OpenAI-compatible endpoint |
| `QWEN_MODELO` | `qwen4-35b-a3b-uncensored-mlx-ad` | Model id sent to the server |
| `QWEN_MAX_TOKENS` | `24576` | Per-call budget; reasoning models need room |

Example:

```bash
QWEN_MODELO=my-qwen-model uvicorn app:app --host 127.0.0.1 --port 8765
```

## Project structure

```
app.py                    FastAPI server, SSE progress, static hosting
ui_pipeline.py            story → voice → storyboard → render
gerar_video.py            shared prompt, storyboard validation, engine commands
narracao_automatica.py    sentence-by-sentence TTS and timing
qwen_api.py               small OpenAI-compatible client
renderer/                 the 2D animation engine
referencias/              storyboard contract handed to the model
static/                   the interface (HTML, CSS, JS, preview frames)
scripts/download_models.py  Kokoro downloader
videos/                   generated videos (git-ignored)
```

Every run creates `videos/<date>-<id>/` with `script.txt`, `voice.wav`, `timing.json`, `story.json`, the render logs and the final `video.mp4`.

## Good to know

- Stories must have **4–80 sentences**. One sentence per line works best.
- The model is asked to put all on-screen text in English.
- If generation fails, the error appears in the live log; the model's raw replies are saved next to `story.json` for debugging.
- 720p is the fast option; 1080p is noticeably slower on CPU.
- The optional Portuguese CLI is still available: install `pip install -r requirements-cli.txt`, then run `python gerar_video.py --help`. It uses Piper's Cadu voice and is separate from the studio.

## Credits

The animation engine comes from **FelipeLucasComIA — Canal Dark 2D**; third-party components and font licenses are listed in [CREDITOS.md](CREDITOS.md). Kokoro provides the voices, Qwen the direction, and FFmpeg the encoding.

The studio code is released under the [MIT License](LICENSE). Third-party components keep their own licenses.
