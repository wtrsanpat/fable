# Setup guide

This guide is written for a person **or an AI agent** setting Fable up from the
DMG or from a fresh clone. Follow it top to bottom; every step has a way to
check that it worked.

Fable runs entirely on your machine. It needs **FFmpeg** and an **Apple Silicon
Mac**. The model runs inside the app with Apple MLX — there is no LM Studio, no
Ollama, and no cloud service to install or start.

---

## 1. Install the app (recommended)

1. Download `Fable-0.3.1-arm64.dmg` from the repository's **Releases** page.
2. Open the DMG and drag **Fable** onto the **Applications** shortcut.
3. Fable opens in **its own window**, not in a browser.
4. The build is signed but not notarized, so macOS quarantines it. Remove the
   flag once with:

   ```bash
   xattr -dr com.apple.quarantine /Applications/Fable.app
   ```

   After that Fable opens with no warning. Without Terminal, launch it once and
   use Settings → Privacy & Security → **Open Anyway**.
5. If Fable says FFmpeg is missing, install it:

   ```bash
   brew install ffmpeg
   ```

6. In the **AI model** panel, choose a model and press **Download**. The three
   options are:

   | Model | Memory | Download |
   |---|---|---|
   | Qwen4 35B-A3B | 48 GB | 32 GB |
   | Qwen3 14B | 16 GB | 8.3 GB |
   | Qwen3 8B | 8 GB | 4.6 GB |

   The panel shows a live percentage and an **Active** badge when the model is
   ready. You can switch models later without restarting.

7. If the panel says **Voices not downloaded**, press **Download 340 MB**.
   Kokoro stores the voices in the same data folder.

No terminal is needed after the quarantine step.

### Use a model you already have

Press **Use a model folder…** in the model panel. A native macOS folder picker
opens. Choose the folder that contains `config.json`, the tokenizer files and
the `.safetensors` weights. Fable validates the folder and uses it immediately.

Qwen4 MoE builds already installed by LM Studio under
`~/.lmstudio/models/*/*/` are detected automatically on first run.

### Where your files live

`~/Library/Application Support/Fable/`

```
models/       downloaded models and Kokoro voices
videos/       one folder per generated video
settings.json the selected model
fable.log     app log, useful when something fails
```

Set `FABLE_HOME` before launching to move this folder somewhere else.

---

## 2. Check the basics

```bash
uname -m              # must print arm64
sw_vers -productVersion
ffmpeg -version | head -1
ffprobe -version | head -1
```

`uname -m` must say `arm64`. MLX does not run on Intel Macs. Both FFmpeg
commands must print a version; Fable uses `libx264` and `ffprobe`.

---

## 3. Run from source (developers)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python fable_app.py
```

`fable_app.py` picks a free port and opens the studio in its own window. Add
`--browser` to use your browser instead. The terminal is the log.

Check the imports:

```bash
python -c "import fastapi, mlx_lm, mlx_lm.models.qwen4_exp, kokoro_onnx, skia, soundfile, webview; print('ok')"
```

You should see `ok`.

You can also download models before opening the app:

```bash
python scripts/download_models.py                       # Qwen3 8B + voices
python scripts/download_models.py --model qwen3-14b
python scripts/download_models.py --model qwen4-35b
python scripts/download_models.py --no-model             # voices only
```

Any Qwen4 MLX build works — 2-bit through 8-bit, 35B or another size. To pick
one explicitly, set `QWEN_MODELO` to its folder or Hugging Face repo id.

Check the selected model and voices without the browser:

```bash
python - <<'PY'
import model_hub
print(model_hub.estado_atual())
print("voices:", model_hub.kokoro_pronto())
PY
```

Both the model path and `voices: True` must be present.

---

## 4. Run the studio from source

```bash
uvicorn app:app --host 127.0.0.1 --port 8765
```

Open <http://127.0.0.1:8765>. The status pill in the header should read
**MLX · model-name**.

The first time you generate, the model loads into memory. That takes a few
seconds to a minute; later generations reuse it.

### Optional environment variables

| Variable | Default | Meaning |
|---|---|---|
| `FABLE_HOME` | `~/Library/Application Support/Fable` | Models, videos and settings |
| `QWEN_API` | `mlx` | `mlx` runs in-process; `openai` uses another server |
| `QWEN_MODELO` | selected in the panel | A model folder or Hugging Face repo id |
| `QWEN_MAX_TOKENS` | `8192` | Maximum output tokens |
| `FABLE_NO_BROWSER` | unset | Set to `1` to keep the server headless |

If you already have an MLX model on disk, point at the folder:

```bash
QWEN_MODELO=/Users/you/models/my-mlx-model uvicorn app:app --host 127.0.0.1 --port 8765
```

To use an OpenAI-compatible server instead:

```bash
QWEN_API=openai QWEN_SERVIDOR=http://localhost:1234/v1 QWEN_MODELO=your-model \
uvicorn app:app --host 127.0.0.1 --port 8765
```

---

## 5. Verify end to end

1. Paste a short story (4–80 sentences, one per line).
2. Pick **Female** or **Male** and press the preview button — you should hear a
   voice.
3. Press **Generate video**.
4. The progress screen should move through Voice → Direction → Render → Final.
5. The result screen should play a video with narration.

A 9-second clip at 720p takes roughly a minute on a laptop.

You can also check the backend without the browser:

```bash
curl -s http://127.0.0.1:8765/api/config
curl -s http://127.0.0.1:8765/api/models
```

A ready server returns `"pronto": true`, `"backend": "mlx"`, `"kokoro": true`
and the selected model in `modelo_nome`.

---

## 6. Build the Mac app and DMG

```bash
pip install pyinstaller
python scripts/make_icon.py
pyinstaller Fable.spec --noconfirm --clean
./scripts/build_dmg.sh
```

Output:

```
dist/Fable.app
dist/Fable-0.3.1-arm64.dmg
```

The build is ad-hoc signed, so a downloaded copy is quarantined by macOS until
the user runs `xattr -dr com.apple.quarantine /Applications/Fable.app` once.

To remove that step for everyone, notarize the app. It needs a paid Apple
Developer account; store the credentials once, then run the script:

```bash
xcrun notarytool store-credentials fable \
  --apple-id "you@example.com" --team-id TEAMID --password "app-specific-password"
