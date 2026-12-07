"""User-written story -> video. Reuses the engine and the local Qwen."""

import io
import json
import os
import re
import subprocess
import sys
import threading
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import model_hub
import paths

RAIZ = paths.APP_DIR
RENDERER = RAIZ / "renderer"
if RENDERER.is_dir():
    sys.path.insert(0, str(RENDERER))
    os.environ["PYTHONPATH"] = str(RENDERER)

from engine.timing import sentences
from gerar_video import PLANOS, comando_motor, gerar_json, gravar_json, validar_storyboard
from narracao_automatica import narrar
from qwen_api import completar, endpoint, solicitar

# The model runs inside this Python process with Apple MLX. No LM Studio, no
# Ollama, no separate app. Any OpenAI-compatible server still works: set
# QWEN_API=openai and QWEN_SERVIDOR=http://localhost:1234/v1
BACKEND = os.environ.get("QWEN_API", "mlx").strip().lower()


def _eh_qwen4(config):
    tipo = str(config.get("model_type", "")).lower()
    arquiteturas = config.get("architectures") or []
    return tipo.startswith("qwen4") or any("qwen4" in str(a).lower() for a in arquiteturas)


def _eh_qwen4_moe(config):
    """The text-only port implements the Qwen4 MoE architecture."""
    tipo = str(config.get("model_type", "")).lower()
    arquiteturas = " ".join(str(a).lower() for a in config.get("architectures") or [])
    texto = config.get("text_config") or {}
    return (
        "moe" in tipo
        or "moe" in arquiteturas
        or "num_experts" in config
        or (isinstance(texto, dict) and "num_experts" in texto)
    )


def _qwen4_local():
    """Find any Qwen4 MLX build already installed by LM Studio."""
    return model_hub.detectar_qwen4_local()


def modelo_atual():
    """The model selected in the studio, ready to show or load."""
    return model_hub.estado_atual()


def nome_modelo():
    """A folder path or Hugging Face id for the selected model."""
    return modelo_atual()["repo"]


SERVIDOR = os.environ.get("QWEN_SERVIDOR", "http://localhost:11434")
MAX_TOKENS = int(os.environ.get("QWEN_MAX_TOKENS", "8192"))
NUM_CTX = int(os.environ.get("QWEN_NUM_CTX", "16384"))
MOODS = ("mystery", "upbeat", "dramatic", "calm", "tense")

SISTEMA_EN = (
    "You write and direct short animated fiction in English. "
    "Return only the requested JSON object, without Markdown."
)

VOZES = {
    "female": {"kokoro": "af_heart", "nome": "Heart", "rotulo": "Female", "lang": "en-us",
               "amostra": "Hi! I'm Heart. I'll narrate your story with warmth and emotion."},
    "male": {"kokoro": "am_michael", "nome": "Michael", "rotulo": "Male", "lang": "en-us",
             "amostra": "Hi! I'm Michael. I'll narrate your story with warmth and emotion."},
}

_kokoro = None
_kokoro_lock = threading.Lock()


def _motor_kokoro():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        onnx = model_hub.arquivo_kokoro("kokoro-v1.0.onnx")
        vozes = model_hub.arquivo_kokoro("voices-v1.0.bin")
        if not onnx or not vozes:
            raise RuntimeError(
                "The voices aren't downloaded yet. Open the model panel and download them."
            )
        _kokoro = Kokoro(str(onnx), str(vozes))
    return _kokoro


