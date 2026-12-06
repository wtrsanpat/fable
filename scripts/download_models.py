"""Download the local models used by the studio.

Run once before the first video:  python scripts/download_models.py

Kokoro (voices) is ~340 MB. Any Qwen4 MLX build already on disk is used as-is;
otherwise Qwen2.5 7B (~4.5 GB) is downloaded. Either way the model runs with
MLX inside this Python process — no LM Studio or Ollama required at runtime.
"""

import json
import os
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "models" / "kokoro"
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
ARQUIVOS = ("kokoro-v1.0.onnx", "voices-v1.0.bin")


def qwen4_local():
    """Find any Qwen4 MLX build already installed by LM Studio."""
    base = Path("~/.lmstudio/models").expanduser()
    if not base.is_dir():
        return None
    for arquivo in base.glob("*/*/config.json"):
        try:
            config = json.loads(arquivo.read_text(encoding="utf-8"))
        except Exception:
            continue
        tipo = str(config.get("model_type", "")).lower()
        arquiteturas = config.get("architectures") or []
        if tipo.startswith("qwen4") or any("qwen4" in str(a).lower() for a in arquiteturas):
            return arquivo.parent
    return None


_LOCAL = qwen4_local()
MODELO = os.environ.get("QWEN_MODELO") or (
    str(_LOCAL) if _LOCAL else "mlx-community/Qwen2.5-7B-Instruct-4bit"
)


def baixar(nome):
    destino = DESTINO / nome
    if destino.is_file() and destino.stat().st_size > 1024:
        print(f"{nome} is already here ({destino.stat().st_size // (1024 * 1024)} MB)")
        return

    DESTINO.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {nome}…")
    try:
        with urlopen(f"{BASE}/{nome}", timeout=60) as resposta, open(destino, "wb") as saida:
            total = int(resposta.headers.get("Content-Length") or 0)
            lido = 0
            while True:
                bloco = resposta.read(1024 * 256)
                if not bloco:
                    break
                saida.write(bloco)
                lido += len(bloco)
                if total:
                    print(f"\r  {lido * 100 // total}%", end="", flush=True)
    except (URLError, OSError) as erro:
        destino.unlink(missing_ok=True)
        raise SystemExit(f"Could not download {nome}: {erro}") from erro

    print(f"\r  done · {destino.stat().st_size // (1024 * 1024)} MB")


def baixar_qwen():
    if Path(MODELO).expanduser().is_dir():
        print(f"Using the local model at {MODELO}")
        return
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        raise SystemExit("huggingface_hub is missing. Run: pip install -r requirements.txt")

    try:
        caminho = snapshot_download(MODELO, local_files_only=True)
        print(f"Qwen is already here ({caminho})")
        return
    except Exception:
        pass

    print(f"Downloading {MODELO} (about 4.5 GB, first run only)…")
    try:
        caminho = snapshot_download(repo_id=MODELO)
    except Exception as erro:  # noqa: BLE001 - the message is the useful part
        raise SystemExit(f"Could not download {MODELO}: {erro}") from erro
    print(f"Qwen is ready at {caminho}")


if __name__ == "__main__":
    if "--no-mlx" not in sys.argv:
        baixar_qwen()
    if "--mlx-only" not in sys.argv:
        for arquivo in ARQUIVOS:
            baixar(arquivo)
        print("Kokoro is ready.")
    print("All models are ready.")