./scripts/notarize.sh
```

`scripts/notarize.sh` signs with the Developer ID, rebuilds the DMG, submits it
and staples the ticket, so the downloaded disk image opens with no warning.

The frozen app was verified with these checks:

```bash
dist/Fable.app/Contents/MacOS/Fable --engine sentences /tmp/project
dist/Fable.app/Contents/MacOS/Fable --check-model
FABLE_NO_BROWSER=1 dist/Fable.app/Contents/MacOS/Fable
```

`--engine` runs the renderer in the bundled process, and `--check-model` loads
the selected model and answers one prompt.

---

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| macOS says the app is damaged or unidentified | Run `xattr -dr com.apple.quarantine /Applications/Fable.app` once; the build is not notarized |
| `uname -m` is not `arm64` | MLX needs an Apple Silicon Mac; use `QWEN_API=openai` with another server |
| Header says **setup needed** | Open the model panel and download a model, or use a folder |
| Voice preview is silent | Download the voices in the model panel |
| `ModuleNotFoundError: mlx_lm` | Run `python -m pip install -r requirements.txt` inside `.venv` |
| `FFmpeg is required` | `brew install ffmpeg` |
| Download stops at 99% | It is unpacking the last files; wait for **Ready** |
| Model load is slow | The first run reads several GB from disk; later runs reuse it |
| Out of memory | Close other apps or switch to Qwen3 8B |
| Generation is slow | Use 720p; a smaller model starts and runs faster |
| Render fails on `awning` | Update to the current code; the app normalizes this automatically |

Logs are in `~/Library/Application Support/Fable/fable.log` and in each
`videos/<run>/` folder (`plan.log`, `storyboard*.txt`).

---

## Agent checklist

Copy this into your agent so it can verify the install:

```
- [ ] uname -m prints arm64
- [ ] ffmpeg -version and ffprobe -version work
- [ ] Fable.app exists in /Applications (or the DMG was mounted)
- [ ] curl -s http://127.0.0.1:<port>/api/config returns "pronto": true and "backend": "mlx"
- [ ] curl -s http://127.0.0.1:<port>/api/models shows the chosen model with "instalado": true
- [ ] "kokoro": true in /api/config
- [ ] A 4-sentence story renders a playable video
```

From source, also check:

```
- [ ] .venv exists and `python -c "import fastapi, mlx_lm, mlx_lm.models.qwen4_exp, kokoro_onnx, skia, soundfile"` passes
- [ ] `python -c "import model_hub; print(model_hub.estado_atual()['caminho'])"` prints a path
- [ ] `python -c "import model_hub; print(model_hub.kokoro_pronto())"` prints True
```

Do not commit `.venv/`, `build/`, `dist/`, `models/` or `videos/`; they are
git-ignored.
