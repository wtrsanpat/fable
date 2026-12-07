"""Fable launcher: the macOS app and the engine subprocess live here.

Packaged with PyInstaller, the same binary does three jobs:
  (no args)      start the local studio server and open the browser
  --engine ...   run one engine command in a child process
  --multiprocessing-fork ...   handled by Python's spawn start method

Set FABLE_HOME to keep models and videos somewhere other than
~/Library/Application Support/Fable.
"""

import multiprocessing
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

multiprocessing.freeze_support()

import paths  # noqa: E402


def _log_para_arquivo():
    """A windowed .app has no terminal; keep a log for troubleshooting."""
    try:
        paths.preparar()
        arquivo = open(paths.LOG_FILE, "a", encoding="utf-8", buffering=1)
        sys.stdout = arquivo
        sys.stderr = arquivo
    except Exception:
        pass


def _porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _abrir_quando_pronto(porta):
    if os.environ.get("FABLE_NO_BROWSER"):
        return
    for _ in range(120):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", porta)) == 0:
                webbrowser.open(f"http://127.0.0.1:{porta}")
                return
        time.sleep(0.25)


def _rodar_engine(argumentos):
    renderer = paths.APP_DIR / "renderer"
    if renderer.is_dir() and str(renderer) not in sys.path:
        sys.path.insert(0, str(renderer))
    from engine.__main__ import main as engine_main
    sys.argv = ["engine", *argumentos]
    engine_main()


def _checar_modelo():
    """Developer check: load the selected model and answer one prompt."""
    import model_hub
    import ui_pipeline

    estado = model_hub.estado_atual()
    print(f"model: {estado['nome']} at {estado['caminho']}", flush=True)
    texto, _ = ui_pipeline.chamar_modelo(
        [{"role": "user", "content": "Reply with the single word: ready"}], 0.0
    )
    print(f"answer: {texto.strip()[:200]}", flush=True)


def main():
    if "--engine" in sys.argv:
        indice = sys.argv.index("--engine")
        return _rodar_engine(sys.argv[indice + 1:])
    if "--check-model" in sys.argv:
        return _checar_modelo()

    _log_para_arquivo()
    paths.preparar()

    import uvicorn
    from app import app

    porta = _porta_livre()
    threading.Thread(target=_abrir_quando_pronto, args=(porta,), daemon=True).start()
    print(f"Fable is starting at http://127.0.0.1:{porta}", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=porta, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