def sintetizador(voz):
    import soundfile as sf

    nome = VOZES[voz]["kokoro"]

    def sintetizar(texto):
        with _kokoro_lock:
            amostras, taxa = _motor_kokoro().create(texto, voice=nome, speed=1.0, lang=VOZES[voz]["lang"])
        buf = io.BytesIO()
        sf.write(buf, amostras, taxa, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    return sintetizar


def amostra_voz(voz):
    return sintetizador(voz)(VOZES[voz]["amostra"])


def _base_nativa():
    base = SERVIDOR.rstrip("/")
    for sufixo in ("/v1", "/api"):
        if base.endswith(sufixo):
            base = base.removesuffix(sufixo)
    return base


def _url_nativa(recurso):
    return f"{_base_nativa()}/{recurso}"


def _instalado(modelos):
    nome = nome_modelo()
    if nome in modelos:
        return True
    return ":" not in nome and f"{nome}:latest" in modelos


def _mlx_local():
    return modelo_atual()["caminho"]


def estado_servidor():
    """Return the backend state the interface needs to show a useful hint."""
    from urllib.request import urlopen

    if BACKEND == "mlx":
        try:
            import mlx_lm  # noqa: F401
        except Exception:
            return {
                "online": False, "pronto": False, "modelos": [],
                "dica": "MLX isn't installed. Run:  pip install -r requirements.txt",
            }
        modelo = modelo_atual()
        if not model_hub.kokoro_pronto():
            return {
                "online": True, "pronto": False, "modelos": [],
                "dica": "Download the voices in the model panel first.",
            }
        if modelo["pronto"]:
            return {"online": True, "pronto": True, "modelos": [modelo["nome"]], "dica": ""}
        return {
            "online": True, "pronto": False, "modelos": [],
            "dica": f"Download {modelo['nome']} in the model panel, or use a folder you already have.",
        }

    if BACKEND == "ollama":
        try:
            with urlopen(_url_nativa("api/tags"), timeout=3) as resposta:
                modelos = [m["name"] for m in json.load(resposta)["models"]]
        except Exception:
            return {
                "online": False, "pronto": False, "modelos": [],
                "dica": "Ollama isn't running. Start it with:  ollama serve",
            }
        pronto = _instalado(modelos)
        return {
            "online": True, "pronto": pronto, "modelos": modelos,
            "dica": "" if pronto else f"Pull the model first:  ollama pull {nome_modelo()}",
        }

    try:
        with urlopen(endpoint(SERVIDOR, "models"), timeout=3) as resposta:
            modelos = [m["id"] for m in json.load(resposta)["data"]]
    except Exception:
        return {
            "online": False, "pronto": False, "modelos": [],
            "dica": f"Can't reach the model server at {SERVIDOR}.",
        }
    nome = nome_modelo()
    return {
        "online": True, "pronto": nome in modelos, "modelos": modelos,
        "dica": "" if nome in modelos else f"The model {nome} isn't loaded on the server.",
    }


_mlx = None
_mlx_lock = threading.Lock()


def _mlx_model_config(caminho):
    """Adapt any Qwen4 checkpoint to the text-only port shipped by mlx-lm."""
    arquivo = Path(caminho) / "config.json"
    if not arquivo.is_file():
        return None
    config = json.loads(arquivo.read_text(encoding="utf-8"))
    if not _eh_qwen4(config) or config.get("model_type") == "qwen4_exp":
        return None
    if not _eh_qwen4_moe(config):
        return None
    texto = config.get("text_config") or {
        chave: valor for chave, valor in config.items()
        if chave not in ("architectures", "quantization", "quantization_config", "vision_config")
    }
    ajustado = {"model_type": "qwen4_exp", "text_config": texto}
    quantizacao = config.get("quantization")
    if isinstance(quantizacao, dict):
        ajustado["quantization"] = {
            re.sub(r"^(?:model\.)?language_model\.", "", chave): valor
            for chave, valor in quantizacao.items()
        }
    return ajustado


def _chamar_mlx(mensagens, temperatura, max_tokens):
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    global _mlx
    with _mlx_lock:
        caminho = _mlx_local()
        if not caminho:
            raise RuntimeError(
                "The model isn't downloaded yet. Choose one in the model panel."
            )
        if _mlx is None or _mlx[0] != caminho:
            _mlx = (caminho, load(caminho, model_config=_mlx_model_config(caminho)))
        _, (modelo, tokenizador) = _mlx
        try:
            prompt = tokenizador.apply_chat_template(
                mensagens, add_generation_prompt=True, tokenize=False,
                enable_thinking=False,
            )
        except Exception:
            prompt = tokenizador.apply_chat_template(
                mensagens, add_generation_prompt=True, tokenize=False,
            )
        texto = generate(
            modelo, tokenizador, prompt=prompt, max_tokens=max_tokens,
            sampler=make_sampler(temp=temperatura, top_p=0.95), verbose=False,
        )
    return texto, "stop"


def _chamar_ollama(mensagens, temperatura, max_tokens):
    payload = {
        "model": nome_modelo(),
        "messages": mensagens,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": temperatura,
            "num_predict": max_tokens,
            "num_ctx": NUM_CTX,
        },
    }
    with solicitar(_url_nativa("api/chat"), None, payload) as resposta:
        dados = json.load(resposta)
    fim = dados.get("done_reason") or ("stop" if dados.get("done") else None)
    return dados.get("message", {}).get("content", ""), fim


def chamar_modelo(mensagens, temperatura=0.5):
    if BACKEND == "mlx":
        return _chamar_mlx(mensagens, temperatura, MAX_TOKENS)
    if BACKEND == "ollama":
        return _chamar_ollama(mensagens, temperatura, MAX_TOKENS)
    return completar(
        endpoint(SERVIDOR, "chat/completions"), None, nome_modelo(),
        mensagens, temperatura, MAX_TOKENS,
    )


