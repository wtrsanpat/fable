"""Synthesizes and syncs one line at a time, preserving the timing of each sentence."""

import io
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import soundfile as sf

from engine.timing import norm, syllables
from qwen_api import endpoint, solicitar


def preparar_cadu(pasta):
    from piper_tts import PiperVoice, SynthesisConfig

    peso = pasta / "pt_BR-cadu-medium.onnx"
    atributos = peso.with_suffix(".onnx.json")
    if not (peso.is_file() and atributos.is_file()):
        print("Downloading the Cadu voice to the local cache.", flush=True)
        subprocess.run([
            sys.executable, "-m", "piper_tts.download_voices",
            "--data-dir", str(pasta), "pt_BR-cadu-medium",
        ], check=True)
    voz = PiperVoice.load(peso, config_path=atributos)

    def sintetizar(texto):
        wav = io.BytesIO()
        with wave.open(wav, "wb") as arquivo:
            voz.synthesize_wav(texto, arquivo, SynthesisConfig(length_scale=1.06))
        return wav.getvalue()

    return sintetizar


def preparar_qwen_tts(args):
    url = endpoint(args.tts_servidor, "audio/speech")
    chave = os.environ.get("QWEN_TTS_API_KEY")
    voz = {
        "language": "Portuguese",
        "task_type": args.tts_modo,
        "instructions": args.tts_instrucao,
        "response_format": "wav",
    }
    if args.tts_modelo:
        voz["model"] = args.tts_modelo
    if args.tts_modo == "CustomVoice":
        voz["voice"] = args.tts_voz

    def sintetizar(texto):
        with solicitar(url, chave, {**voz, "input": texto}, "audio/wav", timeout=300) as resposta:
            return resposta.read()

    return sintetizar


def rascunhar_tempos(texto, inicio, fim):
    palavras = [(palavra, norm(palavra)) for palavra in texto.split() if norm(palavra)]
    duracoes = [syllables(normalizada) for _, normalizada in palavras]
    total = sum(duracoes)
    chamadas = []
    progresso = 0
    for (palavra, normalizada), peso in zip(palavras, duracoes):
        tempo = inicio + (fim - inicio) * progresso / total
        chamadas.append({"w": palavra, "n": normalizada, "t": round(tempo, 3)})
        progresso += peso
    return chamadas


def narrar(frases, destino, args):
    sintetizar = getattr(args, "sintetizar", None)
    if sintetizar is None:
        sintetizar = preparar_qwen_tts(args) if args.tts_servidor else preparar_cadu(args.piper_modelos)
    trechos = []
    tempos = []
    amostras = 0
    taxa = None
    for indice, texto in enumerate(frases):
        try:
            audio, frequencia = sf.read(io.BytesIO(sintetizar(texto)), dtype="float32", always_2d=True)
        except (RuntimeError, ValueError) as erro:
            raise RuntimeError(f"The voice returned an invalid WAV on sentence {indice + 1}") from erro
        if taxa is None:
            taxa = frequencia
        if frequencia != taxa:
            raise ValueError("The voice server changed the sample rate between sentences")
        if not audio.size or not np.isfinite(audio).all() or np.max(np.abs(audio)) < 0.001:
            raise ValueError(f"Sentence {indice + 1} has no audible narration")
        inicio = amostras / taxa
        amostras += len(audio)
        fim = amostras / taxa
        tempos.append({
            "i": indice, "text": texto, "start": round(inicio, 3), "end": round(fim, 3),
            "words": rascunhar_tempos(texto, inicio, fim),
        })
        pausa = 0.37 if texto.endswith(("?", "!", "…", "...")) else 0.26
        silencio = np.zeros(round(taxa * pausa), dtype=np.float32)
        trechos.extend((audio.mean(axis=1), silencio))
        amostras += len(silencio)
        print(f"Narration {indice + 1}/{len(frases)}", flush=True)

    sf.write(destino, np.concatenate(trechos), taxa, subtype="PCM_16")
    return {
        "duration": round(amostras / taxa, 3),
        "method": "tts_sentence_segments",
        "matched": None,
        "sentences": tempos,
    }
