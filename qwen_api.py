"""Chamadas HTTP aos servidores de texto e voz configurados pelo usuário."""

import json
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen


def endpoint(endereco, recurso):
    partes = urlsplit(endereco.rstrip("/"))
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ValueError("Informe o endereço do servidor começando com http:// ou https://")
    if partes.username or partes.password or partes.query or partes.fragment:
        raise ValueError("Use um endereço sem credenciais e passe a chave pela variável de ambiente")
    caminho = partes.path
    for sufixo in ("/chat/completions", "/audio/speech", "/models"):
        if caminho.endswith(sufixo):
            caminho = caminho.removesuffix(sufixo)
            break
    if not caminho.endswith("/v1"):
        caminho += "/v1"
    return urlunsplit((partes.scheme, partes.netloc, f"{caminho}/{recurso}", "", ""))


def solicitar(url, chave=None, dados=None, formato="application/json", timeout=900):
    cabecalhos = {"Accept": formato}
    corpo = None
    if dados is not None:
        cabecalhos["Content-Type"] = "application/json"
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
    if chave:
        cabecalhos["Authorization"] = f"Bearer {chave}"
    return urlopen(Request(url, corpo, cabecalhos), timeout=timeout)


def escolher_modelo(servidor, chave, modelo):
    if modelo:
        return modelo
    with solicitar(endpoint(servidor, "models"), chave, timeout=30) as resposta:
        modelos = [m["id"] for m in json.load(resposta)["data"]]
    if len(modelos) != 1:
        disponiveis = ", ".join(modelos) or "nenhum"
        raise ValueError(f"Use --modelo para escolher um modelo. Disponíveis: {disponiveis}")
    return modelos[0]


def ler_eventos(resposta):
    partes = []
    fim = None
    for linha in resposta:
        if not linha.startswith(b"data:"):
            continue
        dados = linha[5:].strip()
        if dados == b"[DONE]":
            break
        evento = json.loads(dados)
        if "error" in evento:
            raise RuntimeError(f"O servidor de texto retornou um erro: {evento['error']}")
        for escolha in evento.get("choices", []):
            if escolha.get("index", 0) != 0:
                continue
            texto = escolha.get("delta", {}).get("content")
            if texto:
                partes.append(texto)
            fim = escolha.get("finish_reason") or fim
    return "".join(partes), fim


def completar(url, chave, modelo, mensagens, temperatura, max_tokens):
    payload = {
        "model": modelo,
        "messages": mensagens,
        "temperature": temperatura,
        "max_tokens": max_tokens,
        "stream": True,
    }
    with solicitar(url, chave, payload, "text/event-stream, application/json") as resposta:
        if resposta.headers.get_content_type() == "text/event-stream":
            return ler_eventos(resposta)
        escolha = json.load(resposta)["choices"][0]
        return escolha["message"]["content"], escolha.get("finish_reason")
