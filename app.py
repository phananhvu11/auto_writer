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
from src.video.overlay import create_template_overlay, create_title_overlay, create_watermark_overlay
from src.video.tts import generate_tts
from src.video.video import render_video

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Auto Writer")
app.mount("/static", StaticFiles(directory="static", follow_symlink=True), name="static")


@app.middleware("http")
async def no_cache_static(request, call_next):
    response = await call_next(request)
    if request.url.path.endswith((".js", ".css", ".html")):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response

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
    system_prompt: str = ""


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
    image_effects: list[str] = []
    audio_path: str = ""


@app.get("/", response_class=HTMLResponse)
async def index():
    return Path("static/index.html").read_text(encoding="utf-8")


@app.get("/api/version")
async def api_version():
    ver = Path("VERSION").read_text().strip() if Path("VERSION").exists() else "0.0"
    return {"version": ver}


@app.get("/api/config")
async def api_get_config():
    config = load_config()
    return {"system_prompt": config.get("system_prompt", "")}


@app.get("/images/{path:path}")
async def serve_image(path: str):
    file_path = Path(path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(file_path)


class SmartCropRequest(BaseModel):
    image_path: str
    viewport_ratio: float = 0.45  # visible area ratio (above overlay)


@app.post("/api/smart-crop")
async def api_smart_crop(req: SmartCropRequest):
    """Detect focal point using OpenCV face/body detection, fallback to smartcrop."""
    import cv2

    file_path = Path(req.image_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Image not found")

    try:
        img = cv2.imread(str(file_path))
        if img is None:
            return {"focus_x": 0.5, "focus_y": 0.35}
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Priority detection: face > profile > upper body
        face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        profile_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_profileface.xml")
        body_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_upperbody.xml")

        faces = face_cascade.detectMultiScale(gray, 1.1, 3, minSize=(20, 20))
        profiles = profile_cascade.detectMultiScale(gray, 1.1, 3, minSize=(20, 20))
        bodies = body_cascade.detectMultiScale(gray, 1.1, 3, minSize=(40, 40))

        # Pick best detection: prioritize faces, then profiles, then bodies
        chosen = None
        if len(faces) > 0:
            chosen = max(faces, key=lambda d: d[2] * d[3])
        elif len(profiles) > 0:
            chosen = max(profiles, key=lambda d: d[2] * d[3])
        elif len(bodies) > 0:
            chosen = max(bodies, key=lambda d: d[2] * d[3])

        bbox = None
        if chosen is not None:
            largest = chosen
            fx, fy, fw, fh = largest

            # Add 20% padding around bbox
            pad = 0.2
            px, py = int(fw * pad), int(fh * pad)
            bx = max(0, fx - px)
            by = max(0, fy - py)
            bw = min(w - bx, fw + px * 2)
            bh = min(h - by, fh + py * 2)

            focus_x = (bx + bw / 2) / w
            focus_y = (by + bh / 2) / h
            bbox = {
                "x": round(bx / w, 4), "y": round(by / h, 4),
                "w": round(bw / w, 4), "h": round(bh / h, 4),
            }
        else:
            # Fallback: smartcrop edge/saliency detection
            from smartcrop import SmartCrop
            from PIL import Image as PILImage

            pil_img = PILImage.open(file_path).convert("RGB")
            target_w = 1080
            target_h = int(1920 * req.viewport_ratio)
            cropper = SmartCrop()
            result = cropper.crop(pil_img, width=target_w, height=target_h)
            top = result["top_crop"]
            focus_x = (top["x"] + top["width"] / 2) / pil_img.width
            focus_y = (top["y"] + top["height"] / 2) / pil_img.height
            bbox = {
                "x": round(top["x"] / pil_img.width, 4),
                "y": round(top["y"] / pil_img.height, 4),
                "w": round(top["width"] / pil_img.width, 4),
                "h": round(top["height"] / pil_img.height, 4),
            }

        return {
            "focus_x": round(focus_x, 4),
            "focus_y": round(focus_y, 4),
            "bbox": bbox,
            "image_size": {"width": w, "height": h},
        }
    except Exception as e:
        logger.warning(f"Smart crop failed: {e}")
        return {"focus_x": 0.5, "focus_y": 0.35, "bbox": None}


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

    # Use custom prompt if provided from UI
    if req.system_prompt:
        config["system_prompt"] = req.system_prompt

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


@app.post("/api/upload-audio")
async def api_upload_audio(file: UploadFile):
    """Upload MP3 file as TTS fallback. Returns path and duration."""
    if not file.filename.endswith(".mp3"):
        return {"error": "Only .mp3 files accepted"}
    dest = Path("temp") / f"uploaded_{file.filename.replace('/', '_')}"
    content = await file.read()
    dest.write_bytes(content)
    from mutagen.mp3 import MP3
    duration = MP3(str(dest)).info.length
    return {"path": str(dest), "duration": round(duration, 1)}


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
    import asyncio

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
    time_str = datetime.datetime.now().strftime("%H%M%S")
    output_filename = f"{title_slug}_{date_str}_{time_str}.mp4"
    output_path = str(Path("static/output") / output_filename)

    logger.info(f"[DEBUG] image_crops received: {req.image_crops}")

    def _create_video_sync():
        """Run blocking TTS + overlay + FFmpeg in thread pool."""
        # Step 1: TTS audio — use uploaded MP3 or generate via Vbee
        if req.audio_path and Path(req.audio_path).exists():
            audio_path = req.audio_path
            from mutagen.mp3 import MP3
            audio_duration = MP3(audio_path).info.length
            logger.info(f"Using uploaded audio: {audio_path} ({audio_duration:.1f}s)")
        else:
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

        # Step 2b: Create watermark overlay (separate for fade animation)
        watermark_path = create_watermark_overlay(
            watermark_source=req.watermark_source,
            watermark_credit=req.watermark_credit,
            width=width,
            height=height,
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
            effects=req.image_effects or None,
            watermark_path=watermark_path,
        )

        # Cleanup temp files
        if os.path.exists(overlay_path):
            os.remove(overlay_path)
        if watermark_path and os.path.exists(watermark_path):
            os.remove(watermark_path)

        logger.info(f"Video created: {output_path}")
        return output_filename

    try:
        output_filename = await asyncio.to_thread(_create_video_sync)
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


@app.get("/api/thumb/{filename}")
async def api_thumb(filename: str):
    """Generate and serve video thumbnail."""
    import subprocess
    video_path = Path("static/output") / filename
    if not video_path.exists():
        raise HTTPException(status_code=404)
    thumb_dir = Path("temp/thumbs")
    thumb_dir.mkdir(parents=True, exist_ok=True)
    thumb_path = thumb_dir / f"{filename}.jpg"
    if not thumb_path.exists():
        subprocess.run(
            ["ffmpeg", "-y", "-ss", "2", "-i", str(video_path.resolve()),
             "-frames:v", "1", "-vf", "scale=120:-1", "-q:v", "5", str(thumb_path)],
            capture_output=True,
        )
    if not thumb_path.exists():
        raise HTTPException(status_code=500, detail="Thumbnail generation failed")
    return FileResponse(thumb_path, media_type="image/jpeg")


class TTSTestRequest(BaseModel):
    text: str


@app.post("/api/test-tts")
async def api_test_tts(req: TTSTestRequest):
    """Test TTS generation and return audio as base64 (bypasses CDN cache)."""
    if not req.text.strip():
        return {"error": "Text is empty"}
    try:
        import base64
        audio_path = str(Path("temp") / "tts_test.mp3")
        duration = generate_tts(req.text, audio_path)
        with open(audio_path, "rb") as f:
            audio_b64 = base64.b64encode(f.read()).decode()
        return {
            "audio_data": f"data:audio/mpeg;base64,{audio_b64}",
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
    return FileResponse(
        file_path,
        media_type="audio/mpeg",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "CDN-Cache-Control": "no-store",
            "Cloudflare-CDN-Cache-Control": "no-store",
            "Pragma": "no-cache",
        },
    )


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

    uvicorn.run(app, host="0.0.0.0", port=7860, timeout_keep_alive=300)
