import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.config import load_config, save_config
from src.orchestrator import PipelineError, export_json, process_article, validate_result

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Auto Writer")
app.mount("/static", StaticFiles(directory="static"), name="static")


class ProcessRequest(BaseModel):
    url: str
    mode: str = "cloud"


class ExportRequest(BaseModel):
    title: str
    content: str
    images: list[str] = []


@app.get("/", response_class=HTMLResponse)
async def index():
    return Path("static/index.html").read_text(encoding="utf-8")


@app.get("/images/{path:path}")
async def serve_image(path: str):
    file_path = Path(path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(file_path)


@app.post("/api/process")
async def api_process(req: ProcessRequest):
    if not req.url or not req.url.strip():
        raise HTTPException(status_code=400, detail="URL is required")

    config = load_config()

    if req.mode == "local":
        config["llm_provider"] = "ollama"
        if config.get("llm_model") in ("gpt-4o", "") or not config.get("llm_model"):
            config["llm_model"] = "qwen2.5"
    else:
        if config.get("llm_provider") == "ollama":
            config["llm_provider"] = "openai"

    save_config(config)

    try:
        result = process_article(req.url, config=config)
    except PipelineError as e:
        raise HTTPException(status_code=500, detail=f"[{e.stage}] {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    errors = validate_result(result)
    if errors:
        raise HTTPException(status_code=500, detail=", ".join(errors))

    return result


@app.post("/api/export")
async def api_export(req: ExportRequest):
    try:
        result = {"title": req.title, "content": req.content, "images": req.images}
        path = export_json(result)
        return {"path": path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=7860)
