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

RAIZ = Path(__file__).resolve().parent
RENDERER = RAIZ / "renderer"
sys.path.insert(0, str(RENDERER))
os.environ["PYTHONPATH"] = str(RENDERER)

from engine.timing import sentences
from gerar_video import PLANOS, comando_motor, gerar_json, gravar_json, validar_storyboard
from narracao_automatica import narrar
from qwen_api import completar, endpoint

SERVIDOR = os.environ.get("QWEN_SERVIDOR", "http://localhost:1234/v1")
MODELO = os.environ.get("QWEN_MODELO", "qwen4-35b-a3b-uncensored-mlx-ad")
MAX_TOKENS = int(os.environ.get("QWEN_MAX_TOKENS", "24576"))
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
        _kokoro = Kokoro(
            str(RAIZ / "models" / "kokoro" / "kokoro-v1.0.onnx"),
            str(RAIZ / "models" / "kokoro" / "voices-v1.0.bin"),
        )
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


def estado_servidor():
    from urllib.request import urlopen

    try:
        with urlopen(endpoint(SERVIDOR, "models"), timeout=3) as resposta:
            modelos = [m["id"] for m in json.load(resposta)["data"]]
        return MODELO in modelos, modelos
    except Exception:
        return False, []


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
    formato = (RAIZ / "referencias" / "formato-storyboard.md").read_text(encoding="utf-8")
    roteiro_numerado = "\n".join(f"{i}: {fala}" for i, fala in enumerate(falas))
    tipos = ", ".join(sorted(PLANOS))
    prompt = f"""Direct the 2D animation of the narration below without rewriting the narration.
Prioritize staging the clues, reactions and the reveal, with continuity of clothing,
objects and setting. Alternate wide shots, reactions and details of objects.
Make the image add information. Save the last shot for the outcome.
Use shot types: {tipos}. Use only actions, settings, icons and objects
supported by the engine. The shots must be in order, covering every numbered
sentence exactly once. Avoid text screens in the openings.
Use mood "{mood}" for the soundtrack. Write every on-screen word — title,
tag, labels, stamps and captions — in English.
Return an object with title, mood, cast and shots in the format below.

{formato}

Title: {titulo}
Narration:
{roteiro_numerado}"""

    chamar = partial(
        completar, endpoint(SERVIDOR, "chat/completions"), None, MODELO,
        temperatura=0.5, max_tokens=MAX_TOKENS,
    )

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
