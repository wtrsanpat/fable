# Credits

## Animation engine

**FelipeLucasComIA — Canal Dark 2D**, skill by FelipeLucasComIA.

The engine in `renderer/`, the shared pipeline in `gerar_video.py` and
`narracao_automatica.py`, and the storyboard reference derive from that skill.
The author distributed it without a license file, so the engine **is not
covered by this repository's MIT license**. Redistributing it (source or
compiled, including inside the `.app`) needs the author's permission. The
studio layer added by this project (the app, model picker, downloads, UI and
packaging) is original work under the MIT license.

## Fonts

- Caveat Brush and Kalam: SIL Open Font License 1.1 (`renderer/fonts/OFL.txt`).
- Permanent Marker: Apache License 2.0 (`renderer/fonts/LICENSE-Apache.txt`).

## Voices and models

- **Kokoro-82M** voices by hexgrad: Apache License 2.0. The ONNX build and
  voices are downloaded from `thewh1teagle/kokoro-onnx` (MIT).
- **Qwen** model weights: Apache License 2.0, downloaded from Hugging Face on
  first use. They are not stored in this repository.

## Software

| Component | License |
|---|---|
| Apple MLX, MLX-LM | MIT |
| FastAPI | MIT |
| Uvicorn, Starlette | BSD-3-Clause |
| Pydantic | MIT |
| huggingface_hub, tokenizers, transformers, safetensors | Apache-2.0 |
| NumPy | BSD-3-Clause (bundle also includes 0BSD, MIT, Zlib, CC0-1.0 parts) |
| SciPy | BSD-3-Clause |
| skia-python | BSD-3-Clause |
| soundfile | BSD-3-Clause |
| onnxruntime | MIT |
| PyInstaller (build tool and bootloader) | GPL-2.0-or-later with the bootloader exception |
| FFmpeg | Called as a system binary; not redistributed. Install it separately. |

FFmpeg is a separate program invoked by the app; its license depends on the
build you install (`brew install ffmpeg`).
