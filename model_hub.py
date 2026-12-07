"""The local AI models Fable can run with Apple MLX.

Three sizes are offered so the studio fits small and large Macs. Everything is
downloaded once into the user's data folder; a folder that is already on disk
can be used instead. No LM Studio or Ollama is needed at runtime.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import paths

# The xet downloader writes its parts outside the model folder, so the studio
# cannot show a percentage while it runs. The plain HTTP path writes visible
# .incomplete files and gives a smooth, honest progress bar.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

CATALOGO = [
    {
        "id": "qwen4-35b",
        "nome": "Qwen4 35B-A3B",
        "nivel": "Best",
        "repo": "mlx-community/Qwen4-35B-A3B-4bit",
        "bytes": 32_200_000_000,
        "ram": "48 GB",
        "tamanho": "32 GB",
        "nota": "The richest direction. Needs an Apple Silicon Mac with 48 GB of memory.",
        "qwen4": True,
    },
    {
        "id": "qwen3-14b",
        "nome": "Qwen3 14B",
        "nivel": "Balanced",
        "repo": "mlx-community/Qwen3-14B-4bit",
        "bytes": 8_300_000_000,
        "ram": "16 GB",
        "tamanho": "8.3 GB",
        "nota": "A good middle ground for a 16 GB Mac.",
        "qwen4": False,
    },
    {
        "id": "qwen3-8b",
        "nome": "Qwen3 8B",
        "nivel": "Light",
        "repo": "mlx-community/Qwen3-8B-4bit",
        "bytes": 4_600_000_000,
        "ram": "8 GB",
        "tamanho": "4.6 GB",
        "nota": "The smallest option. Fits an 8 GB Mac and starts fastest.",
        "qwen4": False,
    },
]

PADRAO = "qwen3-8b"
KOKORO_ARQUIVOS = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
KOKORO_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"

_lock = threading.Lock()
_estado = {
    "ativo": False, "tipo": None, "id": None, "pct": 0.0,
    "mb": 0, "total_mb": 0, "mensagem": "", "erro": None, "concluido": False,
}


# ------------------------------------------------------------------ helpers

def _entrada(modelo_id):
    return next((m for m in CATALOGO if m["id"] == modelo_id), None)


def _ler_settings():
    try:
        dados = json.loads(paths.SETTINGS.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except Exception:
        return {}


def _gravar_settings(dados):
    paths.preparar()
    temporario = paths.SETTINGS.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporario, paths.SETTINGS)


def pasta_do_modelo(modelo_id):
    return paths.MODELS_DIR / modelo_id


def _tem_pesos(pasta):
    return any(pasta.glob("*.safetensors")) or (pasta / "model.safetensors.index.json").is_file()


def validar_pasta(caminho):
    """Return (ok, reason). A usable MLX folder has a config, tokenizer and weights."""
    pasta = Path(caminho).expanduser()
    if not pasta.is_dir():
        return False, "That path is not a folder."
    if not (pasta / "config.json").is_file():
        return False, "No config.json in that folder."
    if not _tem_pesos(pasta):
        return False, "No .safetensors weights in that folder."
    if not ((pasta / "tokenizer.json").is_file() or (pasta / "tokenizer_config.json").is_file()):
        return False, "No tokenizer files in that folder."
    return True, ""


def detectar_qwen4_local():
    """Find a Qwen4 build already installed by LM Studio, if there is one."""
    base = Path("~/.lmstudio/models").expanduser()
    if base.is_dir():
        for arquivo in base.glob("*/*/config.json"):
            try:
                config = json.loads(arquivo.read_text(encoding="utf-8"))
            except Exception:
                continue
            tipo = str(config.get("model_type", "")).lower()
            arquiteturas = config.get("architectures") or []
            if tipo.startswith("qwen4") or any("qwen4" in str(a).lower() for a in arquiteturas):
                if validar_pasta(arquivo.parent)[0]:
                    return arquivo.parent
    return None


def _resolver_instalado(entrada):
    """Where this catalog model lives on disk, if it is installed."""
    pasta = pasta_do_modelo(entrada["id"])
    if validar_pasta(pasta)[0]:
        return pasta
    if entrada["id"] == "qwen4-35b":
        local = detectar_qwen4_local()
        if local:
            return local
    return None


def _cache_hf(repo):
    try:
        from huggingface_hub import snapshot_download
        return snapshot_download(repo, local_files_only=True)
    except Exception:
        return None


def estado_atual():
    """The model the studio will use, in the shape the UI needs."""
    settings = _ler_settings()
    escolhido = os.environ.get("QWEN_MODELO") or settings.get("modelo") or ""

    if escolhido:
        caminho = Path(escolhido).expanduser()
        if caminho.is_dir():
            ok, motivo = validar_pasta(caminho)
            return {
                "id": caminho.name, "nome": caminho.name, "repo": str(caminho),
                "caminho": str(caminho) if ok else None, "pronto": ok,
                "custom": True, "motivo": motivo, "ram": "", "tamanho": "",
            }
        entrada = _entrada(escolhido)
        if entrada:
            instalado = _resolver_instalado(entrada)
            return {
                "id": entrada["id"], "nome": entrada["nome"], "repo": entrada["repo"],
                "caminho": str(instalado) if instalado else None,
                "pronto": bool(instalado), "custom": False, "motivo": "",
                "ram": entrada["ram"], "tamanho": entrada["tamanho"],
            }
        # A Hugging Face repo id that is already in the hub cache.
        cache = _cache_hf(escolhido)
        return {
            "id": escolhido, "nome": escolhido.split("/")[-1], "repo": escolhido,
            "caminho": cache, "pronto": bool(cache), "custom": True,
            "motivo": "" if cache else "The model is not downloaded yet.",
            "ram": "", "tamanho": "",
        }

    # Nothing chosen yet: prefer a Qwen4 already on the Mac, then the light model.
    qwen4 = _resolver_instalado(_entrada("qwen4-35b"))
    if qwen4:
        entrada = _entrada("qwen4-35b")
        return {
            "id": entrada["id"], "nome": entrada["nome"], "repo": entrada["repo"],
            "caminho": str(qwen4), "pronto": True, "custom": False, "motivo": "",
            "ram": entrada["ram"], "tamanho": entrada["tamanho"],
        }
    entrada = _entrada(PADRAO)
    instalado = _resolver_instalado(entrada)
    return {
        "id": entrada["id"], "nome": entrada["nome"], "repo": entrada["repo"],
        "caminho": str(instalado) if instalado else None,
        "pronto": bool(instalado), "custom": False, "motivo": "",
        "ram": entrada["ram"], "tamanho": entrada["tamanho"],
    }


def listar():
    atual = estado_atual()
    itens = []
    for entrada in CATALOGO:
        instalado = _resolver_instalado(entrada)
        itens.append({
            **{k: entrada[k] for k in ("id", "nome", "nivel", "repo", "ram", "tamanho", "nota")},
            "instalado": bool(instalado),
            "caminho": str(instalado) if instalado else "",
            "ativo": entrada["id"] == atual["id"],
        })
    return {
        "itens": itens,
        "atual": atual,
        "download": progresso(),
        "kokoro": kokoro_pronto(),
        "pasta": str(paths.MODELS_DIR),
    }


def selecionar(valor):
    """Select a catalog id, an absolute folder, or a Hugging Face repo id."""
    valor = (valor or "").strip()
    if not valor:
        raise ValueError("Choose a model first.")
    caminho = Path(valor).expanduser()
    if caminho.is_dir():
        ok, motivo = validar_pasta(caminho)
        if not ok:
            raise ValueError(motivo)
        _gravar_settings({"modelo": str(caminho.resolve())})
        return estado_atual()
    if _entrada(valor):
        _gravar_settings({"modelo": valor})
        return estado_atual()
    if "/" in valor and " " not in valor:
        _gravar_settings({"modelo": valor})
        return estado_atual()
    raise ValueError("Unknown model. Pick one of the options or a model folder.")


def escolher_pasta():
    """Open the native macOS folder picker. Returns (path|None, cancelled)."""
    if sys.platform != "darwin":
        raise RuntimeError("The folder picker is macOS-only. Paste the folder path instead.")
    script = 'POSIX path of (choose folder with prompt "Choose the folder of an MLX model")'
    resultado = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if resultado.returncode != 0:
        return None, True
    caminho = resultado.stdout.strip().rstrip("/")
    if not caminho:
        return None, True
    return caminho, False


# ------------------------------------------------------------------ Kokoro

def pasta_kokoro():
    return paths.MODELS_DIR / "kokoro"


def arquivo_kokoro(nome):
    novo = pasta_kokoro() / nome
    if novo.is_file() and novo.stat().st_size > 1024:
        return novo
    antigo = paths.APP_DIR / "models" / "kokoro" / nome
    if antigo.is_file() and antigo.stat().st_size > 1024:
        return antigo
    return None


def kokoro_pronto():
    return all(arquivo_kokoro(nome) for nome in KOKORO_ARQUIVOS)


def _baixar_arquivo(url, destino, ao_progredir):
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(destino.suffix + ".part")
    with open(temporario, "wb") as saida:
        from urllib.request import urlopen
        with urlopen(url, timeout=60) as resposta:
            total = int(resposta.headers.get("Content-Length") or 0)
            lido = 0
            while True:
                bloco = resposta.read(1024 * 256)
                if not bloco:
                    break
                saida.write(bloco)
                lido += len(bloco)
                ao_progredir(lido, total)
    os.replace(temporario, destino)


def baixar_vozes():
    """Download the Kokoro voice engine (~340 MB). Runs in a background thread."""
    with _lock:
        if _estado["ativo"]:
            raise RuntimeError("Another download is already running.")
        _estado.update({
            "ativo": True, "tipo": "kokoro", "id": "kokoro", "pct": 0.0,
            "mb": 0, "total_mb": 337, "mensagem": "Downloading the voices…",
            "erro": None, "concluido": False,
        })

    def trabalhar():
        try:
            total_lido = 0
            for indice, nome in enumerate(KOKORO_ARQUIVOS):
                destino = pasta_kokoro() / nome
                if destino.is_file() and destino.stat().st_size > 1024:
                    total_lido += destino.stat().st_size
                    continue

                base = sum((pasta_kokoro() / n).stat().st_size
                           for n in KOKORO_ARQUIVOS[:indice]
                           if (pasta_kokoro() / n).is_file())

                def progresso(lido, total, base=base):
                    feito = (base + lido) / (337 * 1024 * 1024)
                    with _lock:
                        _estado["pct"] = round(min(99.0, feito * 100), 1)
                        _estado["mb"] = (base + lido) // (1024 * 1024)

                _baixar_arquivo(f"{KOKORO_BASE}/{nome}", destino, progresso)
            with _lock:
                _estado.update({
                    "ativo": False, "pct": 100.0, "concluido": True,
                    "mensagem": "Voices are ready.", "mb": 337,
                })
        except Exception as erro:  # noqa: BLE001 - shown in the UI
            with _lock:
                _estado.update({
                    "ativo": False, "erro": str(erro),
                    "mensagem": "The voice download failed.",
                })

    threading.Thread(target=trabalhar, daemon=True).start()


# ------------------------------------------------------------------ downloads

def _tamanho_pasta(pasta):
    total = 0
    try:
        for raiz, _, arquivos in os.walk(pasta):
            for nome in arquivos:
                try:
                    total += (Path(raiz) / nome).stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


def baixar_modelo(modelo_id, esperar=False):
    entrada = _entrada(modelo_id)
    if not entrada:
        raise ValueError("Unknown model.")
    if _resolver_instalado(entrada):
        selecionar(modelo_id)
        return {"ok": True, "mensagem": "That model is already on this Mac."}
    with _lock:
        if _estado["ativo"]:
            raise RuntimeError("Another download is already running.")
        _estado.update({
            "ativo": True, "tipo": "modelo", "id": modelo_id, "pct": 0.0,
            "mb": 0, "total_mb": round(entrada["bytes"] / (1024 * 1024)),
            "mensagem": f"Downloading {entrada['nome']}…", "erro": None,
            "concluido": False,
        })

    destino = pasta_do_modelo(modelo_id)

    def trabalhar():
        parar = threading.Event()

        def medir():
            while not parar.wait(1.0):
                feito = _tamanho_pasta(destino)
                with _lock:
                    _estado["mb"] = feito // (1024 * 1024)
                    _estado["pct"] = round(min(99.0, feito * 100 / entrada["bytes"]), 1)

        medidor = threading.Thread(target=medir, daemon=True)
        medidor.start()
        try:
            from huggingface_hub import snapshot_download
            destino.mkdir(parents=True, exist_ok=True)
            snapshot_download(
                repo_id=entrada["repo"], local_dir=str(destino),
                max_workers=4,
            )
            parar.set()
            ok, motivo = validar_pasta(destino)
            if not ok:
                raise RuntimeError(motivo)
            _gravar_settings({"modelo": modelo_id})
            with _lock:
                _estado.update({
                    "ativo": False, "pct": 100.0, "concluido": True,
                    "mensagem": f"{entrada['nome']} is ready.",
                    "mb": _tamanho_pasta(destino) // (1024 * 1024),
                })
        except Exception as erro:  # noqa: BLE001 - shown in the UI
            parar.set()
            shutil.rmtree(destino / ".cache", ignore_errors=True)
            with _lock:
                _estado.update({
                    "ativo": False, "erro": str(erro),
                    "mensagem": "The model download failed.",
                })

    threading.Thread(target=trabalhar, daemon=True).start()
    if esperar:
        while _estado["ativo"]:
            time.sleep(0.5)
        if _estado.get("erro"):
            raise RuntimeError(_estado["erro"])
    return {"ok": True}


def progresso():
    with _lock:
        return dict(_estado)
