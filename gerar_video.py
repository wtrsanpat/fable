"""Do tema ao MP4 usando o Qwen como roteirista e diretor."""

import argparse
from datetime import datetime
from functools import partial
from importlib import import_module
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from qwen_api import completar, escolher_modelo, endpoint


RAIZ = Path(__file__).resolve().parent
RENDERER = RAIZ / "renderer"
PLANOS = {
    "wide", "closeup", "walk", "skyline", "crowd", "table", "map",
    "chart", "counter", "icon", "list", "versus", "title",
}
SISTEMA = (
    "Você escreve e dirige ficções curtas animadas em português brasileiro. "
    "Entregue somente o objeto JSON pedido na tarefa, sem Markdown."
)
VOZ_BR = (
    "Fale em português brasileiro com sotaque brasileiro, em tom de narrador "
    "de ficção, aconchegante e envolvente. Articule bem e faça pausas naturais."
)


def gravar_json(caminho, conteudo):
    caminho.write_text(json.dumps(conteudo, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def gerar_json(chamar, pasta, etapa, prompt, validar, sistema=SISTEMA):
    mensagem = prompt
    for tentativa in range(1, 3):
        texto, fim = chamar([
            {"role": "system", "content": sistema},
            {"role": "user", "content": mensagem},
        ])
        (pasta / f"{etapa}-resposta-{tentativa}.txt").write_text(texto or "", encoding="utf-8")
        try:
            if fim != "stop":
                raise ValueError(f"The server stopped with finish_reason={fim!r}")
            texto = texto.strip()
            if texto.startswith("<think>") and "</think>" in texto:
                texto = texto.split("</think>", 1)[1].strip()
            if texto.startswith("```") and texto.endswith("```"):
                texto = texto.partition("\n")[2].removesuffix("```").strip()
            dados = json.loads(texto)
            if not isinstance(dados, dict):
                raise ValueError("The response must be a JSON object")
            validar(dados)
            return dados
        except (ValueError, TypeError, KeyError) as erro:
            if tentativa == 2:
                raise ValueError(f"{etapa}: {erro}. See the responses in {pasta}") from erro
            print(f"Retrying {etapa} after validation: {erro}", flush=True)
            mensagem = f"{prompt}\n\nFix this error from the previous response: {erro}\nReturn the complete object."


def validar_roteiro(roteiro):
    from engine.timing import sentences

    titulo = roteiro.get("titulo")
    falas = roteiro.get("narracao")
    if not isinstance(titulo, str) or not titulo.strip() or len(titulo) > 120:
        raise ValueError("Provide a short title")
    if not isinstance(falas, list) or not falas:
        raise ValueError("Provide the narration")
    total = 0
    for fala in falas:
        if not isinstance(fala, str) or not fala.strip() or len(fala) > 600:
            raise ValueError("Each narration item must be short text, without titles or stage directions")
        total += len(sentences(fala.strip()))
    if not 4 <= total <= 50:
        raise ValueError("Provide between 4 and 50 narrated sentences")


def validar_storyboard(story, numero_de_falas):
    cast = story.get("cast")
    planos = story.get("shots")
    if not isinstance(cast, dict) or not 1 <= len(cast) <= 6:
        raise ValueError("cast must have 1 to 6 characters")
    if not all(isinstance(perfil, dict) for perfil in cast.values()):
        raise ValueError("Each character needs an appearance object")
    if not isinstance(planos, list) or not 3 <= len(planos) <= numero_de_falas:
        raise ValueError("Use at least 3 shots and cover every line")
    proxima = 0
    for indice, plano in enumerate(planos):
        if not isinstance(plano, dict) or plano.get("kind") not in PLANOS:
            raise ValueError(f"Shot {indice}: unknown shot type")
        intervalo = plano.get("s")
        if not isinstance(intervalo, list) or len(intervalo) not in (1, 2) or not all(type(i) is int for i in intervalo):
            raise ValueError(f"Shot {indice}: use s=[i] or s=[start,end]")
        inicio, fim = intervalo[0], intervalo[-1]
        if inicio != proxima or not inicio <= fim < numero_de_falas:
            raise ValueError(f"Shot {indice}: expected a range starting at sentence {proxima}, in order and without gaps")
        proxima = fim + 1
        if plano["kind"] == "closeup" and plano.get("who") not in cast:
            raise ValueError(f"Shot {indice}: closeup needs a who that exists in cast")
        if plano["kind"] in ("wide", "walk") and not plano.get("chars"):
            raise ValueError(f"Shot {indice}: this type needs characters in chars")
    if proxima != numero_de_falas:
        raise ValueError(f"Sentences {proxima} to {numero_de_falas - 1} have no shot")
    if story.get("mood") not in ("mystery", "upbeat", "dramatic", "calm", "tense"):
        raise ValueError("Use a valid mood soundtrack")


def comando_motor(*argumentos):
    if getattr(sys, "frozen", False):
        return [sys.executable, "--engine", *map(str, argumentos)]
    return [sys.executable, "-B", "-m", "engine", *map(str, argumentos)]


def executar(args):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("Instale ffmpeg e ffprobe antes de gerar o vídeo")
    sys.path.insert(0, str(RENDERER))
    os.environ["PYTHONPATH"] = str(RENDERER)
    import_module("engine.kit")
    from narracao_automatica import narrar
    from engine.timing import sentences

    if not args.tts_servidor:
        import_module("piper_tts")

    destino = args.saida.resolve()
    destino.mkdir(parents=True)
    modelo = escolher_modelo(args.servidor, os.environ.get("QWEN_API_KEY"), args.modelo)
    chamar = partial(
        completar, endpoint(args.servidor, "chat/completions"),
        os.environ.get("QWEN_API_KEY"), modelo, temperatura=args.temperatura, max_tokens=args.max_tokens,
    )
    print(f"1/4 Roteiro com {modelo}", flush=True)
    prompt = f"""Escreva uma história original de aproximadamente {args.segundos} segundos.
Tema ou direção criativa: {args.tema}

Conte uma ficção que pareça alguém contando um caso a um amigo. Comece com uma
frase que cause curiosidade nos primeiros cinco segundos. Dê ao protagonista
um objetivo claro. Plante pistas concretas antes da virada, de maneira que o
desfecho seja surpreendente e faça sentido quando a pessoa relembra as pistas.
Evite coincidências gratuitas, explicações artificiais e moral no final.
Use frases curtas, pausas naturais e vocabulário do Brasil.
A história será animada com um pequeno elenco em cenários como casa, rua,
escritório, sala de reunião e objetos sobre a mesa. Escolha ações que apareçam na tela.
Retorne {{"titulo":"...","narracao":["Frase falada.","Outra frase falada."]}}.
Um item por frase, só texto para o locutor, sem indicar cenas ou quem fala."""
    roteiro = gerar_json(chamar, destino, "roteiro", prompt, validar_roteiro)
    gravar_json(destino / "roteiro.json", roteiro)
    falas = [s.strip() for item in roteiro["narracao"] for s in sentences(item.strip()) if s.strip()]
    (destino / "script.txt").write_text("\n".join(falas) + "\n", encoding="utf-8")

    print("2/4 Narração e alinhamento", flush=True)
    timing = narrar(falas, destino / "voice.wav", args)
    gravar_json(destino / "timing.json", timing)
    if args.parakeet:
        os.environ["ANIM_ASR"] = str(args.parakeet.resolve())
        subprocess.run(comando_motor("align", destino), check=True)

    print("3/4 Storyboard com o mesmo Qwen", flush=True)
    formato = (RAIZ / "references" / "storyboard-format.md").read_text(encoding="utf-8")
    roteiro_numerado = "\n".join(f"{i}: {fala}" for i, fala in enumerate(falas))
    tipos = ", ".join(sorted(PLANOS))
    prompt = f"""Dirija a animação 2D do roteiro abaixo sem reescrever a narração.
Priorize encenar as pistas, reações e a revelação, com continuidade de roupa,
objetos e ambiente. Alterne planos abertos, reações e detalhes dos objetos.
Faça a imagem acrescentar informação. Reserve o último plano para o desfecho.
Use tipos de plano: {tipos}. Use apenas ações, cenários, ícones e objetos
suportados pelo motor. Os planos precisam ter s em ordem, cobrindo todas as
frases numeradas uma única vez. Evite telas de texto nas aberturas.
Retorne um objeto com title, mood, cast e shots no formato a seguir.

{formato}

Título: {roteiro["titulo"]}
Narração:
{roteiro_numerado}"""

    def verificar_plano(story):
        if isinstance(story.get("shots"), list):
            for plano in story["shots"]:
                if isinstance(plano, dict) and isinstance(plano.get("awning"), bool):
                    plano["awning"] = "#C8242C"
        validar_storyboard(story, len(falas))
        story["title"] = roteiro["titulo"]
        gravar_json(destino / "story.json", story)
        plano = subprocess.run(
            comando_motor("plan", destino, "--res", args.resolucao),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        (destino / "plan.log").write_text(plano.stdout + plano.stderr, encoding="utf-8")
        if plano.returncode:
            linhas = (plano.stderr.strip() or plano.stdout.strip()).splitlines()
            raise ValueError(linhas[-1] if linhas else "O motor recusou o plano")

    story = gerar_json(chamar, destino, "storyboard", prompt, verificar_plano)
    print(f"4/4 Renderização de {len(story['shots'])} planos", flush=True)
    subprocess.run(comando_motor(
        "all", destino, "--res", args.resolucao, "--jobs", args.jobs, "--title", "video",
    ), check=True)
    arquivo = destino / "out" / ("video_720p.mp4" if args.resolucao == 720 else "video.mp4")
    leitura = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration",
        "-of", "json", str(arquivo),
    ], capture_output=True, text=True, check=True)
    midia = json.loads(leitura.stdout)
    duracao = float(midia["format"]["duration"])
    if duracao <= 0 or {s["codec_type"] for s in midia["streams"]} != {"audio", "video"}:
        raise RuntimeError("O arquivo final não contém vídeo e áudio válidos")
    final = destino / "video.mp4"
    arquivo.rename(final)
    gravar_json(destino / "resultado.json", {
        "modelo_texto": modelo,
        "voz": f"Qwen3-TTS {args.tts_modo}" if args.tts_servidor else "Piper Cadu pt-BR",
        "modelo_voz": args.tts_modelo if args.tts_servidor else "pt_BR-cadu-medium",
        "resolucao": args.resolucao,
        "planos": len(story["shots"]),
        "duracao_segundos": duracao,
        "video": final.name,
    })
    print(f"Vídeo pronto: {final}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servidor", required=True, help="URL base ou endpoint /v1/chat/completions")
    parser.add_argument("--modelo", help="ID do modelo, descoberto automaticamente em servidor com um modelo")
    parser.add_argument("--tema", default="Invente um mistério do cotidiano com uma virada engraçada.")
    parser.add_argument("--saida", type=Path, help="Pasta nova. Por padrão, cria uma pasta em videos/")
    parser.add_argument("--segundos", type=int, default=55)
    parser.add_argument("--resolucao", type=int, choices=(720, 1080), default=720)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--temperatura", type=float, default=0.5)
    parser.add_argument("--max-tokens", type=int, default=12288, help="Teto por chamada do Qwen de texto")
    parser.add_argument("--piper-modelos", type=Path, default=RAIZ / "models" / "piper")
    parser.add_argument("--parakeet", type=Path, help="Pasta com o modelo ASR opcional")
    parser.add_argument("--tts-servidor", help="URL base ou endpoint /v1/audio/speech do Qwen3-TTS")
    parser.add_argument("--tts-modelo", help="ID do modelo no servidor de voz")
    parser.add_argument("--tts-modo", choices=("CustomVoice", "VoiceDesign"), default="CustomVoice")
    parser.add_argument("--tts-voz", default="ryan")
    parser.add_argument("--tts-instrucao", default=VOZ_BR)
    args = parser.parse_args()
    if (not args.tema.strip() or not 10 <= args.segundos <= 180 or args.jobs < 1
            or not 0 <= args.temperatura <= 2 or args.max_tokens < 256):
        parser.error("Informe um tema e valores válidos para duração (10–180), jobs, temperatura e max-tokens")
    if args.saida is None:
        args.saida = Path("videos") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    if args.saida.exists():
        parser.error("A pasta de saída já existe. Escolha outra para preservar a geração anterior")
    if args.parakeet and not all((args.parakeet / nome).is_file() for nome in (
        "encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt",
    )):
        parser.error("A pasta do Parakeet está incompleta")
    try:
        executar(args)
    except (ValueError, RuntimeError, OSError, ImportError, subprocess.CalledProcessError) as erro:
        parser.exit(1, f"Erro: {erro}\n")


if __name__ == "__main__":
    main()
