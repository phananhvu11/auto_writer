import datetime
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.config import load_config, save_config
from src.image_downloader import download_images
from src.orchestrator import export_json
from src.scraper import scrape_article
from src.summarizer import SummarizeError, summarize_article
from src.video.overlay import create_template_overlay, create_title_overlay
from src.video.tts import generate_tts
from src.video.video import render_video

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Auto Writer")
app.mount("/static", StaticFiles(directory="static"), name="static")

# Ensure directories exist
for d in ["static/output", "uploads", "temp"]:
    Path(d).mkdir(parents=True, exist_ok=True)


class ScrapeRequest(BaseModel):
    url: str


class SummarizeRequest(BaseModel):
    url: str
    title: str
    text: str
    image_urls: list[str] = []
    mode: str = "cloud"


class ExportRequest(BaseModel):
    title: str
    content: str
    images: list[str] = []


class VideoRequest(BaseModel):
    title: str
    content: str
    images: list[str] = []
    format: str = "tiktok"
    per_image_duration: float = 5.0
    overlay_mode: str = "template"
    bar_color: str = "#dc1e1e"
    text_color: str = "#ffffff"
    font_size: int = 48
    position: str = "bottom"
    date_text: str = ""
    watermark_source: str = ""
    watermark_credit: str = ""
    image_crops: list[dict] = []


@app.get("/", response_class=HTMLResponse)
async def index():
    return Path("static/index.html").read_text(encoding="utf-8")