def gerar(titulo, historia, voz, mood, resolucao, jobs, destino, emit):
    """Run narration -> storyboard -> render. emit(stage, message, pct|None)."""
    titulo = titulo.strip()
    falas = [s.strip() for s in sentences(historia) if s.strip()]
    if not titulo:
        raise ValueError("Write a title for the story")
    if not 4 <= len(falas) <= 80:
        raise ValueError(f"The story has {len(falas)} sentences. Use between 4 and 80.")
    if voz not in VOZES:
        raise ValueError("Invalid voice")
    if mood not in MOODS:
        raise ValueError("Invalid soundtrack mood")
    if resolucao not in (720, 1080):
        raise ValueError("Invalid resolution")
    if not model_hub.kokoro_pronto():
        raise ValueError("Download the voices in the model panel before generating.")

    destino.mkdir(parents=True, exist_ok=True)
    (destino / "script.txt").write_text("\n".join(falas) + "\n", encoding="utf-8")
    gravar_json(destino / "roteiro.json", {"titulo": titulo, "narracao": falas})

    emit("narracao", "Preparing the voice…", 4)
    base = sintetizador(voz)
    total = len(falas)
    feitas = 0

    def sintetizar_com_progresso(texto):
        nonlocal feitas
        wav = base(texto)
        feitas += 1
        emit("narracao", f"Narration {feitas}/{total}", 4 + 16 * feitas / total)
        return wav

    timing = narrar(falas, destino / "voice.wav", SimpleNamespace(sintetizar=sintetizar_com_progresso))
    gravar_json(destino / "timing.json", timing)
    emit("narracao", f"Voice ready · {timing['duration']:.0f}s of audio", 22)

    emit("storyboard", "The model is directing the shots… this can take a few minutes", 26)
    formato = (RAIZ / "references" / "storyboard-format.md").read_text(encoding="utf-8")
    roteiro_numerado = "\n".join(f"{i}: {fala}" for i, fala in enumerate(falas))
    tipos = ", ".join(sorted(PLANOS))
    prompt = f"""Direct the 2D animation of the narration below without rewriting the narration.
Prioritize staging the clues, reactions and the reveal, with continuity of clothing,
objects and setting. Alternate wide shots, reactions and details of objects.
Make the image add information. Save the last shot for the outcome.
Use shot types: {tipos}. Return at most one shot per numbered sentence — one
shot may cover several consecutive sentences. Cover every sentence once, in
order, and never split a sentence into several shots.
Use only actions, settings, icons and objects supported by the engine.
Avoid text screens in the openings.
Use mood "{mood}" for the soundtrack. Write every on-screen word — title,
tag, labels, stamps and captions — in English.
Return an object with title, mood, cast and shots in the format below.

{formato}

Title: {titulo}
Narration:
{roteiro_numerado}"""

    chamar = partial(chamar_modelo, temperatura=0.5)

    def verificar_plano(story):
        if isinstance(story.get("shots"), list):
            for plano in story["shots"]:
                if isinstance(plano, dict) and isinstance(plano.get("awning"), bool):
                    plano["awning"] = "#C8242C"
        validar_storyboard(story, len(falas))
        story["title"] = titulo
        gravar_json(destino / "story.json", story)
        plano = subprocess.run(
            comando_motor("plan", destino, "--res", resolucao),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        (destino / "plan.log").write_text(plano.stdout + plano.stderr, encoding="utf-8")
        if plano.returncode:
            linhas = (plano.stderr.strip() or plano.stdout.strip()).splitlines()
            raise ValueError(linhas[-1] if linhas else "The engine rejected the plan")
        emit("storyboard", f"{len(story['shots'])} shots approved", 50)

    story = gerar_json(chamar, destino, "storyboard", prompt, verificar_plano, sistema=SISTEMA_EN)
    emit("render", f"Rendering {len(story['shots'])} shots…", 55)

    processo = subprocess.Popen(
        comando_motor("all", destino, "--res", resolucao, "--jobs", jobs, "--title", "video"),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", env=dict(os.environ),
    )
    for linha in processo.stdout:
        linha = linha.rstrip()
        if not linha:
            continue
        achado = re.search(r"\[(\d+)/(\d+)\]", linha)
        if achado:
            feito, quantos = int(achado.group(1)), int(achado.group(2))
            emit("render", linha, 55 + 38 * feito / max(quantos, 1))
        else:
            emit("render", linha, None)
    if processo.wait() != 0:
        raise RuntimeError("The render failed. See the log above.")

    emit("final", "Mixing audio and finishing…", 95)
    arquivo = destino / "out" / ("video_720p.mp4" if resolucao == 720 else "video.mp4")
    if not arquivo.is_file():
        candidatos = sorted((destino / "out").glob("*.mp4"))
        if not candidatos:
            raise RuntimeError("The engine produced no video")
        arquivo = candidatos[0]
    final = destino / "video.mp4"
    arquivo.rename(final)

    leitura = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration",
        "-of", "json", str(final),
    ], capture_output=True, text=True, check=True)
    midia = json.loads(leitura.stdout)
    duracao = float(midia["format"]["duration"])
    if duracao <= 0 or {s["codec_type"] for s in midia["streams"]} != {"audio", "video"}:
        raise RuntimeError("The final file does not contain valid video and audio")

    gravar_json(destino / "resultado.json", {
        "titulo": titulo,
        "voz": f"Kokoro {VOZES[voz]['nome']} ({VOZES[voz]['rotulo']})",
        "mood": mood,
        "resolucao": resolucao,
        "planos": len(story["shots"]),
        "duracao_segundos": duracao,
        "video": final.name,
    })
    emit("final", "Video ready", 100)
    return {
        "titulo": titulo,
        "voz": VOZES[voz]["rotulo"],
        "duracao": round(duracao, 1),
        "planos": len(story["shots"]),
        "url": f"/videos/{destino.name}/video.mp4",
        "pasta": str(destino),
    }
