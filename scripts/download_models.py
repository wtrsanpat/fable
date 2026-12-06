"""Download the Kokoro model files used by the studio.

Run once before the first video:  python scripts/download_models.py
"""

from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "models" / "kokoro"
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
ARQUIVOS = ("kokoro-v1.0.onnx", "voices-v1.0.bin")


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


if __name__ == "__main__":
    for arquivo in ARQUIVOS:
        baixar(arquivo)
    print("Kokoro is ready.")
