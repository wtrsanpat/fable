"""Local server for the story studio."""

import asyncio
import html
import json
import subprocess
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import model_hub
import paths
import ui_pipeline

RAIZ = paths.APP_DIR
paths.preparar()
VIDEOS = paths.VIDEOS_DIR
(RAIZ / "static").mkdir(exist_ok=True)

app = FastAPI(title="Fable")
JOBS = {}
PREVIA = {}


class Pedido(BaseModel):
    titulo: str
    historia: str
    voz: str = "female"
    mood: str = "mystery"
    resolucao: int = 720
    jobs: int = 2


class Escolha(BaseModel):
    id: Optional[str] = None
    caminho: Optional[str] = None


class Descarga(BaseModel):
    id: str


@app.get("/api/config")
def config():
    estado = ui_pipeline.estado_servidor()
    modelo = model_hub.estado_atual()
    return {
        "pronto": estado["pronto"],
        "online": estado["online"],
        "dica": estado["dica"],
        "backend": ui_pipeline.BACKEND,
        "modelo": modelo["repo"] if modelo["pronto"] else modelo["nome"],
        "modelo_id": modelo["id"],
        "modelo_nome": modelo["nome"],
        "modelo_caminho": modelo["caminho"] or "",
        "servidor": "" if ui_pipeline.BACKEND == "mlx" else ui_pipeline.SERVIDOR,
        "modelos": estado["modelos"],
        "kokoro": model_hub.kokoro_pronto(),
        "pasta_modelos": str(paths.MODELS_DIR),
        "moods": list(ui_pipeline.MOODS),
        "vozes": [
            {"id": chave, "nome": v["nome"], "rotulo": v["rotulo"]}
            for chave, v in ui_pipeline.VOZES.items()
        ],
    }


@app.get("/api/models")
def modelos():
    return model_hub.listar()


@app.get("/api/models/status")
def modelos_status():
    return {
        "download": model_hub.progresso(),
        "atual": model_hub.estado_atual(),
        "kokoro": model_hub.kokoro_pronto(),
    }


@app.post("/api/models/select")
def selecionar_modelo(escolha: Escolha):
    valor = escolha.caminho or escolha.id or ""
    try:
        atual = model_hub.selecionar(valor)
    except ValueError as erro:
        raise HTTPException(400, str(erro)) from erro
    return {"ok": True, "atual": atual, "config": model_hub.listar()}


@app.post("/api/models/download")
def baixar_modelo(descarga: Descarga):
    try:
        model_hub.baixar_modelo(descarga.id)
    except ValueError as erro:
        raise HTTPException(400, str(erro)) from erro
    except RuntimeError as erro:
        raise HTTPException(409, str(erro)) from erro
    return {"ok": True, "status": model_hub.progresso()}


@app.post("/api/models/voices")
def baixar_vozes():
    try:
        model_hub.baixar_vozes()
    except RuntimeError as erro:
        raise HTTPException(409, str(erro)) from erro
    return {"ok": True, "status": model_hub.progresso()}


@app.post("/api/models/locate")
def localizar_modelo():
    try:
        caminho, cancelado = model_hub.escolher_pasta()
    except RuntimeError as erro:
        raise HTTPException(400, str(erro)) from erro
    if cancelado:
        return {"ok": False, "cancelado": True}
    try:
        atual = model_hub.selecionar(caminho)
    except ValueError as erro:
        raise HTTPException(400, str(erro)) from erro
    return {"ok": True, "atual": atual, "config": model_hub.listar()}


@app.get("/api/voz/{voz}")
def previa_voz(voz: str):
    if voz not in ui_pipeline.VOZES:
        raise HTTPException(404, "Voice not found")
    if not model_hub.kokoro_pronto():
        raise HTTPException(409, "Download the voices first")
    if voz not in PREVIA:
        PREVIA[voz] = ui_pipeline.amostra_voz(voz)
    return Response(PREVIA[voz], media_type="audio/wav", headers={"Cache-Control": "public, max-age=3600"})


@app.post("/api/gerar")
def gerar(pedido: Pedido):
    if not 4 <= len([s for s in ui_pipeline.sentences(pedido.historia) if s.strip()]) <= 80:
        raise HTTPException(400, "The story must have between 4 and 80 sentences")
    if not pedido.titulo.strip():
        raise HTTPException(400, "Write a title")
    if not 1 <= pedido.jobs <= 8:
        raise HTTPException(400, "Invalid jobs")
    if not model_hub.kokoro_pronto():
        raise HTTPException(409, "Download the voices in the model panel first")

    estado = ui_pipeline.estado_servidor()
    if not estado["pronto"]:
        raise HTTPException(503, estado["dica"] or "The model server is not ready")

    job_id = uuid.uuid4().hex[:8]
    destino = VIDEOS / f"{datetime.now():%Y%m%d-%H%M%S}-{job_id}"
    job = {"id": job_id, "status": "running", "eventos": [], "resultado": None, "destino": destino}
    JOBS[job_id] = job

    def emit(etapa, mensagem, pct=None):
        job["eventos"].append({"type": "progress", "etapa": etapa, "mensagem": mensagem, "pct": pct})

    def rodar():
        try:
            resultado = ui_pipeline.gerar(
                pedido.titulo, pedido.historia, pedido.voz, pedido.mood,
                pedido.resolucao, pedido.jobs, destino, emit,
            )
            job["resultado"] = resultado
            job["eventos"].append({"type": "done", "resultado": resultado})
            job["status"] = "done"
        except Exception as erro:  # noqa: BLE001 - the error text goes to the interface
            job["status"] = "error"
            job["eventos"].append({"type": "error", "mensagem": str(erro)})

    threading.Thread(target=rodar, daemon=True).start()
    return {"id": job_id}


@app.get("/api/jobs/{job_id}")
def estado_job(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return {"id": job_id, "status": job["status"], "resultado": job["resultado"]}


@app.get("/api/jobs/{job_id}/events")
async def eventos(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    async def fluxo():
        enviados = 0
        while True:
            lista = job["eventos"]
            while enviados < len(lista):
                yield f"data: {json.dumps(lista[enviados], ensure_ascii=False)}\n\n"
                enviados += 1
            if job["status"] in ("done", "error") and enviados >= len(job["eventos"]):
                break
            await asyncio.sleep(0.3)

    return StreamingResponse(fluxo(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive",
    })


@app.post("/api/revelar/{job_id}")
def revelar(job_id: str):
    job = JOBS.get(job_id)
    if not job or not job["resultado"]:
        raise HTTPException(404, "Video not found")
    subprocess.run(["open", "-R", str(Path(job["resultado"]["pasta"]) / "video.mp4")], check=False)
    return {"ok": True}


@app.get("/setup")
def setup_guide():
    texto = (RAIZ / "SETUP.md").read_text(encoding="utf-8")
    return Response(
        "<!doctype html><meta charset='utf-8'><title>Fable setup</title>"
        "<style>body{max-width:820px;margin:48px auto;padding:0 24px;"
        "font:16px/1.65 -apple-system,BlinkMacSystemFont,system-ui,sans-serif;"
        "color:#211d18;background:#faf7f2}pre{white-space:pre-wrap;font:inherit}"
        "code{background:#efe9df;padding:1px 5px;border-radius:4px}</style>"
        f"<pre>{html.escape(texto)}</pre>",
        media_type="text/html",
    )


app.mount("/videos", StaticFiles(directory=VIDEOS), name="videos")
app.mount("/", StaticFiles(directory=RAIZ / "static", html=True), name="static")
