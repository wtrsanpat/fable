# Fable

**Write a story. Pick a voice. Get an animated video — all on your Mac.**

Fable is a local studio: a small app that turns your written story into a narrated 2D animation. A language model runs **inside the app** with Apple MLX, Kokoro speaks the lines, and a Python renderer draws, animates and mixes everything. No LM Studio, no Ollama, no cloud — your story never leaves the machine.

![The Fable editor](docs/editor.png)

## Install on a Mac

1. Download **`Fable-0.3.1-arm64.dmg`** from [Releases](../../releases).
2. Open the DMG and drag **Fable** into **Applications**.
3. Open Fable — it starts in its own window, not in a browser.
4. In the **AI model** panel, pick a model and press **Download** — or press **Use a model folder…** and point at a model you already have.
5. Download the **voices** (340 MB) when the panel asks for them.

Fable needs **FFmpeg**. If it is missing, run `brew install ffmpeg` and open the app again.

### First launch on macOS

The app is signed, but **not notarized**, so macOS quarantines it. Run this once
in Terminal after dragging Fable to Applications:

```bash
xattr -dr com.apple.quarantine /Applications/Fable.app
```

Then open Fable normally — the warning will not come back. If you prefer not to
use Terminal, the alternative is Settings → Privacy & Security → **Open Anyway**
(after one blocked launch). The only way to avoid this entirely is notarization,
which needs a paid Apple Developer account; `scripts/notarize.sh` does it in one
command once you have the certificate.

The model and videos live outside the app, in `~/Library/Application Support/Fable/`. Set `FABLE_HOME` to use a different folder.

## Pick the model that fits your Mac

Fable offers three sizes, all running locally with MLX:

| Model | Memory | Download | Best for |
|---|---|---|---|
| **Qwen4 35B-A3B** | 48 GB | 32 GB | The richest direction |
| **Qwen3 14B** | 16 GB | 8.3 GB | A 16 GB Mac |
| **Qwen3 8B** | 8 GB | 4.6 GB | An 8 GB Mac, fastest start |

The first generation loads the model into memory; later runs reuse it. You can switch models at any time in the panel. **Download** fetches it once; **Use a model folder…** opens a native folder picker for a model that is already on disk (LM Studio models work).

Any Qwen4 MoE MLX build already in `~/.lmstudio/models` is detected automatically and appears as ready.

![Model panel](docs/model-panel.png)

## What it does

- **You write, it directs.** Your text is used verbatim. The model only chooses shots, staging, labels and props — it never rewrites the narration.
- **Two English voices.** Kokoro narrates with **Heart** (female) or **Michael** (male), with a preview button for each.
- **A real film pipeline.** Sentence timing, storyboard validation, 720p/1080p rendering, soundtrack and sound effects.
- **Live progress.** Voice → Direction → Render → Final, streamed to the app as it happens.
- **No separate model app.** `mlx-lm` loads the model directly in Python; the app downloads it for you.

| Generating | The finished video |
|---|---|
| ![Progress screen](docs/progress.png) | ![Result screen](docs/result.png) |

## How it works

1. The story is split into sentences and saved as `script.txt`.
2. Kokoro synthesizes one WAV per sentence and records exact start/end times (`timing.json`).
3. The model (running in-process with MLX) receives the numbered narration plus the storyboard contract and returns `story.json`.
4. The renderer draws every shot, syncs the voice, adds music and exports `video.mp4`.

The engine is CPU-friendly: a 9-second clip at 720p takes about a minute on a laptop. The model runs on the Apple Silicon GPU through MLX.

## Run from source

Requirements: **Apple Silicon Mac**, Python **3.12+**, and **FFmpeg** (`brew install ffmpeg`).

```bash
git clone https://github.com/wtrsanpat/fable.git
cd fable
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python fable_app.py
```

`python fable_app.py` picks a free port and opens the studio in its own window. Use `--browser` to open it in your browser instead, or run the server alone:

```bash
uvicorn app:app --host 127.0.0.1 --port 8765
```

Or double-click **`Open Studio.command`**, which creates the environment and downloads the light model + voices on first run.

Download models from the CLI instead of the panel:

```bash
python scripts/download_models.py                      # Qwen3 8B + voices
python scripts/download_models.py --model qwen3-14b
python scripts/download_models.py --model qwen4-35b
```

## Build the Mac app

```bash
pip install pyinstaller
python scripts/make_icon.py
pyinstaller Fable.spec --noconfirm --clean
./scripts/build_dmg.sh
```

The app is written to `dist/Fable.app` and the installer to `dist/Fable-0.3.1-arm64.dmg`. The build is ad-hoc signed; for distribution outside your Mac, sign and notarize it with your Apple Developer ID.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `FABLE_HOME` | `~/Library/Application Support/Fable` | Where models, videos and settings are kept |
| `QWEN_API` | `mlx` | `mlx` runs in-process; `openai` uses any OpenAI-compatible server |
| `QWEN_MODELO` | selected in the panel | A model folder or Hugging Face repo id; overrides the panel |
| `QWEN_MAX_TOKENS` | `8192` | Per-call output budget |
| `FABLE_NO_BROWSER` | unset | Set to `1` to keep the server headless (no window, no browser) |

Use an OpenAI-compatible server instead of MLX (optional):

```bash
QWEN_API=openai \
QWEN_SERVIDOR=http://localhost:1234/v1 \
QWEN_MODELO=your-model \
uvicorn app:app --host 127.0.0.1 --port 8765
```

## Project structure

```
fable_app.py              app launcher, engine subprocess, local server
app.py                    FastAPI routes, SSE progress, static hosting
model_hub.py              model catalog, downloads, folder picker, settings
ui_pipeline.py            story → voice → storyboard → render; loads the MLX model
paths.py                  app resources vs. user data folder
gerar_video.py            shared prompt, storyboard validation, engine commands
narracao_automatica.py    sentence-by-sentence TTS and timing
qwen_api.py               small OpenAI-compatible client (optional backend)
renderer/                 the 2D animation engine
references/               storyboard contract handed to the model
static/                   the interface (HTML, CSS, JS, preview frames)
scripts/download_models.py  model + voice downloader
scripts/make_icon.py      draws the app icon
Fable.spec                PyInstaller build
```

Every run creates `~/Library/Application Support/Fable/videos/<date>-<id>/` with `script.txt`, `voice.wav`, `timing.json`, `story.json`, the render logs and the final `video.mp4`.

## Good to know

- Stories must have **4–80 sentences**. One sentence per line works best.
- The model is asked to put all on-screen text in English.
- If generation fails, the error appears in the live log; the model's raw replies are saved next to `story.json` for debugging.
- 720p is the fast option; 1080p is noticeably slower on CPU.
- The optional Portuguese CLI is still available: install `pip install -r requirements-cli.txt`, then run `python gerar_video.py --help`. It uses Piper's Cadu voice and is separate from the studio.

## Windows

There is no Windows `.exe`. The bundled model runtime, **Apple MLX**, only exists on Apple Silicon macOS. A Windows build would need a different inference backend (for example llama.cpp with GGUF models), which is not part of this project yet. On Windows you can still run the source with `QWEN_API=openai` against a compatible server, but the renderer and voices are tested on macOS only.

## Credits

The animation engine comes from **FelipeLucasComIA — Canal Dark 2D**; third-party components and font licenses are listed in [CREDITS.md](CREDITS.md). Kokoro provides the voices, Qwen the direction, Apple MLX runs the model, and FFmpeg encodes the video.

The studio code is released under the [MIT License](LICENSE). Third-party components keep their own licenses.
