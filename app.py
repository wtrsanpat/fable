"""Local server for the story studio."""

import asyncio
import json
import subprocess
import threading
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import ui_pipeline

RAIZ = Path(__file__).resolve().parent
VIDEOS = RAIZ / "videos"
VIDEOS.mkdir(exist_ok=True)
(RAIZ / "static").mkdir(exist_ok=True)

app = FastAPI(title="Story Studio")
JOBS = {}
PREVIA = {}


class Pedido(BaseModel):
    titulo: str
    historia: str
    voz: str = "female"
    mood: str = "mystery"
    resolucao: int = 720
    jobs: int = 2


@app.get("/api/config")
def config():
    estado = ui_pipeline.estado_servidor()
    return {
        "pronto": estado["pronto"],
        "online": estado["online"],
        "dica": estado["dica"],
        "backend": ui_pipeline.BACKEND,
        "modelo": ui_pipeline.MODELO,
        "servidor": "" if ui_pipeline.BACKEND == "mlx" else ui_pipeline.SERVIDOR,
        "modelos": estado["modelos"],
        "moods": list(ui_pipeline.MOODS),
        "vozes": [
            {"id": chave, "nome": v["nome"], "rotulo": v["rotulo"]}
            for chave, v in ui_pipeline.VOZES.items()
        ],
    }


@app.get("/api/voz/{voz}")
def previa_voz(voz: str):
    if voz not in ui_pipeline.VOZES:
        raise HTTPException(404, "Voice not found")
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
    import html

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
