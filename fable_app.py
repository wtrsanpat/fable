"""Fable launcher: the macOS app and the engine subprocess live here.

Packaged with PyInstaller, the same binary does three jobs:
  (no args)      start the local studio server and open the native window
  --engine ...   run one engine command in a child process
  --multiprocessing-fork ...   handled by Python's spawn start method

Set FABLE_NO_BROWSER to keep the server headless, or --browser to use the
default browser instead of the app window.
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


def _esperar_servidor(porta):
    for _ in range(240):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", porta)) == 0:
                return True
        time.sleep(0.25)
    return False


def _abrir_no_navegador(porta):
    threading.Thread(
        target=lambda: (_esperar_servidor(porta),
                        webbrowser.open(f"http://127.0.0.1:{porta}")),
        daemon=True,
    ).start()


def _abrir_janela(porta):
    """Show the studio in its own window, like any other Mac app."""
    import webview

    webview.create_window(
        "Fable",
        f"http://127.0.0.1:{porta}",
        width=1280,
        height=880,
        min_size=(960, 620),
        background_color="#12100E",
    )
    webview.start()
    return True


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
    print(f"Fable is starting at http://127.0.0.1:{porta}", flush=True)

    servidor = threading.Thread(
        target=uvicorn.run,
        args=(app,),
        kwargs={"host": "127.0.0.1", "port": porta, "log_level": "warning", "access_log": False},
        daemon=True,
    )
    servidor.start()
    _esperar_servidor(porta)

    if os.environ.get("FABLE_NO_BROWSER"):
        servidor.join()
        return
    if "--browser" in sys.argv:
        _abrir_no_navegador(porta)
        servidor.join()
        return

    try:
        _abrir_janela(porta)
    except Exception as erro:
        print(f"No native window ({erro}); falling back to the browser.", flush=True)
        _abrir_no_navegador(porta)
        servidor.join()


if __name__ == "__main__":
    main()