@app.get("/images/{path:path}")
async def serve_image(path: str):
    file_path = Path(path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(file_path)


@app.post("/api/scrape")
async def api_scrape(req: ScrapeRequest):
    if not req.url or not req.url.strip():
        raise HTTPException(status_code=400, detail="URL is required")
    try:
        article = scrape_article(req.url)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scrape failed: {e}")
    return {
        "title": article["title"],
        "text": article["text"],
        "image_urls": article["image_urls"],
        "word_count": len(article["text"].split()),
    }


@app.post("/api/summarize")
async def api_summarize(req: SummarizeRequest):
    config = load_config()
    if req.mode == "local":
        config["llm_provider"] = "ollama"
        config["llm_model"] = config.get(
            "ollama_model", "lukey03/qwen3.5-9b-abliterated-vision:latest"
        )
    else:
        config["llm_provider"] = config.get("cloud_provider", "openai")
        config["llm_model"] = config.get("cloud_model", "gpt-4o")
    save_config(config)

    try:
        summary = summarize_article(req.text, title=req.title, config=config)
    except SummarizeError as e:
        raise HTTPException(status_code=500, detail=f"Summarize failed: {e}")

    try:
        image_paths = download_images(req.image_urls, req.url)
    except Exception as e:
        logger.warning(f"Image download failed: {e}")
        image_paths = []

    return {"title": req.title, "content": summary, "images": image_paths}


@app.post("/api/upload-image")
async def api_upload_image(file: UploadFile):
    """Upload an image file and return its local path."""
    upload_dir = Path("uploads")
    upload_dir.mkdir(exist_ok=True)
    safe_name = file.filename.replace("/", "_").replace("\\", "_")
    dest = upload_dir / safe_name
    content = await file.read()
    dest.write_bytes(content)
    return {"path": str(dest)}


@app.post("/api/export")
async def api_export(req: ExportRequest):
    try:
        result = {"title": req.title, "content": req.content, "images": req.images}
        path = export_json(result)
        return {"path": path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/create-video")
async def api_create_video(req: VideoRequest):
    """Create video directly using integrated video services."""
    if not req.images:
        raise HTTPException(status_code=400, detail="No images available")

    # Validate image files exist
    valid_images = [p for p in req.images if Path(p).exists()]
    if not valid_images:
        raise HTTPException(status_code=400, detail="No valid image files found")

    # Video dimensions
    if req.format == "youtube":
        width, height = 1920, 1080
    else:
        width, height = 1080, 1920

    # Generate slug for output filename
    from slugify import slugify
    title_slug = slugify(req.title, separator="_", max_length=40)
    date_str = datetime.date.today().strftime("%d_%m_%Y")
    output_filename = f"{title_slug}_{date_str}.mp4"
    output_path = str(Path("static/output") / output_filename)

    try:
        # Step 1: Generate TTS audio
        logger.info("Generating TTS audio...")
        audio_path = str(Path("temp") / f"{title_slug}.mp3")
        audio_duration = generate_tts(req.content, audio_path)
        logger.info(f"TTS done: {audio_duration:.1f}s")

        # Step 2: Create title overlay
        logger.info("Creating title overlay...")
        if req.overlay_mode == "template":
            template_path = str(Path("static/overlays/default.png"))
            overlay_path = create_template_overlay(
                title=req.title,
                template_path=template_path,
                date_text=req.date_text,
                width=width,
                height=height,
                title_font_size=req.font_size,
                watermark_source=req.watermark_source,
                watermark_credit=req.watermark_credit,
            )
        else:
            bar_color_rgb = tuple(
                int(req.bar_color.lstrip("#")[i:i+2], 16) for i in (0, 2, 4)
            ) + (230,)
            text_color_rgb = tuple(
                int(req.text_color.lstrip("#")[i:i+2], 16) for i in (0, 2, 4)
            ) + (255,)
            overlay_path = create_title_overlay(
                title=req.title,
                width=width,
                height=height,
                font_size=req.font_size,
                bar_color=bar_color_rgb,
                text_color=text_color_rgb,
                position=req.position,
            )

        # Step 3: Render video
        logger.info("Rendering video with FFmpeg...")
        render_video(
            image_paths=valid_images,
            overlay_path=overlay_path,
            audio_path=audio_path,
            output_path=output_path,
            duration=audio_duration,
            width=width,
            height=height,
            per_image_duration=req.per_image_duration,
            crops=req.image_crops or None,
        )

        # Cleanup temp files
        if os.path.exists(overlay_path):
            os.remove(overlay_path)

        logger.info(f"Video created: {output_path}")

        return {
            "success": True,
            "video_url": f"/static/output/{output_filename}",
            "message": "Video created successfully",
        }

    except Exception as e:
        logger.error(f"Video creation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/videos")
async def api_list_videos():
    """List generated videos."""
    output_dir = Path("static/output")
    videos = sorted(output_dir.glob("*.mp4"), key=os.path.getmtime, reverse=True)
    return [
        {
            "name": v.name,
            "url": f"/static/output/{v.name}",
            "size_mb": round(v.stat().st_size / 1024 / 1024, 1),
        }
        for v in videos[:20]
    ]


class TTSTestRequest(BaseModel):
    text: str


@app.post("/api/test-tts")
async def api_test_tts(req: TTSTestRequest):
    """Test TTS generation and return audio URL."""
    if not req.text.strip():
        return {"error": "Text is empty"}
    try:
        audio_path = str(Path("temp") / "tts_test.mp3")
        duration = generate_tts(req.text, audio_path)
        return {
            "audio_url": "/temp/tts_test.mp3",
            "duration": round(duration, 1),
        }
    except Exception as e:
        return {"error": str(e)}


# Serve temp audio files
@app.get("/temp/{filename}")
async def serve_temp(filename: str):
    file_path = Path("temp") / filename
    if not file_path.exists():
        raise HTTPException(status_code=404)
    return FileResponse(file_path, media_type="audio/mpeg")


@app.delete("/api/videos/{filename}")
async def api_delete_video(filename: str):
    """Delete a video from media library."""
    file_path = Path("static/output") / filename
    if file_path.exists():
        file_path.unlink()
        return {"deleted": True}
    raise HTTPException(status_code=404, detail="Video not found")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=7860)
